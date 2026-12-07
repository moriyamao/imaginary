"""The request log never carries raw control or formatting characters from the URL path.

The path is client input. Decoded, `%1b[2J` is a terminal escape that clears the operator's
screen, and `%e2%80%ae` reverses how the rest of the line is displayed. Written before the fix.
"""
import logging
import unicodedata

import pytest
from fastapi.testclient import TestClient

from api.main import create_app


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(backend="stub"))


def request_lines(caplog):
    return [r.getMessage() for r in caplog.records if r.name == "api" and r.getMessage().startswith("GET ")]


def unsafe(line):
    # Cc control, Cf format (bidi overrides, zero-width), Cs/Co/Cn: none belong in a log line.
    return [c for c in line if unicodedata.category(c).startswith("C")]


@pytest.mark.parametrize("raw, logged", [
    ("/%1b[2Jcleared", "/%1B%5B2Jcleared"),
    ("/x%00y", "/x%00y"),
    ("/%e2%80%ae-rtl", "/%E2%80%AE-rtl"),
    ("/a%0d%0afake%20line", "/a%0D%0Afake%20line"),
    ("/%e2%80%8bzero-width", "/%E2%80%8Bzero-width"),
])
def test_control_characters_in_path_are_escaped(client, caplog, raw, logged):
    caplog.set_level(logging.INFO, logger="api")
    assert client.get(raw).status_code == 404
    lines = request_lines(caplog)
    assert len(lines) == 1
    assert unsafe(lines[0]) == []
    assert lines[0] == f"GET {logged} 404 " + lines[0].rsplit(" ", 1)[1]


@pytest.mark.parametrize("path", ["/health", "/static/app.js", "/"])
def test_ordinary_paths_are_logged_unchanged(client, caplog, path):
    caplog.set_level(logging.INFO, logger="api")
    client.get(path)
    assert request_lines(caplog)[0].startswith(f"GET {path} 200 ")
