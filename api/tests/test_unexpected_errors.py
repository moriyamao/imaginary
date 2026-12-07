"""Malformed input and unexpected failures still get the contract's error shape (written before the fix).

Deeply nested JSON (`[[[[...`) makes `json.loads` raise RecursionError, which is not a
ValueError, so it escaped as Starlette's plain-text 500 with no security headers. Contract
section 4: bad JSON is 400 `invalid_request`; any other server failure is 500 `internal_error`.
"""
import logging

import pytest
from fastapi.testclient import TestClient

from api.main import create_app

JSON = {"Content-Type": "application/json"}


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(backend="stub"), raise_server_exceptions=False)


@pytest.mark.parametrize("path, body", [
    ("/predict", b"[" * 5_000),
    ("/predict", b'{"text": ' + b"[" * 5_000),
    ("/predict/batch", b"[" * 50_000),
    ("/predict/batch", b'{"texts": ' + b"{\"a\":" * 10_000),
])
def test_deeply_nested_json_is_invalid_request(client, path, body):
    r = client.post(path, content=body, headers=JSON)
    assert r.status_code == 400
    assert r.json() == {"error": {"code": "invalid_request", "message": "body must be valid UTF-8 JSON"}}
    assert "content-security-policy" in r.headers


def test_moderate_nesting_is_still_parsed(client):
    # 100 levels is legal JSON; it fails validation (422), not parsing.
    r = client.post("/predict", content=b'{"text": ' + b"[" * 100 + b"]" * 100 + b"}", headers=JSON)
    assert r.status_code == 422


def test_unexpected_failure_uses_the_error_shape(client, monkeypatch, caplog):
    import api.main
    monkeypatch.setattr(api.main, "ROUTES", {})  # a label with no queue: KeyError outside the model call
    caplog.set_level(logging.ERROR, logger="api")
    r = client.post("/predict", json={"text": "secret customer words"})
    assert r.status_code == 500
    assert r.json() == {"error": {"code": "internal_error", "message": "internal error"}}
    assert r.headers["content-type"].startswith("application/json")
    assert "content-security-policy" in r.headers
    logged = " ".join(rec.getMessage() for rec in caplog.records if rec.name == "api")
    assert "KeyError" in logged
    assert "secret" not in logged
