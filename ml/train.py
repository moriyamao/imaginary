"""Fit on Banking77 and run one official test evaluation after freezing."""
import csv
import io
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from itertools import combinations
from pathlib import Path

import joblib
import numpy as np
import scipy
import sklearn
from sklearn.dummy import DummyClassifier
from sklearn.exceptions import ConvergenceWarning
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_recall_fscore_support
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline
from threadpoolctl import threadpool_limits
import warnings

from ml.download_data import RAW, ROOT, read_verified

SEED = 42
THRESHOLD = 0.85
VERSION = "banking77-tfidf-lr-1.0.0"
ARTIFACTS = ROOT / "ml" / "artifacts"
REPORT = ROOT / "ml" / "evaluation.json"
LOCK = RAW / "official-test.json"


def load_rows(name: str, expected: int, labels: list[str]) -> tuple[list[str], list[str]]:
    reader = csv.DictReader(io.StringIO(read_verified(name).decode("utf-8"), newline=""))
    if reader.fieldnames != ["text", "category"]:
        raise ValueError(f"{name}: unexpected columns")
    rows = list(reader)
    if (
        len(rows) != expected
        or any(set(row) != {"text", "category"} or not row["text"] or not row["text"].strip() for row in rows)
        or {row["category"] for row in rows} != set(labels)
    ):
        raise ValueError(f"{name}: unexpected rows, empty texts, or labels")
    return [row["text"] for row in rows], [row["category"] for row in rows]


def key(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def audit(splits: dict) -> dict:
    partition = {}
    counts = {}
    for split, (texts, y) in splits.items():
        normalized = [key(x) for x in texts]
        partition[split] = set(normalized)
        categories = Counter(y)
        counts[split] = {
            "rows": len(texts),
            "class_counts": dict(sorted(categories.items())),
            "min_class_count": min(categories.values()),
            "max_class_count": max(categories.values()),
            "duplicate_rows": len(texts) - len(partition[split]),
        }
    union_labels = {}
    for texts, y in splits.values():
        for text, label in zip(texts, y, strict=True):
            union_labels.setdefault(key(text), set()).add(label)
    return {
        "normalization": "NFKC, casefold, collapse whitespace; punctuation retained",
        "splits": counts,
        "shared_distinct_texts": {
            f"{a}__{b}": len(partition[a] & partition[b]) for a, b in combinations(partition, 2)
        },
        "distinct_texts_with_conflicting_labels": sum(len(v) > 1 for v in union_labels.values()),
    }


def make_pipeline(candidate: str) -> Pipeline:
    word = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)
    features = word
    strength = 8.0
    if candidate == "word_char":
        char = TfidfVectorizer(
            analyzer="char_wb", ngram_range=(3, 5), min_df=3, max_features=11000,
            sublinear_tf=True,
        )
        features = FeatureUnion([("word", word), ("char", char)], transformer_weights={"char": 0.8})
        strength = 10.0
    return Pipeline([
        ("tfidf", features),
        ("lr", LogisticRegression(C=strength, max_iter=700, random_state=SEED)),
    ])


def fit(model: Pipeline, texts: list[str], y: list[str]) -> Pipeline:
    with warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        return model.fit(texts, y)


def metrics(y: list[str], result, labels: list[str]) -> dict:
    return {
        "macro_f1": float(f1_score(y, result, labels=labels, average="macro", zero_division=0)),
        "accuracy": float(accuracy_score(y, result)),
    }


def dump_json(path: Path, content: dict) -> None:
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def smoke(model: Pipeline, labels: list[str]) -> None:
    if not isinstance(model, Pipeline) or model.classes_.tolist() != labels:
        raise ValueError("Artifact does not match the ordered contract labels.")
    examples = ["my card still hasn't arrived", "", "card " * 250]
    out = model.predict_proba(examples)
    if (
        not isinstance(out, np.ndarray) or out.shape != (3, 77)
        or not np.all(np.isfinite(out)) or np.any(out < 0) or np.any(out > 1)
        or not np.allclose(out.sum(axis=1), 1)
        or not set(model.predict(examples)).issubset(labels)
    ):
        raise ValueError("Artifact failed probability and label checks.")


def privacy_check(texts: list[str]) -> None:
    # No raw records or matched strings are printed. Flag typical direct identifiers.
    identifiers = re.compile(
        r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b|\b(?:\d[ -]?){12,18}\d\b"
    )
    if any(identifiers.search(x) for x in texts):
        raise ValueError("Possible email or long account number detected; review privately before export.")


