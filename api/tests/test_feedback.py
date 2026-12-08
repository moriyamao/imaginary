"""Contract v1.5 §1b POST /feedback and §2a GET /config (written before the implementation)."""
import json
import logging
import threading
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from api.main import create_app

JSON = {"Content-Type": "application/json"}
OK = {"predicted": "card_arrival", "correct": "card_delivery_estimate", "model_version": "stub-0"}
SECRET = "my account number is 12345678 and my name is Ana"


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "fb" / "feedback.jsonl"
    monkeypatch.setenv("FEEDBACK_PATH", str(path))
    monkeypatch.delenv("FEEDBACK_STORE_TEXT", raising=False)
    monkeypatch.delenv("API_KEY", raising=False)
    return path


def client(**kw):
    return TestClient(create_app(backend=kw.pop("backend", "stub"), **kw), raise_server_exceptions=False)


def lines(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def test_labels_only_record(store):
    r = client().post("/feedback", json=OK)
    assert r.status_code == 201
    assert r.json() == {"stored": True, "text_stored": False}
    assert "content-security-policy" in r.headers
    [rec] = lines(store)
    assert set(rec) == {"ts", "model_version", "predicted", "correct"}
    assert rec["predicted"] == "card_arrival" and rec["correct"] == "card_delivery_estimate"
    assert datetime.fromisoformat(rec["ts"]).utcoffset().total_seconds() == 0


def test_text_is_discarded_by_default(store):
    r = client().post("/feedback", json={**OK, "text": SECRET})
    assert r.json() == {"stored": True, "text_stored": False}
    assert "text" not in lines(store)[0]
    assert "12345678" not in store.read_text(encoding="utf-8")


def test_text_kept_only_when_enabled(store, monkeypatch):
    monkeypatch.setenv("FEEDBACK_STORE_TEXT", "1")
    r = client().post("/feedback", json={**OK, "text": "line one\nline \"two\" é💳"})
    assert r.json() == {"stored": True, "text_stored": True}
    assert lines(store)[0]["text"] == "line one\nline \"two\" é💳"
    assert len(store.read_text(encoding="utf-8").splitlines()) == 1  # newline escaped, one record


def test_confirming_a_correct_prediction(store):
    assert client().post("/feedback", json={**OK, "correct": "card_arrival"}).status_code == 201


@pytest.mark.parametrize("body, status, code", [
    ({**OK, "predicted": "not_a_label"}, 422, "validation_error"),
    ({**OK, "correct": "Card_Arrival"}, 422, "validation_error"),
    ({**OK, "extra": 1}, 422, "validation_error"),
    ({k: v for k, v in OK.items() if k != "correct"}, 422, "validation_error"),
    ({**OK, "predicted": 3}, 422, "validation_error"),
    ({**OK, "model_version": ""}, 422, "validation_error"),
    ({**OK, "model_version": "v" * 101}, 422, "validation_error"),
    ({**OK, "model_version": None}, 422, "validation_error"),
    ({**OK, "text": None}, 422, "validation_error"),
    ({**OK, "text": "   "}, 400, "empty_text"),
    ({**OK, "text": "x" * 1001}, 413, "text_too_long"),
    (["not", "an", "object"], 422, "validation_error"),
])
def test_validation(store, body, status, code):
    r = client().post("/feedback", json=body)
    assert (r.status_code, r.json()["error"]["code"]) == (status, code)
    assert not store.exists()


@pytest.mark.parametrize("content, headers, status, code", [
    (b"{not json", JSON, 400, "invalid_request"),
    (json.dumps(OK).encode(), {"Content-Type": "text/plain"}, 400, "invalid_request"),
    (rb'{"predicted":"card_arrival","correct":"card_arrival","model_version":"x","text":"\ud800"}', JSON, 400, "invalid_request"),
    (b"{" + b" " * 16_400 + b"}", JSON, 413, "payload_too_large"),
])
def test_body_handling(store, content, headers, status, code):
    r = client().post("/feedback", content=content, headers=headers)
    assert (r.status_code, r.json()["error"]["code"]) == (status, code)


def test_disabled(monkeypatch):
    monkeypatch.setenv("FEEDBACK_PATH", "")
    c = client()
    r = c.post("/feedback", json=OK)
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    assert c.get("/config").json()["feedback"] is False


def test_works_without_a_model(store):
    c = client(backend="joblib", model_path="does/not/exist.joblib")
    assert c.get("/health").json()["model_loaded"] is False
    assert c.post("/feedback", json=OK).status_code == 201


def test_write_failure_is_internal_error(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("FEEDBACK_PATH", str(tmp_path))  # a directory: cannot be opened for append
    caplog.set_level(logging.ERROR, logger="api")
    r = client().post("/feedback", json={**OK, "text": SECRET})
    assert r.status_code == 500 and r.json()["error"]["code"] == "internal_error"
    assert "12345678" not in caplog.text


def test_log_has_labels_never_text(store, monkeypatch, caplog):
    monkeypatch.setenv("FEEDBACK_STORE_TEXT", "1")
    caplog.set_level(logging.INFO, logger="api")
    client().post("/feedback", json={**OK, "text": SECRET})
    logged = " ".join(r.getMessage() for r in caplog.records if r.name == "api")
    assert "card_delivery_estimate" in logged
    assert "12345678" not in logged and "Ana" not in logged


def test_concurrent_appends_stay_whole(store):
    c = client()
    def send():
        for _ in range(10):
            assert c.post("/feedback", json=OK).status_code == 201
    threads = [threading.Thread(target=send) for _ in range(8)]
    for t in threads: t.start()
    for t in threads: t.join()
    assert len(lines(store)) == 80


def test_config_defaults(store):
    assert client().get("/config").json() == {"auth_required": False, "feedback": True, "feedback_stores_text": False}


def test_config_reports_text_storage(store, monkeypatch):
    monkeypatch.setenv("FEEDBACK_STORE_TEXT", "1")
    assert client().get("/config").json()["feedback_stores_text"] is True
