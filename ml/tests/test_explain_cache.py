"""Evidence feature-name caching (solo mode, written before the implementation).

Behaviour must not change: same evidence as recomputing names every call, names computed once
per fitted vectorizer, and a refit vectorizer must not reuse stale names.
"""
from pathlib import Path

import joblib
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from ml.explain import top_evidence

ARTIFACT = Path(__file__).resolve().parents[1] / "artifacts" / "model.joblib"
TEXTS = [
    "I still haven't received my new card, it's been two weeks.",
    "I was charged twice for the same coffee",
    "someone stole my phone",
    "zzzz qqqq",
]


class CountingVectorizer(TfidfVectorizer):
    calls = 0

    def get_feature_names_out(self, input_features=None):
        CountingVectorizer.calls += 1
        return super().get_feature_names_out(input_features)


def small_pipeline(docs, labels):
    pipe = Pipeline([("tfidf", CountingVectorizer()), ("lr", LogisticRegression(max_iter=200))])
    return pipe.fit(docs, labels)


def reference_evidence(pipeline, text, label, k=3):
    """The pre-cache algorithm, recomputing names on every call."""
    vec, clf = pipeline.named_steps["tfidf"], pipeline.named_steps["lr"]
    row = vec.transform([text]).tocsr()
    weights = row.data * clf.coef_[clf.classes_.tolist().index(label), row.indices]
    names = TfidfVectorizer.get_feature_names_out(vec)
    ranked = sorted((-w, str(names[i])) for i, w in zip(row.indices, weights) if w > 0)
    return [n for _, n in ranked[:k]]


def test_names_computed_once_per_vectorizer():
    pipe = small_pipeline(["card arrived late", "card stolen phone", "fee charged twice"], ["a", "b", "c"])
    CountingVectorizer.calls = 0
    for _ in range(5):
        top_evidence(pipe, "my card arrived", "a")
    assert CountingVectorizer.calls <= 1


def test_refit_does_not_reuse_stale_names():
    # Three classes: binary logistic regression keeps a single coefficient row.
    pipe = small_pipeline(["card arrived", "phone stolen", "fee charged"], ["a", "b", "c"])
    assert top_evidence(pipe, "card arrived", "a") == reference_evidence(pipe, "card arrived", "a")
    pipe.fit(["brand new words", "other vocabulary here", "third set terms"], ["a", "b", "c"])  # new vocabulary
    assert top_evidence(pipe, "brand new words", "a") == reference_evidence(pipe, "brand new words", "a")


@pytest.mark.skipif(not ARTIFACT.exists(), reason="model artifact not present")
def test_shipped_model_evidence_unchanged():
    pipe = joblib.load(ARTIFACT)
    for text in TEXTS:
        label = pipe.classes_[pipe.predict_proba([text])[0].argmax()]
        assert top_evidence(pipe, text, label) == reference_evidence(pipe, text, label), text
