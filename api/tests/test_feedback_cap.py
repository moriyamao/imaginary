"""Contract v1.6 §1b/§7: FEEDBACK_MAX_BYTES caps the feedback file (written before the implementation)."""
import json
import logging
import threading

import pytest
from fastapi.testclient import TestClient

from api.main import create_app

OK = {"predicted": "card_arrival", "correct": "card_delivery_estimate", "model_version": "stub-0"}
KEY = "test-key-0123456789abcdef"
DEFAULT_CAP = 50_000_000


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "fb" / "feedback.jsonl"
    monkeypatch.setenv("FEEDBACK_PATH", str(path))
    for name in ("FEEDBACK_STORE_TEXT", "FEEDBACK_MAX_BYTES", "API_KEY", "RATE_LIMIT_PER_MINUTE"):
        monkeypatch.delenv(name, raising=False)
    return path


def client():
    return TestClient(create_app(backend="stub"), raise_server_exceptions=False)


def fill(path, size):
    """Make the feedback file exactly `size` bytes without writing them one by one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        f.truncate(size)


def assert_full(r):
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "feedback_full"
    assert isinstance(r.json()["error"]["message"], str) and r.json()["error"]["message"]
    assert "content-security-policy" in r.headers


def test_default_cap_is_50_mb(store):
    fill(store, DEFAULT_CAP - 1)
    assert client().post("/feedback", json=OK).status_code == 201
    fill(store, DEFAULT_CAP)
    assert_full(client().post("/feedback", json=OK))
    assert store.stat().st_size == DEFAULT_CAP  # nothing written


def test_small_cap_stops_writes_once_reached(store, monkeypatch):
    monkeypatch.setenv("FEEDBACK_MAX_BYTES", "150")
    c = client()
    codes = [c.post("/feedback", json=OK).status_code for _ in range(5)]
    # A labels-only record is ~125 bytes and the check is "size already >= cap": writes go on
    # while the file is under 150 bytes, so two land (0 -> ~125 -> ~250) and the rest are refused.
    assert codes[0] == 201 and codes[1] == 201
    assert codes[2:] == [503, 503, 503]
    size = store.stat().st_size
    assert len(store.read_text(encoding="utf-8").splitlines()) == 2
    assert_full(c.post("/feedback", json=OK))
    assert store.stat().st_size == size


def test_zero_means_no_cap(store, monkeypatch):
    monkeypatch.setenv("FEEDBACK_MAX_BYTES", "0")
    fill(store, DEFAULT_CAP + 10)
    assert client().post("/feedback", json=OK).status_code == 201


def test_blank_value_uses_the_default(store, monkeypatch):
    monkeypatch.setenv("FEEDBACK_MAX_BYTES", "  ")
    fill(store, DEFAULT_CAP)
    assert_full(client().post("/feedback", json=OK))


def test_missing_file_counts_as_empty(store, monkeypatch):
    monkeypatch.setenv("FEEDBACK_MAX_BYTES", "1")
    assert not store.exists()
    assert client().post("/feedback", json=OK).status_code == 201
    assert_full(client().post("/feedback", json=OK))


@pytest.mark.parametrize("value", ["abc", "-1", "1.5", "1e6", "50MB", "0x10"])
def test_invalid_value_stops_startup(store, monkeypatch, value):
    monkeypatch.setenv("FEEDBACK_MAX_BYTES", value)
    with pytest.raises(RuntimeError, match="FEEDBACK_MAX_BYTES"):
        create_app(backend="stub")


def test_cap_is_ignored_when_feedback_is_disabled(monkeypatch):
    monkeypatch.setenv("FEEDBACK_PATH", "")
    monkeypatch.setenv("FEEDBACK_MAX_BYTES", "5")
    monkeypatch.delenv("API_KEY", raising=False)
    assert client().post("/feedback", json=OK).status_code == 404


def test_invalid_body_is_still_422_when_full(store, monkeypatch):
    monkeypatch.setenv("FEEDBACK_MAX_BYTES", "10")
    fill(store, 10)
    r = client().post("/feedback", json={**OK, "correct": "not_a_label"})
    assert r.status_code == 422


def test_missing_key_is_still_401_when_full(store, monkeypatch):
    monkeypatch.setenv("FEEDBACK_MAX_BYTES", "10")
    monkeypatch.setenv("API_KEY", KEY)
    fill(store, 10)
    c = client()
    assert c.post("/feedback", json=OK).status_code == 401
    assert_full(c.post("/feedback", json=OK, headers={"Authorization": f"Bearer {KEY}"}))


def test_full_store_still_reports_feedback_enabled(store, monkeypatch):
    monkeypatch.setenv("FEEDBACK_MAX_BYTES", "10")
    fill(store, 10)
    assert client().get("/config").json()["feedback"] is True


def test_concurrent_writes_respect_the_cap(store, monkeypatch):
    monkeypatch.setenv("FEEDBACK_MAX_BYTES", "1")
    c = client()
    codes, start = [], threading.Barrier(12)

    def send():
        start.wait()
        codes.append(c.post("/feedback", json=OK).status_code)

    threads = [threading.Thread(target=send) for _ in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(codes) == [201] + [503] * 11
    assert len(store.read_text(encoding="utf-8").splitlines()) == 1


def test_full_rejection_logs_no_content(store, monkeypatch, caplog):
    monkeypatch.setenv("FEEDBACK_MAX_BYTES", "10")
    fill(store, 10)
    secret = "my card 4111111111111111 is lost"
    with caplog.at_level(logging.DEBUG):
        r = client().post("/feedback", json={**OK, "text": secret})
    assert_full(r)
    assert "4111111111111111" not in caplog.text
    assert any("feedback" in m and "full" in m for m in caplog.messages)
    assert store.read_bytes() == b"\0" * 10
