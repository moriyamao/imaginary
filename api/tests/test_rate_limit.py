"""Contract v1.6 §4b: optional per-client rate limit (written before the implementation)."""
import logging

import pytest
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

import api.main
from api.main import create_app

KEY = "test-key-0123456789abcdef"
FB = {"predicted": "card_arrival", "correct": "card_delivery_estimate", "model_version": "stub-0"}


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("FEEDBACK_PATH", str(tmp_path / "feedback.jsonl"))
    for name in ("RATE_LIMIT_PER_MINUTE", "API_KEY", "FEEDBACK_STORE_TEXT", "FEEDBACK_MAX_BYTES"):
        monkeypatch.delenv(name, raising=False)


def app_with(monkeypatch, limit, clock=None):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", str(limit))
    return create_app(backend="stub", clock=clock) if clock else create_app(backend="stub")


def client(app, host="203.0.113.7"):
    return TestClient(app, raise_server_exceptions=False, client=(host, 40000))


def predict(c, **kw):
    return c.post("/predict", json={"text": "my card has not arrived"}, **kw)


def assert_limited(r):
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "rate_limited"
    assert r.headers["retry-after"].isdigit() and int(r.headers["retry-after"]) >= 1
    assert "content-security-policy" in r.headers


def test_off_by_default():
    c = client(create_app(backend="stub"))
    assert all(predict(c).status_code == 200 for _ in range(40))


@pytest.mark.parametrize("value", ["", "  ", "0"])
def test_blank_or_zero_is_off(monkeypatch, value):
    c = client(app_with(monkeypatch, value))
    assert all(predict(c).status_code == 200 for _ in range(30))


@pytest.mark.parametrize("value", ["abc", "-5", "2.5", "10/min", "1e3", "0x10"])
def test_invalid_value_stops_startup(monkeypatch, value):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", value)
    with pytest.raises(RuntimeError, match="RATE_LIMIT_PER_MINUTE"):
        create_app(backend="stub")


def test_request_over_the_limit_gets_429(monkeypatch):
    c = client(app_with(monkeypatch, 3))
    assert [predict(c).status_code for _ in range(3)] == [200, 200, 200]
    assert_limited(predict(c))


def test_limit_is_shared_by_the_three_post_endpoints(monkeypatch):
    c = client(app_with(monkeypatch, 3))
    assert predict(c).status_code == 200
    assert c.post("/predict/batch", json={"texts": ["a card question"]}).status_code == 200
    assert c.post("/feedback", json=FB).status_code == 201
    assert_limited(c.post("/feedback", json=FB))
    assert_limited(c.post("/predict/batch", json={"texts": ["a card question"]}))
    assert_limited(predict(c))


def test_get_paths_are_never_limited(monkeypatch):
    c = client(app_with(monkeypatch, 1))
    assert predict(c).status_code == 200
    assert_limited(predict(c))
    for path in ("/health", "/config", "/", "/static/app.js"):
        assert all(c.get(path).status_code == 200 for _ in range(5)), path


def test_sliding_window_and_retry_after(monkeypatch):
    clock = Clock()
    c = client(app_with(monkeypatch, 3, clock))
    for dt in (0, 10, 20):
        clock.t = 1000.0 + dt
        assert predict(c).status_code == 200
    clock.t = 1030.0
    r = predict(c)
    assert_limited(r)
    assert r.headers["retry-after"] == "30"  # the request at t=0 leaves the window at t=60
    clock.t = 1059.5
    r = predict(c)
    assert_limited(r)
    assert r.headers["retry-after"] == "1"  # rounded up, never 0
    clock.t = 1060.0
    assert predict(c).status_code == 200
    assert_limited(predict(c))  # 10, 20 and 60 are in the window now
    clock.t = 1070.0
    assert predict(c).status_code == 200


def test_rejected_requests_do_not_count(monkeypatch):
    clock = Clock()
    c = client(app_with(monkeypatch, 2, clock))
    assert [predict(c).status_code for _ in range(2)] == [200, 200]
    for dt in range(1, 60):
        clock.t = 1000.0 + dt
        assert predict(c).status_code == 429
    clock.t = 1060.0
    assert [predict(c).status_code for _ in range(2)] == [200, 200]


