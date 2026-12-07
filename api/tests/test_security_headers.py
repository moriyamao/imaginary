"""Security headers on every response (solo-mode hardening, written before the implementation)."""
import pytest
from fastapi.testclient import TestClient

from api.main import create_app

EXPECTED = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
}
CSP_DIRECTIVES = [
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    "connect-src 'self'",
    "frame-ancestors 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "object-src 'none'",
]


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(backend="stub"))


@pytest.mark.parametrize("method, path, body", [
    ("GET", "/", None),
    ("GET", "/static/app.js", None),
    ("GET", "/health", None),
    ("POST", "/predict", {"text": "my card has not arrived"}),
    ("POST", "/predict", {"text": "   "}),          # 400 error response
    ("POST", "/predict/batch", {"texts": ["a"]}),
    ("GET", "/does-not-exist", None),               # 404 error response
])
def test_every_response_has_security_headers(client, method, path, body):
    r = client.request(method, path, json=body)
    for name, value in EXPECTED.items():
        assert r.headers.get(name) == value, (path, name)
    csp = r.headers.get("content-security-policy", "")
    for directive in CSP_DIRECTIVES:
        assert directive in csp, (path, directive)
    assert "unsafe-inline" not in csp and "unsafe-eval" not in csp


def test_page_has_no_inline_script_or_style(client):
    # The CSP forbids inline code, so the page must not rely on any.
    html = client.get("/").text.lower()
    assert "<script>" not in html and "onclick=" not in html and "<style" not in html and " style=" not in html
