"""Request bodies are read with a hard cap (solo mode, written before the implementation).

A chunked request has no Content-Length, so the size check must happen while streaming:
the server must stop reading soon after the limit instead of buffering everything.
"""
import asyncio

from api.main import read_capped

CHUNK = 1024


class StreamingRequest:
    def __init__(self, total_chunks=None):
        self.total_chunks = total_chunks  # None = endless body
        self.consumed = 0

    async def stream(self):
        n = 0
        while self.total_chunks is None or n < self.total_chunks:
            n += 1
            self.consumed += CHUNK
            yield b"x" * CHUNK


def run(coro):
    return asyncio.run(coro)


def test_stops_reading_soon_after_the_limit():
    req = StreamingRequest(total_chunks=None)
    assert run(read_capped(req, 16_384)) is None
    assert req.consumed <= 16_384 + CHUNK


def test_returns_whole_body_under_the_limit():
    req = StreamingRequest(total_chunks=4)
    body = run(read_capped(req, 16_384))
    assert body == b"x" * 4 * CHUNK


def test_exactly_at_the_limit_is_allowed():
    req = StreamingRequest(total_chunks=16)
    assert run(read_capped(req, 16 * CHUNK)) == b"x" * 16 * CHUNK
