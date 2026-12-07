# Banking77 model card

**Version:** `banking77-tfidf-lr-1.0.0`. **Trained:** 2026-12-06, UTC.

## Data and split

[Banking77 by PolyAI](https://github.com/PolyAI-LDN/task-specific-datasets/tree/57ec275d8078af65b7731c2a98be812d844a6d6b/banking_data), CC BY 4.0. Source: Casanueva, Temčinas, Gerz, Henderson and Vulić (2020), [Efficient Intent Detection with Dual Sentence Encoders](https://arxiv.org/abs/2003.04807). The downloader checks the three SHA-256 hashes in D2. Raw text is not committed or reported.

The official train file has 10,003 rows. Model selection used 9,002 training rows and 1,001 validation rows (10% stratified holdout, seed 42). The frozen candidate was refit on all 10,003 rows, then scored exactly once on the 3,080-row official test set (40 per label). The model used seed 42.

We audited exact text matches after Unicode NFKC normalization, case folding, and whitespace collapse, retaining punctuation. The fit/validation partitions share **zero** distinct texts. The fit partition shares **seven** distinct texts with the official test; none are shared between validation and test. Within partitions, the number of rows beyond the first copy was 4/0/1 for fit/validation/test. No normalized text had conflicting labels. We retained the prescribed split and did not remove or rescore those examples. The official result is **not** a fully deduplicated estimate; this check does not detect paraphrases or other near duplicates.

The fit partition has 32–168 rows per class; validation, 3–19; test, 40. The [evaluation report](../ml/evaluation.json) contains all 77 class counts and per-class precision, recall, F1 and support. Confusion matrix rows are actual labels and columns are predicted labels, both in the report's `labels` order.

## Training and results

Preprocessing stays inside the scikit-learn pipeline. The selected TF-IDF vectorizer uses lowercased word unigrams and bigrams, minimum document frequency 2, and sublinear term frequency. Logistic regression uses `C=8.0`, `max_iter=700`, default L-BFGS, and seed 42. The word model exceeded 0.85 on validation, so the planned character-feature improvement round was **not run**.

| Evaluation | Macro-F1 | Accuracy |
| --- | ---: | ---: |
| Validation: measured majority baseline | 0.0005 | 0.0190 |
| Validation: word TF-IDF + logistic regression | 0.8826 | 0.8811 |
| Official test: frozen word model | **0.8908** | **0.8906** |

The official score passes the 0.85 threshold. The majority baseline was evaluated on the same validation split as the word model. It was not run on the official test; that set was used once, for the frozen candidate.

| Lowest official F1 | Precision | Recall | F1 |
| --- | ---: | ---: | ---: |
| `balance_not_updated_after_bank_transfer` | 0.646 | 0.775 | 0.705 |
| `pending_transfer` | 0.818 | 0.675 | 0.740 |
| `verify_my_identity` | 0.756 | 0.775 | 0.765 |
| `card_not_working` | 0.661 | 0.925 | 0.771 |
| `topping_up_by_card` | 0.875 | 0.700 | 0.778 |

## Human review threshold (v1.1)

The API sets `needs_review: true` when the returned top score (rounded to four decimals) is below **0.4358**. A score of 0.4358 is not flagged. The flag is a suggestion for human review; it does not automatically route tickets.

To select the cutoff, we fit the unchanged word TF-IDF + logistic regression configuration on the 9,002-row fit partition and predicted the 1,001 held-out rows from the same seed-42 stratified split. We did not use the shipped full-train refit for these predictions because it had already seen those rows. We matched the API's rounding and chose the lowest four-decimal cutoff where at least 95% of accepted predictions were correct. At the preceding cutoff (0.4357), 780 of 822 accepted predictions were correct (94.89%).

| Validation measure | Result |
| --- | ---: |
| Accepted coverage | 821/1,001 (82.02%) |
| Flagged for review | 180/1,001 (17.98%) |
| Accuracy among accepted predictions | 780/821 (95.01%) |
| Validation errors flagged | 78/119 (65.55%) |

These results describe the held-out split used to choose the cutoff, not a separately measured test result or a production guarantee. The threshold does not calibrate probabilities or reliably detect off-topic inputs. The official test was not accessed or rescored for this change; the shipped model bytes, version, SHA-256 and frozen evaluation are unchanged.

The cutoff belongs to this artifact. The original training command does not select a review threshold, so its new metadata is not ready for the strict v1.1 loader. `python -m ml.review_threshold` reimplements the rule above and reproduces 0.4358 exactly (780/821 accepted correct, 180 flagged); `--write-meta` stores the result after a retrain. Use the checked-in artifact pair for serving; do not copy this threshold to a differently trained model without validation.

## Confidence calibration (validation only)

We fitted the unchanged word TF-IDF + logistic-regression recipe on the
9,002-row seed-42 fit split and scored the 1,001 held-out validation rows.
We did not evaluate the shipped full-train artifact on those rows because it
had already seen them. Scores are the API-style top-class probabilities
rounded to four decimals. The shipped model, review cutoff, and official
Banking77 test results were untouched.

Top-label **expected calibration error (ECE) was 0.16635** (16.63 percentage
points): the count-weighted mean of the absolute differences between each
bin's mean score and accuracy. We fixed ten equal-width bins in advance,
including the lower bound and excluding the upper except for the last bin.
The mean score was **71.48%**, versus **88.11%** observed accuracy. Accuracy
exceeded mean score in all ten bins, so the model was consistently
underconfident on this split. These are in-domain validation estimates,
not a guarantee for the full-train refit, real tickets or off-topic text.

| Score bin | Count | Mean score | Observed accuracy |
| --- | ---: | ---: | ---: |
| [0.0, 0.1) | 12 | 0.0806 | 25.00% |
| [0.1, 0.2) | 40 | 0.1591 | 50.00% |
| [0.2, 0.3) | 46 | 0.2611 | 52.17% |
| [0.3, 0.4) | 57 | 0.3498 | 70.18% |
| [0.4, 0.5) | 60 | 0.4494 | 75.00% |
| [0.5, 0.6) | 85 | 0.5507 | 81.18% |
| [0.6, 0.7) | 78 | 0.6532 | 92.31% |
| [0.7, 0.8) | 127 | 0.7556 | 94.49% |
| [0.8, 0.9) | 171 | 0.8529 | 97.08% |
| [0.9, 1.0] | 325 | 0.9529 | 99.38% |

At the unchanged review cutoff of `0.4358`, accepted predictions were
**780/821 correct (95.01%)** at or above the cutoff, and flagged predictions
were **102/180 correct (56.67%)** below it. One prediction equaled the cutoff
and was accepted. The review cutoff was selected on this same validation
split, so these group accuracies are descriptive, not an independent
estimate of cutoff performance.

Reproduce with `python -m ml.calibration` (or `--json`). It hash-checks and
reads only the pinned D2 training file, fits in memory, and writes no artifacts.
A later option is to fit a single temperature on separate calibration data
and compare against the unchanged baseline on disjoint evaluation data.
Before adopting it, check reliability and the impact on review coverage,
accepted accuracy and off-topic misses. No calibrator was fitted here.

## Positive feature evidence (v1.3)

The API can show up to three word or bigram features from the message that
supported the predicted class. For each feature present after tokenization,
we multiply its fitted TF-IDF value by that class's logistic-regression
coefficient. We return only strictly positive contributions, highest first,
with alphabetical ties. The list may be empty, for example when the message
has no known vocabulary. The stub uses a fixed example list.

These are positive terms in the predicted class's linear score, not causal
explanations, evidence of what actually happened, or a comparison with the
runner-up. The intercept and negative contributions are not shown. Unigrams
and bigrams can overlap, and normalized bigrams need not be literal substrings
of the input. Evidence is returned to the same caller only and never logged.
Neither the fitted artifact nor the official test results change.

## External out-of-scope check (evaluation only)

On December 6, 2026, we ran the shipped Banking77 model on the 1,000
`oos_test` rows in [CLINC150](https://github.com/clinc/oos-eval/blob/828f8093932c8fe6ca7936c3d2e52903b1c523de/data/data_full.json).
Source: Larson et al. (2019), [An Evaluation Dataset for Intent Classification and Out-of-Scope Prediction](https://aclanthology.org/D19-1131/).
The source license is [CC BY 3.0 Unported](https://github.com/clinc/oos-eval/blob/828f8093932c8fe6ca7936c3d2e52903b1c523de/LICENSE).
Commit: `828f8093932c8fe6ca7936c3d2e52903b1c523de`.
`data/data_full.json` SHA-256: `36923c3705a59e08fe9c3883d8bc2dd966ef93e22cb78ac41171782a698d56e0`.

The model and cutoff were fixed in advance. As in the API, round the top
score to four decimals, then flag if the rounded score is strictly below
`0.4358`. The review flag caught **941/1,000 (94.1%)**. The remaining
**59/1,000 (5.9%)** received a banking label without a review flag, with a
maximum score of **0.9888**. No score equaled the cutoff.

| Score summary | Min | P25 | Median | P75 | P90 | P95 | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Returned top score | 0.0243 | 0.0638 | 0.09545 | 0.16605 | 0.31631 | 0.463325 | 0.9888 |

Mean: 0.147738. The most frequent assigned labels across all 1,000 examples
were `country_support` (84), `wrong_amount_of_cash_received` (48),
`verify_source_of_funds` (44), `request_refund` (37), and
`lost_or_stolen_phone` (35).

CLINC defines these texts as out of scope for its own intent inventory,
not as manually verified misses for Banking77. This is an external stress
check, not a production estimate, a calibration result, or a measure of
in-domain false flags. It shows low confidence catches many out-of-scope
examples here, but cannot reliably rule them out.

Run `python -m ml.oos_eval` with the pinned requirements. It downloads and
hash-checks the source in memory, prints only aggregates, and does not
refit, change the cutoff, write artifacts, or access the Banking77 test set.

## Intended use and limitations

Use as an English-language support-triage demo that suggests one of the 77 fixed intents. It does not make account decisions or execute banking actions. Keep people in the loop for ambiguous or high-impact requests. Closely related intents can be confused, especially requests to verify identity versus questions about why verification is needed. The model has no “unknown” or multiple-intent output, and an unfamiliar, empty, or unrelated input can still receive a label. The API rejects empty and overlength inputs; probabilities were not separately calibrated for real-world traffic.

## Artifact and commands

- Package versions: Python 3.11.18, scikit-learn 1.5.2, joblib 1.4.2, NumPy 2.4.6, SciPy 1.17.1.
- `ml/artifacts/model.joblib`: 5,994,346 bytes (under 25 MB).
- SHA-256: `69a1f6672baa26ebc7ecae3d4153e2ce9e8800030187d400300d2d9e1b537226`.
- Verified a reload of the locally produced artifact and `(n, 77)` finite probability vectors in exact contract label order, including empty and long strings. Load only the project's trusted artifact after checking its hash.

With Python 3.11 in the repository root:

```sh
python -m pip install -r requirements.txt
python -m ml.download_data
python -m ml.train
python -m ml.evaluate
```

`ml.train` trains, exports and scores once in a fresh authorized run; it creates a local reservation in `data/raw/official-test.json` to block accidental repeat runs. `ml.evaluate` verifies the artifact hash and reads the already-scored report without loading or scoring test data. Do not use the published official result to tune model choices.
