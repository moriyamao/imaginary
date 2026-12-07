"""Positive word-feature evidence for the shipped Banking77 pipeline."""

import weakref

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

# Feature names per fitted vectorizer. Building them costs ~9 ms per call on the shipped model.
# Keyed weakly by the vectorizer and checked against its vocabulary object, so a refit never
# reuses stale names.
_NAMES: "weakref.WeakKeyDictionary[TfidfVectorizer, tuple[dict, object]]" = weakref.WeakKeyDictionary()


def _feature_names(vectorizer: TfidfVectorizer):
    cached = _NAMES.get(vectorizer)
    if cached is not None and cached[0] is vectorizer.vocabulary_:
        return cached[1]
    names = vectorizer.get_feature_names_out()
    _NAMES[vectorizer] = (vectorizer.vocabulary_, names)
    return names


def top_evidence(pipeline: Pipeline, text: str, label: str, k: int = 3) -> list[str]:
    """Return up to three input features that most support the given class.

    Rank strictly positive TF-IDF × class-coefficient contributions by
    descending value, breaking exact ties by feature name. k must be an
    integer from 0 to 3; zero skips evidence and invalid limits raise ValueError.
    """
    if isinstance(k, bool) or not isinstance(k, int) or not 0 <= k <= 3:
        raise ValueError("Evidence limit k must be an integer from 0 to 3.")
    if k == 0:
        return []

    vectorizer = pipeline.named_steps.get("tfidf")
    classifier = pipeline.named_steps.get("lr")
    if (
        len(pipeline.steps) != 2
        or not isinstance(vectorizer, TfidfVectorizer)
        or vectorizer.analyzer != "word"
        or not isinstance(classifier, LogisticRegression)
    ):
        raise ValueError("Expected the word TF-IDF and logistic-regression pipeline.")

    classes = classifier.classes_.tolist()
    try:
        class_index = classes.index(label)
    except ValueError:
        raise ValueError("Evidence requested for an unknown class.") from None

    row = vectorizer.transform([text]).tocsr()
    if classifier.coef_.shape != (len(classes), row.shape[1]):
        raise ValueError("Evidence coefficient matrix does not match classes and features.")
    weights = row.data * classifier.coef_[class_index, row.indices]
    if not (weights > 0).any():
        return []

    names = _feature_names(vectorizer)
    ranked = sorted(
        (-weight, str(names[index]))
        for index, weight in zip(row.indices, weights, strict=True)
        if weight > 0
    )
    return [name for _, name in ranked[:k]]
