"""Inference must not block the event loop (written before the fix).

Measured on the real model: a 100-message batch takes ~128 ms, and a /health request sent during
it took ~126 ms instead of ~2 ms, because the async handlers ran CPU-bound predict() on the loop.
"""
import asyncio
import time

import httpx2 as httpx
import pytest

from api.main import create_app
from api.model import StubModel

SLOW = 0.5  # seconds per predict() call in these tests


@pytest.fixture
def slow_app(monkeypatch):
    original = StubModel.predict

    def slow_predict(self, text):
        time.sleep(SLOW)  # stands in for CPU-bound sklearn work
        return original(self, text)

    monkeypatch.setattr(StubModel, "predict", slow_predict)
    return create_app(backend="stub")


async def health_during(app, path, body):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        start = time.perf_counter()
        slow = asyncio.create_task(client.post(path, json=body))
        await asyncio.sleep(0.05)
        health = await client.get("/health")
        health_at = time.perf_counter() - start
        finished_first = slow.done()
        prediction = await slow
    return health, health_at, finished_first, prediction


@pytest.mark.parametrize("path, body", [
    ("/predict", {"text": "where is my card"}),
    ("/predict/batch", {"texts": ["where is my card"]}),
])
def test_health_answers_while_a_prediction_runs(slow_app, path, body):
    health, health_at, finished_first, prediction = asyncio.run(health_during(slow_app, path, body))
    assert health.status_code == 200
    assert not finished_first, "/health had to wait for the prediction to finish"
    assert health_at < SLOW / 2
    assert prediction.status_code == 200
    assert "content-security-policy" in prediction.headers