def test_limit_runs_before_the_api_key(monkeypatch):
    monkeypatch.setenv("API_KEY", KEY)
    c = client(app_with(monkeypatch, 2))
    wrong = {"Authorization": "Bearer not-the-key-0000000000"}
    assert [predict(c, headers=wrong).status_code for _ in range(2)] == [401, 401]
    r = predict(c, headers={"Authorization": f"Bearer {KEY}"})
    assert_limited(r)  # failed guesses used up the budget, and the limit answers first
    assert "www-authenticate" not in r.headers


def test_limit_runs_before_the_body_is_read(monkeypatch):
    c = client(app_with(monkeypatch, 1))
    assert predict(c).status_code == 200
    assert_limited(c.post("/predict", content=b"{not json", headers={"Content-Type": "application/json"}))
    assert_limited(c.post("/predict", content=b"x" * 50_000, headers={"Content-Type": "application/json"}))


def test_limit_runs_before_feedback_disabled_404(monkeypatch):
    monkeypatch.setenv("FEEDBACK_PATH", "")
    c = client(app_with(monkeypatch, 1))
    assert c.post("/feedback", json=FB).status_code == 404
    assert_limited(c.post("/feedback", json=FB))


def test_each_client_address_has_its_own_budget(monkeypatch):
    app = app_with(monkeypatch, 1)
    a, b = client(app, "198.51.100.1"), client(app, "198.51.100.2")
    assert predict(a).status_code == 200
    assert predict(b).status_code == 200
    assert_limited(predict(a))
    assert_limited(predict(b))


def test_forwarded_header_is_ignored_without_a_trusted_proxy(monkeypatch):
    c = client(app_with(monkeypatch, 1))
    assert predict(c, headers={"X-Forwarded-For": "192.0.2.1"}).status_code == 200
    assert_limited(predict(c, headers={"X-Forwarded-For": "192.0.2.2"}))


def test_trusted_proxy_gives_each_forwarded_client_a_budget(monkeypatch):
    # What uvicorn does when FORWARDED_ALLOW_IPS names the proxy's address.
    app = ProxyHeadersMiddleware(app_with(monkeypatch, 1), trusted_hosts="10.0.0.5")
    c = client(app, "10.0.0.5")
    assert predict(c, headers={"X-Forwarded-For": "192.0.2.1"}).status_code == 200
    assert predict(c, headers={"X-Forwarded-For": "192.0.2.2"}).status_code == 200
    assert_limited(predict(c, headers={"X-Forwarded-For": "192.0.2.1"}))


def test_named_proxy_ignores_a_spoofed_leftmost_entry(monkeypatch):
    # The proxy appends the address it saw; anything to its left came from the client.
    app = ProxyHeadersMiddleware(app_with(monkeypatch, 1), trusted_hosts="10.0.0.5")
    c = client(app, "10.0.0.5")
    assert predict(c, headers={"X-Forwarded-For": "1.1.1.1, 192.0.2.1"}).status_code == 200
    assert_limited(predict(c, headers={"X-Forwarded-For": "2.2.2.2, 192.0.2.1"}))


def test_trusting_every_address_lets_clients_pick_their_own_budget(monkeypatch):
    # Pins the uvicorn behaviour behind the contract's warning: with FORWARDED_ALLOW_IPS=*,
    # uvicorn takes the leftmost X-Forwarded-For entry, which the client controls.
    app = ProxyHeadersMiddleware(app_with(monkeypatch, 1), trusted_hosts="*")
    c = client(app, "10.0.0.5")
    assert predict(c, headers={"X-Forwarded-For": "1.1.1.1, 192.0.2.1"}).status_code == 200
    assert predict(c, headers={"X-Forwarded-For": "2.2.2.2, 192.0.2.1"}).status_code == 200


def test_least_recently_seen_clients_are_dropped_past_the_cap(monkeypatch):
    monkeypatch.setattr(api.main, "RATE_LIMIT_MAX_CLIENTS", 2)
    app = app_with(monkeypatch, 1)
    a, b, c = (client(app, h) for h in ("198.51.100.1", "198.51.100.2", "198.51.100.3"))
    assert [predict(x).status_code for x in (a, b, c)] == [200, 200, 200]  # a dropped when c arrived
    assert predict(a).status_code == 200  # a starts fresh; b is dropped now
    assert_limited(predict(c))
    assert predict(b).status_code == 200


def test_429_is_logged_without_the_client_address(monkeypatch, caplog):
    c = client(app_with(monkeypatch, 1), "203.0.113.99")
    with caplog.at_level(logging.DEBUG):
        predict(c)
        assert_limited(predict(c))
    assert "203.0.113.99" not in caplog.text
    assert any("429" in m for m in caplog.messages)
