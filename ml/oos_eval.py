"""Evaluate the frozen Banking77 review flag on CLINC150's OOS benchmark."""

from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from urllib.request import urlopen

import joblib
import numpy as np
import sklearn

ROOT = Path(__file__).resolve().parents[1]
CLINC_COMMIT = "828f8093932c8fe6ca7936c3d2e52903b1c523de"
CLINC_SHA256 = "36923c3705a59e08fe9c3883d8bc2dd966ef93e22cb78ac41171782a698d56e0"
CLINC_URL = f"https://raw.githubusercontent.com/clinc/oos-eval/{CLINC_COMMIT}/data/data_full.json"
MODEL_SHA256 = "69a1f6672baa26ebc7ecae3d4153e2ce9e8800030187d400300d2d9e1b537226"
REVIEW_THRESHOLD = 0.4358


def load_oos() -> list[str]:
    """Download the pinned source, use only oos_test, and retain no local copy."""
    with urlopen(CLINC_URL, timeout=45) as response:
        payload = response.read(5_000_001)
    if len(payload) > 5_000_000 or sha256(payload).hexdigest() != CLINC_SHA256:
        raise ValueError("CLINC150 data_full.json did not match its pinned SHA-256.")
    rows = json.loads(payload)["oos_test"]
    if len(rows) != 1_000 or any(
        not isinstance(row, list) or len(row) != 2 or row[1] != "oos"
        or not isinstance(row[0], str) or not row[0].strip() or len(row[0]) > 1_000
        for row in rows
    ):
        raise ValueError("Unexpected CLINC150 oos_test shape or invalid input.")
    return [row[0] for row in rows]


def main() -> None:
    artifacts = ROOT / "ml" / "artifacts"
    meta = json.loads((artifacts / "model_meta.json").read_text(encoding="utf-8"))
    labels = json.loads((ROOT / "docs" / "contract-labels.json").read_text(encoding="utf-8"))
    payload = (artifacts / "model.joblib").read_bytes()
    if (
        sha256(payload).hexdigest() != MODEL_SHA256
        or meta["sha256"] != MODEL_SHA256
        or meta["review_threshold"] != REVIEW_THRESHOLD
        or sklearn.__version__ != meta["sklearn_version"]
        or meta["labels"] != labels
    ):
        raise ValueError("Use the shipped Banking77 model, metadata, and pinned environment.")
    model = joblib.load(BytesIO(payload))  # Only after verifying the trusted artifact hash.
    if model.classes_.tolist() != labels:
        raise ValueError("Model classes do not match the frozen label order.")

    texts = load_oos()
    probabilities = model.predict_proba(texts)
    if probabilities.shape != (len(texts), len(labels)) or not np.isfinite(probabilities).all():
        raise ValueError("Unexpected probability output from the frozen model.")
    # Match /predict: first class on a tie, then Python round(..., 4).
    top = probabilities.argmax(axis=1)
    scores = np.array([round(float(p[i]), 4) for p, i in zip(probabilities, top, strict=True)])
    flagged = scores < REVIEW_THRESHOLD
    count = int(flagged.sum())
    quantiles = (0, 10, 25, 50, 75, 90, 95, 100)
    distribution = {
        f"p{q}": round(float(value), 6)
        for q, value in zip(quantiles, np.percentile(scores, quantiles), strict=True)
    }
    assignments = Counter(labels[i] for i in top)
    common = sorted(assignments.items(), key=lambda pair: (-pair[1], pair[0]))[:5]
    result = {
        "dataset": "CLINC150 oos_test", "dataset_commit": CLINC_COMMIT,
        "dataset_sha256": CLINC_SHA256, "model_sha256": MODEL_SHA256,
        "review_threshold": REVIEW_THRESHOLD, "examples": len(texts),
        "flagged": count, "flagged_rate": count / len(texts),
        "not_flagged": len(texts) - count, "not_flagged_rate": (len(texts) - count) / len(texts),
        "equal_to_threshold": int(np.count_nonzero(scores == REVIEW_THRESHOLD)),
        "score_mean": round(float(scores.mean()), 6), "score_percentiles": distribution,
        "most_common_assigned_labels": dict(common),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
