"""Contract v1.5 §4a: optional API key (written before the implementation)."""
import logging

import pytest
from fastapi.testclient import TestClient

from api.main import create_app

KEY = "test-key-0123456789abcdef"  # a local test value, not a real secret
FEEDBACK = {"predicted": "card_arrival", "correct": "card_arrival", "model_version": "stub-0"}
POSTS = [
    ("/predict", {"text": "where is my card"}),
    ("/predict/batch", {"texts": ["where is my card"]}),
    ("/feedback", FEEDBACK),
]


@pytest.fixture
def keyed(tmp_path, monkeypatch):
    monkeypatch.setenv("FEEDBACK_PATH", str(tmp_path / "feedback.jsonl"))
    monkeypatch.setenv("API_KEY", KEY)
    return TestClient(create_app(backend="stub"))


def bearer(key):
    return {"Authorization": f"Bearer {key}"}


@pytest.mark.parametrize("path, body", POSTS)
@pytest.mark.parametrize("headers", [{}, bearer("wrong-key-0123456789"), bearer(KEY + "x"), bearer(KEY[:-1]),
                                     {"Authorization": KEY}, {"Authorization": f"Basic {KEY}"}])
def test_missing_or_wrong_key_is_401(keyed, path, body, headers):
    r = keyed.post(path, json=body, headers=headers)
    assert r.status_code == 401
    assert r.json() == {"error": {"code": "unauthorized", "message": "API key missing or wrong"}}
    assert r.headers["www-authenticate"] == "Bearer"
    assert "content-security-policy" in r.headers


@pytest.mark.parametrize("path, body", POSTS)
def test_right_key_is_accepted(keyed, path, body):
    assert keyed.post(path, json=body, headers=bearer(KEY)).status_code in (200, 201)


def test_scheme_is_case_insensitive(keyed):
    assert keyed.post("/predict", json={"text": "hi there"}, headers={"Authorization": f"bearer {KEY}"}).status_code == 200


@pytest.mark.parametrize("path", ["/predict", "/predict/batch", "/feedback"])
def test_key_is_checked_before_the_body(keyed, path):
    # An unauthenticated client gets 401 even for bodies that would otherwise be 413 or 400.
    huge = keyed.post(path, content=b"x" * 200_000, headers={"Content-Type": "application/json"})
    assert huge.status_code == 401
    junk = keyed.post(path, content=b"{not json", headers={"Content-Type": "application/json"})
    assert junk.status_code == 401


@pytest.mark.parametrize("path", ["/", "/health", "/config", "/static/app.js"])
def test_public_paths_need_no_key(keyed, path):
    assert keyed.get(path).status_code == 200


def test_config_reports_auth(keyed, monkeypatch):
    assert keyed.get("/config").json()["auth_required"] is True
    monkeypatch.delenv("API_KEY")
    assert TestClient(create_app(backend="stub")).get("/config").json()["auth_required"] is False


@pytest.mark.parametrize("short", ["x", "fifteen-chars!!"])
def test_short_key_stops_startup(monkeypatch, short):
    monkeypatch.setenv("API_KEY", short)
    with pytest.raises(RuntimeError, match="at least 16"):
        create_app(backend="stub")


def test_non_ascii_key(tmp_path, monkeypatch):
    monkeypatch.setenv("API_KEY", "clé-secrète-ünïcode-0123")
    c = TestClient(create_app(backend="stub"))
    raw = {"Authorization": b"Bearer " + "clé-secrète-ünïcode-0123".encode("utf-8")}  # UTF-8 bytes on the wire
    assert c.post("/predict", json={"text": "hi there"}, headers=raw).status_code == 200
    assert c.post("/predict", json={"text": "hi there"}, headers=bearer("wrong-wrong-wrong-wrong")).status_code == 401


def test_key_never_logged(keyed, caplog):
    caplog.set_level(logging.DEBUG)
    keyed.post("/predict", json={"text": "hi there"}, headers=bearer(KEY))
    keyed.post("/predict", json={"text": "hi there"}, headers=bearer(KEY + "zz"))
    assert KEY not in caplog.text
