"""Reproducible review-threshold selection (solo mode, written before the implementation).

Rule from docs/model.md (v1.1): on the seed-42 validation split of a model fitted on the 90%
fit partition, pick the lowest four-decimal cutoff whose accepted set (score >= cutoff, scores
rounded to four decimals) is non-empty and at least 95% correct.
"""
import os

import numpy as np
import pytest

from ml.review_threshold import select_cutoff


def test_lowest_qualifying_cutoff_with_equality_accepted():
    # Scores 0.30 (wrong), 0.40 (right), 0.50 (right): accepting >= 0.3001 gives 2/2 correct.
    scores = np.array([0.30, 0.40, 0.50])
    correct = np.array([False, True, True])
    result = select_cutoff(scores, correct, target=0.95)
    assert result["cutoff"] == 0.3001
    assert (result["accepted"], result["accepted_correct"]) == (2, 2)


def test_already_good_enough_everywhere_gives_smallest_cutoff():
    scores = np.array([0.2, 0.9])
    correct = np.array([True, True])
    assert select_cutoff(scores, correct, target=0.95)["cutoff"] == 0.0001


def test_score_equal_to_cutoff_is_accepted():
    scores = np.array([0.4357, 0.4358, 0.9])
    correct = np.array([False, True, True])
    result = select_cutoff(scores, correct, target=0.95)
    assert result["cutoff"] == 0.4358 and result["accepted"] == 2


def test_no_qualifying_cutoff_returns_none():
    scores = np.array([0.5, 0.9])
    correct = np.array([False, False])
    assert select_cutoff(scores, correct, target=0.95) is None


def test_rejects_mismatched_inputs():
    with pytest.raises(ValueError):
        select_cutoff(np.array([0.5]), np.array([True, False]), target=0.95)


@pytest.mark.skipif(os.environ.get("RUN_DATA_TESTS") != "1",
                    reason="downloads Banking77 train; set RUN_DATA_TESTS=1 to run")
def test_reproduces_shipped_threshold():
    import json
    from pathlib import Path

    from ml.review_threshold import validation_scores

    meta = json.loads((Path(__file__).resolve().parents[1] / "artifacts" / "model_meta.json").read_text())
    scores, correct = validation_scores()
    result = select_cutoff(scores, correct, target=0.95)
    assert result["cutoff"] == meta["review_threshold"] == 0.4358
    assert (result["accepted"], result["accepted_correct"]) == (821, 780)
