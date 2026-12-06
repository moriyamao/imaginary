"""Artifact contract checks; never load or evaluate the official test dataset."""
import hashlib
import json
import math
from pathlib import Path

import joblib
import numpy as np
import pytest
from sklearn.pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[2]
LABELS = json.loads((ROOT / "docs/contract-labels.json").read_text(encoding="utf-8"))


def test_contract_label_set():
    assert len(LABELS) == len(set(LABELS)) == 77
    assert LABELS == sorted(LABELS)
    assert "Refund_not_showing_up" in LABELS
    assert "reverted_card_payment?" in LABELS


@pytest.fixture(scope="module")
def exported():
    model_path = ROOT / "ml/artifacts/model.joblib"
    meta_path = ROOT / "ml/artifacts/model_meta.json"
    if not model_path.exists() and not meta_path.exists():
        pytest.skip("ML artifact not delivered yet; Gate D/E must verify it after integration")
    assert model_path.is_file(), "model_meta.json exists without model.joblib"
    assert meta_path.is_file(), "model.joblib exists without model_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    digest = hashlib.sha256(model_path.read_bytes()).hexdigest()
    assert meta["sha256"] == digest
    assert meta["labels"] == LABELS
    assert isinstance(meta["model_version"], str) and meta["model_version"].strip()
    assert meta["sklearn_version"] == "1.5.2"
    threshold = meta["review_threshold"]
    assert type(threshold) in (int, float)
    assert math.isfinite(threshold) and 0 < threshold < 1
    # v1.1 changes metadata only; model bytes remain the shipped v1 artifact.
    assert digest == "69a1f6672baa26ebc7ecae3d4153e2ce9e8800030187d400300d2d9e1b537226"
    assert model_path.stat().st_size <= 25_000_000
    card = ROOT / "docs/model.md"
    assert card.is_file()
    assert digest in card.read_text(encoding="utf-8")
    # Validate trusted committed artifact integrity before deserialization.
    model = joblib.load(model_path)
    assert isinstance(model, Pipeline)
    assert list(model.classes_) == LABELS
    return model, meta


def test_artifact_loads_and_has_metadata(exported):
    model, meta = exported
    assert callable(model.predict_proba)
    assert meta["sha256"]


def test_artifact_probabilities_labels_and_edge_inputs(exported):
    model, _ = exported
    samples = ["My card never arrived", "", " ", "x" * 100_000, "卡 😀"]
    probabilities = model.predict_proba(samples)
    assert isinstance(probabilities, np.ndarray)
    assert probabilities.shape == (len(samples), 77)
    assert np.isfinite(probabilities).all()
    assert ((probabilities >= 0) & (probabilities <= 1)).all()
    np.testing.assert_allclose(probabilities.sum(axis=1), 1, atol=1e-6)
    predictions = model.predict(samples)
    assert len(predictions) == len(samples)
    assert set(predictions) <= set(LABELS)
    np.testing.assert_array_equal(model.predict_proba(samples), probabilities)