def main() -> None:
    if LOCK.exists():
        sys.exit("Official test already reserved or scored in this data directory. Use python -m ml.evaluate.")
    if sys.version_info[:2] != (3, 11) or (sklearn.__version__, joblib.__version__) != ("1.5.2", "1.4.2"):
        sys.exit("Use Python 3.11 and the pinned requirements before training.")
    labels = json.loads((ROOT / "docs" / "contract-labels.json").read_text(encoding="utf-8"))
    source = json.loads(read_verified("categories.json"))
    if labels != sorted(set(labels)) or len(labels) != 77 or labels != sorted(source):
        raise ValueError("Pinned categories do not match contract.")
    texts, y = load_rows("train.csv", 10003, labels)
    privacy_check(texts)
    xt, xv, yt, yv = train_test_split(texts, y, test_size=0.10, stratify=y, random_state=SEED)
    splits = {"train": (xt, yt), "validation": (xv, yv)}
    before = audit(splits)
    print(json.dumps(before, sort_keys=True), flush=True)

    majority = DummyClassifier(strategy="most_frequent")
    majority.fit(np.zeros((len(yt), 1)), yt)
    validation = {"majority": metrics(yv, majority.predict(np.zeros((len(yv), 1))), labels)}
    with threadpool_limits(limits=1):
        baseline = fit(make_pipeline("word"), xt, yt)
        validation["word"] = metrics(yv, baseline.predict(xv), labels)
        choice = "word"
        if validation["word"]["macro_f1"] < THRESHOLD:
            improvement = fit(make_pipeline("word_char"), xt, yt)
            validation["word_char"] = metrics(yv, improvement.predict(xv), labels)
            if validation["word_char"]["macro_f1"] > validation["word"]["macro_f1"]:
                choice = "word_char"
        print(json.dumps({"validation": validation, "frozen_candidate": choice}), flush=True)
        final = fit(make_pipeline(choice), texts, y)

    # Reserve the one-run slot before writes so parallel calls cannot both reach test.
    with LOCK.open("x", encoding="utf-8") as lock:
        json.dump({"candidate": choice, "stage": "frozen"}, lock)
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    model_path = ARTIFACTS / "model.joblib"
    temp = ARTIFACTS / "model.tmp"
    joblib.dump(final, temp, compress=3, protocol=5)
    size = temp.stat().st_size
    if size > 25_000_000:
        temp.unlink()
        raise ValueError("Model exceeds the D6 artifact limit.")
    digest = sha256(temp.read_bytes()).hexdigest()
    final = joblib.load(temp)  # created above, not an external pickle
    smoke(final, labels)
    temp.replace(model_path)
    date = datetime.now(timezone.utc).isoformat(timespec="seconds")
    meta = {
        "model_version": VERSION, "sha256": digest, "labels": labels,
        "sklearn_version": sklearn.__version__, "trained_at": date,
    }
    dump_json(ARTIFACTS / "model_meta.json", meta)

    # The official texts and labels are first inspected after freeze and export.
    x_test, y_test = load_rows("test.csv", 3080, labels)
    if set(Counter(y_test).values()) != {40}:
        raise ValueError("Unexpected official test class counts.")
    audit_result = audit({**splits, "test": (x_test, y_test)})
    guessed = final.predict(x_test)
    scored = metrics(y_test, guessed, labels)
    prec, rec, f1, support = precision_recall_fscore_support(
        y_test, guessed, labels=labels, zero_division=0
    )
    report = {
        "trained_at": date, "seed": SEED, "candidate": choice, "validation": validation,
        "official_test": scored, "ship_threshold": THRESHOLD,
        "meets_threshold": scored["macro_f1"] >= THRESHOLD,
        "audit": audit_result, "labels": labels, "model_sha256": digest, "model_bytes": size,
        "versions": {
            "python": ".".join(map(str, sys.version_info[:3])), "sklearn": sklearn.__version__,
            "joblib": joblib.__version__, "numpy": np.__version__, "scipy": scipy.__version__,
        },
        "per_class": {
            label: {"precision": float(p), "recall": float(r), "f1": float(f), "support": int(n)}
            for label, p, r, f, n in zip(labels, prec, rec, f1, support, strict=True)
        },
        "confusion_matrix": confusion_matrix(y_test, guessed, labels=labels).tolist(),
    }
    dump_json(REPORT, report)
    dump_json(LOCK, {"candidate": choice, "stage": "scored", "sha256": digest})
    print(json.dumps({"official_test": scored, "meets_threshold": report["meets_threshold"]}))


if __name__ == "__main__":
    main()
