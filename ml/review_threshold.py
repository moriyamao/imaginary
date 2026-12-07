"""Select the human-review cutoff reproducibly (rule from docs/model.md, v1.1).

Fit the unchanged word TF-IDF + logistic-regression recipe on the seed-42 90% fit partition of
the hash-checked official train file, score the 10% validation rows, round top scores to four
decimals like the API, and choose the lowest four-decimal cutoff whose accepted set
(score >= cutoff) is non-empty and at least 95% correct. The official test file is never read.

    python -m ml.review_threshold               # print the cutoff and its validation numbers
    python -m ml.review_threshold --write-meta  # also store it in ml/artifacts/model_meta.json
"""
import argparse
import json
import sys

import numpy as np
import sklearn
from sklearn.model_selection import train_test_split
from threadpoolctl import threadpool_limits

from ml.calibration import load_train
from ml.download_data import ROOT
from ml.train import SEED, fit, make_pipeline

TARGET = 0.95
META = ROOT / "ml" / "artifacts" / "model_meta.json"


def validation_scores() -> tuple[np.ndarray, np.ndarray]:
    """Top-class scores (rounded to 4 decimals) and correctness on the seed-42 validation rows."""
    if sys.version_info[:2] != (3, 11) or sklearn.__version__ != "1.5.2":
        raise ValueError("Use Python 3.11 and the pinned scikit-learn 1.5.2.")
    texts, target = load_train()
    xt, xv, yt, yv = train_test_split(texts, target, test_size=0.10, stratify=target, random_state=SEED)
    with threadpool_limits(limits=1):
        model = fit(make_pipeline("word"), xt, yt)
        probabilities = model.predict_proba(xv)
    top = probabilities.argmax(axis=1)
    scores = np.array([round(float(row[i]), 4) for row, i in zip(probabilities, top, strict=True)])
    return scores, model.classes_[top] == np.asarray(yv)


def select_cutoff(scores: np.ndarray, correct: np.ndarray, target: float = TARGET) -> dict | None:
    """Lowest cutoff in 0.0001..0.9999 whose accepted set is non-empty and >= target correct."""
    scores, correct = np.asarray(scores, dtype=float), np.asarray(correct, dtype=bool)
    if scores.shape != correct.shape or scores.ndim != 1:
        raise ValueError("scores and correct must be 1-D arrays of the same length.")
    units = np.rint(scores * 10_000).astype(int)  # integer score units: no float edge cases
    for cutoff in range(1, 10_000):
        accepted = units >= cutoff
        n = int(accepted.sum())
        if n == 0:
            return None
        right = int(correct[accepted].sum())
        if right >= target * n:
            return {
                "cutoff": cutoff / 10_000,
                "accepted": n,
                "accepted_correct": right,
                "flagged": int(len(units) - n),
                "rows": int(len(units)),
            }
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write-meta", action="store_true", help="store the cutoff in model_meta.json")
    args = parser.parse_args()
    result = select_cutoff(*validation_scores())
    if result is None:
        sys.exit(f"No cutoff reaches {TARGET:.0%} accepted accuracy; do not serve with the strict loader.")
    print(f"Review cutoff: {result['cutoff']:.4f} (equality accepted)")
    print(f"Accepted: {result['accepted_correct']}/{result['accepted']} correct "
          f"({result['accepted_correct'] / result['accepted']:.2%}); "
          f"flagged {result['flagged']}/{result['rows']}")
    if args.write_meta:
        meta = json.loads(META.read_text(encoding="utf-8"))
        meta["review_threshold"] = result["cutoff"]
        META.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"Wrote review_threshold to {META.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
