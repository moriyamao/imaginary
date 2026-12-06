"""Model backends for the API (contract v1, sections 6 and 7)."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import joblib

from ml.explain import top_evidence

REPO_ROOT = Path(__file__).resolve().parent.parent
CONTRACT_LABELS: list[str] = json.loads(
    (REPO_ROOT / "docs" / "contract-labels.json").read_text(encoding="utf-8")
)
# Contract v1.2: label -> team queue. Static, trusted config; its validity is covered by tests.
ROUTES: dict[str, str] = json.loads(
    (REPO_ROOT / "docs" / "routing.json").read_text(encoding="utf-8")
)["routes"]
TOP_K = 3


class ModelLoadError(Exception):
    """The model artifact is missing, corrupt, or does not match the contract."""


@dataclass(frozen=True)
class Prediction:
    top: list[tuple[str, float]]  # TOP_K (label, score) pairs, best first
    model_version: str
    evidence: list[str]  # contract v1.3: never log these, they are the user's own words


class StubModel:
    version = "stub-0"
    review_threshold = 0.5

    def predict(self, text: str) -> Prediction:
        return Prediction(
            top=[("card_arrival", 0.6), ("card_delivery_estimate", 0.3), ("lost_or_stolen_card", 0.1)],
            model_version=self.version,
            evidence=["card", "arrived"],
        )


class JoblibModel:
    def __init__(self, model_path: Path, meta_path: Path):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            version, expected_sha, meta_labels = meta["model_version"], meta["sha256"], meta["labels"]
        except FileNotFoundError as exc:
            raise ModelLoadError(f"metadata file not found: {meta_path}") from exc
        except OSError as exc:
            raise ModelLoadError(f"metadata file unreadable: {meta_path} ({type(exc).__name__})") from exc
        except (ValueError, KeyError, TypeError) as exc:
            raise ModelLoadError(f"metadata file is invalid: {meta_path}") from exc
        threshold = meta.get("review_threshold")
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not 0 < threshold < 1:
            raise ModelLoadError("metadata review_threshold must be a number between 0 and 1 (exclusive)")

        if not model_path.is_file():
            raise ModelLoadError(f"model file not found: {model_path}")
        try:
            actual_sha = _sha256(model_path)
        except OSError as exc:
            raise ModelLoadError(f"model file unreadable: {model_path} ({type(exc).__name__})") from exc
        if actual_sha != str(expected_sha).lower():
            raise ModelLoadError(f"sha256 mismatch for {model_path}: metadata {expected_sha}, file {actual_sha}")
        if meta_labels != CONTRACT_LABELS:
            raise ModelLoadError("metadata labels do not match docs/contract-labels.json")

        # Safe only because the file's hash matched the metadata we ship (pickle runs code).
        try:
            pipeline = joblib.load(model_path)
        except Exception as exc:
            raise ModelLoadError(f"could not unpickle {model_path}: {type(exc).__name__}") from exc
        if not hasattr(pipeline, "predict_proba"):
            raise ModelLoadError("model has no predict_proba")
        if [str(c) for c in getattr(pipeline, "classes_", [])] != CONTRACT_LABELS:
            raise ModelLoadError("model classes_ do not match docs/contract-labels.json")

        self._pipeline = pipeline
        self.version = str(version)
        self.review_threshold = float(threshold)

    def predict(self, text: str) -> Prediction:
        probabilities = self._pipeline.predict_proba([text])[0]
        best = sorted(range(len(probabilities)), key=lambda i: probabilities[i], reverse=True)[:TOP_K]
        top = [(CONTRACT_LABELS[i], round(float(probabilities[i]), 4)) for i in best]
        return Prediction(
            top=top,
            model_version=self.version,
            evidence=top_evidence(self._pipeline, text, top[0][0], k=3),
        )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()
