"""Contract v1.3 section 6a tests, authored before reading PR #35.

Invented features and manually controlled coefficients only: no dataset, refit of
the shipped model, or official-test evaluation. Run: python -m pytest
"""
import hashlib
import json
import logging
from pathlib import Path

import numpy as np
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[2]
LABELS = json.loads((ROOT / "docs/contract-labels.json").read_text(encoding="utf-8"))


def explain(*args, **kwargs):
    # Import must fail if the adopted helper is absent, never silently skip.
    from ml.explain import top_evidence
    return top_evidence(*args, **kwargs)


def example_pipeline(*, ngrams=False, weights=None):
    terms = ["alpha", "beta", "gamma", "delta"]
    if ngrams:
        terms += ["alpha beta", "beta gamma", "gamma delta"]
    vectorizer = TfidfVectorizer(vocabulary=terms, use_idf=False, norm=None,
                                ngram_range=(1, 2) if ngrams else (1, 1))
    vectorizer.fit(["alpha beta gamma delta"])
    classifier = LogisticRegression()
    classifier.classes_ = np.array(LABELS)
    classifier.coef_ = np.zeros((77, len(terms)))
    classifier.coef_[LABELS.index("card_arrival")] = (
        weights if weights is not None else [1, 2, 2, -1])
    classifier.intercept_ = np.zeros(77)
    classifier.n_features_in_ = len(terms)
    return Pipeline([("tfidf", vectorizer), ("lr", classifier)])


@pytest.mark.parametrize("k,expected", [
    (0, []), (1, ["beta"]), (2, ["beta", "gamma"]),
    (3, ["beta", "gamma", "alpha"]),
])
def test_positive_contributions_rank_then_lexical_ties(k, expected):
    pipeline = example_pipeline()
    assert explain(pipeline, "alpha beta gamma delta", "card_arrival", k=k) == expected


def test_default_three_and_exact_class_row():
    pipeline = example_pipeline()
    pipeline[-1].coef_[LABELS.index("lost_or_stolen_card")] = [4, -1, 1, 3]
    assert explain(pipeline, "alpha beta gamma delta", "card_arrival") == [
        "beta", "gamma", "alpha"]
    assert explain(pipeline, "alpha beta gamma delta", "lost_or_stolen_card") == [
        "alpha", "delta", "gamma"]


def test_term_frequency_changes_rank_not_just_coefficients():
    pipeline = example_pipeline()
    assert explain(pipeline, "alpha alpha alpha beta gamma", "card_arrival") == [
        "alpha", "beta", "gamma"]


def test_absent_features_never_enter_evidence():
    pipeline = example_pipeline()
    pipeline[-1].coef_[LABELS.index("card_arrival")] = [1000, 2, 3, 999]
    assert explain(pipeline, "beta gamma", "card_arrival") == ["gamma", "beta"]


@pytest.mark.parametrize("text", ["", "   ", "unseenword", "x ! 9"])
def test_empty_or_analyzer_oov_is_empty(text):
    assert explain(example_pipeline(), text, "card_arrival") == []


@pytest.mark.parametrize("weights", [[0, 0, 0, 0], [-1, -2, -3, -4]])
def test_zero_and_negative_contributions_excluded(weights):
    assert explain(example_pipeline(weights=weights),
                   "alpha beta gamma delta", "card_arrival") == []


def test_one_positive_returns_only_one():
    assert explain(example_pipeline(weights=[0, -2, 0.5, -4]),
                   "alpha beta gamma delta", "card_arrival") == ["gamma"]


def test_lowercasing_bigrams_and_punctuation_use_analyzer_features():
    pipeline = example_pipeline(ngrams=True, weights=[1, 1, 0, -1, 3, 2, 0])
    # "alpha beta" does not literally occur in this message.
    assert explain(pipeline, "ALPHA, BETA; GAMMA!", "card_arrival") == [
        "alpha beta", "beta gamma", "alpha"]


def test_ties_use_feature_names_not_vocabulary_indices():
    pipeline = example_pipeline(ngrams=True, weights=[2, 2, 2, 2, 2, 2, 2])
    assert explain(pipeline, "alpha beta gamma delta", "card_arrival") == [
        "alpha", "alpha beta", "beta"]


@pytest.mark.parametrize("k", [-1, 4, 99, 1.0, 0.0, True, False, None, "3", [], {}])
def test_invalid_k_raises_value_error(k):
    with pytest.raises(ValueError):
        explain(example_pipeline(), "alpha beta", "card_arrival", k=k)


def test_unknown_label_raises_value_error():
    with pytest.raises(ValueError):
        explain(example_pipeline(), "alpha beta", "not_a_contract_label")


@pytest.mark.parametrize("shape", [(76, 4), (78, 4), (77, 3), (77, 5), (4,)])
def test_coefficient_shape_mismatch_raises_value_error(shape):
    pipeline = example_pipeline()
    pipeline[-1].coef_ = np.zeros(shape)
    with pytest.raises(ValueError):
        explain(pipeline, "alpha beta", "card_arrival")


def test_helper_does_not_mutate_pipeline_or_predictions(caplog):
    pipeline = example_pipeline()
    raw = "ALPHA, beta gamma delta QA_PRIVATE_EVIDENCE_SENTINEL"
    before_coef = pipeline[-1].coef_.copy()
    before_vocab = dict(pipeline[0].vocabulary_)
    before_probs = pipeline.predict_proba([raw]).copy()
    with caplog.at_level(logging.DEBUG):
        first = explain(pipeline, raw, "card_arrival")
        assert explain(pipeline, raw, "card_arrival") == first
    np.testing.assert_array_equal(pipeline[-1].coef_, before_coef)
    np.testing.assert_array_equal(pipeline.predict_proba([raw]), before_probs)
    assert pipeline[0].vocabulary_ == before_vocab
    assert raw not in caplog.text
    assert all(term not in caplog.text for term in first)


def test_frozen_model_checksum_unchanged():
    # Existing artifact tests separately load and check the complete model/card.
    path = ROOT / "ml/artifacts/model.joblib"
    if not path.exists():
        pytest.skip("Frozen model artifact absent; helper tests use invented features")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == (
        "69a1f6672baa26ebc7ecae3d4153e2ce9e8800030187d400300d2d9e1b537226")
