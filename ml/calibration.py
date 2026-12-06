"""Measure top-label reliability on the fixed Banking77 validation split only."""

import argparse
import csv
import io
import json
import sys
from urllib.request import urlopen

import numpy as np
import sklearn
from sklearn.model_selection import train_test_split
from threadpoolctl import threadpool_limits

from ml.download_data import REVISION, ROOT, URL, verify
from ml.train import SEED, fit, make_pipeline

THRESHOLD = 0.4358
BINS = 10


def load_train() -> tuple[list[str], list[str]]:
    """Read the hash-checked official train file, never the official test file."""
    with urlopen(f"{URL}/{REVISION}/banking_data/train.csv", timeout=45) as response:
        payload = verify("train.csv", response.read(2_000_000))
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8"), newline=""))
    if reader.fieldnames != ["text", "category"]:
        raise ValueError("Unexpected Banking77 training columns.")
    rows = list(reader)
    labels = json.loads((ROOT / "docs" / "contract-labels.json").read_text(encoding="utf-8"))
    if len(rows) != 10_003 or {row["category"] for row in rows} != set(labels):
        raise ValueError("Unexpected Banking77 training row count or categories.")
    return [row["text"] for row in rows], [row["category"] for row in rows]


def summarize(scores: np.ndarray, correct: np.ndarray) -> dict:
    """Compute fixed-bin reliability and cutoff statistics from API-style scores."""
    # Integer ten-thousandths keep exact decimal bin boundaries reproducible.
    units = np.rint(scores * 10_000).astype(int)
    bin_id = np.minimum(units // 1_000, BINS - 1)

    def stats(mask: np.ndarray) -> dict:
        count = int(mask.sum())
        hits = int(correct[mask].sum())
        return {
            "count": count, "correct": hits,
            "mean_score": float(scores[mask].mean()) if count else None,
            "accuracy": hits / count if count else None,
        }

    bins = [
        {"lower": i / BINS, "upper": (i + 1) / BINS, **stats(bin_id == i)}
        for i in range(BINS)
    ]
    ece = sum(
        row["count"] * abs(row["mean_score"] - row["accuracy"])
        for row in bins if row["count"]
    ) / len(scores)
    cutoff = round(THRESHOLD * 10_000)
    return {
        "ece": ece, "bins": bins, "overall": stats(np.ones(len(scores), dtype=bool)),
        "cutoff": THRESHOLD, "at_or_above": stats(units >= cutoff),
        "below": stats(units < cutoff), "exactly_at_cutoff": int((units == cutoff).sum()),
    }


def evaluate() -> dict:
    if sys.version_info[:2] != (3, 11) or sklearn.__version__ != "1.5.2":
        raise ValueError("Use Python 3.11 and the pinned scikit-learn 1.5.2.")
    texts, target = load_train()
    xt, xv, yt, yv = train_test_split(
        texts, target, test_size=0.10, stratify=target, random_state=SEED
    )
    with threadpool_limits(limits=1):
        model = fit(make_pipeline("word"), xt, yt)
        probabilities = model.predict_proba(xv)
    top = probabilities.argmax(axis=1)
    scores = np.array([round(float(row[i]), 4) for row, i in zip(probabilities, top, strict=True)])
    correct = model.classes_[top] == yv
    return {"seed": SEED, "fit_rows": len(xt), "validation_rows": len(xv), **summarize(scores, correct)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print the same aggregates as JSON")
    args = parser.parse_args()
    report = evaluate()
    if args.json:
        print(json.dumps(report, indent=2))
        return

    print(f"Banking77 validation: {report['validation_rows']} rows, seed {report['seed']}")
    print("| Score bin | Count | Mean score | Accuracy |")
    print("| --- | ---: | ---: | ---: |")
    for row in report["bins"]:
        right = "]" if row["upper"] == 1 else ")"
        mean = f"{row['mean_score']:.4f}" if row["count"] else "—"
        accuracy = f"{row['accuracy']:.4f}" if row["count"] else "—"
        print(f"| [{row['lower']:.1f}, {row['upper']:.1f}{right} | {row['count']} | {mean} | {accuracy} |")
    print(f"Top-label ECE: {report['ece']:.6f}")
    for key, name in (("overall", "All"), ("at_or_above", "Accepted"), ("below", "Flagged")):
        row = report[key]
        accuracy = f"{row['accuracy']:.2%}" if row["count"] else "—"
        print(f"{name}: {row['correct']}/{row['count']} correct ({accuracy})")
    print(f"Review cutoff: {THRESHOLD:.4f} (equality accepted)")


if __name__ == "__main__":
    main()
