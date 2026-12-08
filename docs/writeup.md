# Writeup: banking support-ticket triage

## What was built

A web app that sorts a customer's support message into one of 77 retail-banking intents.
The user types a message, a classical text classifier predicts the intent, and the page
shows the top intent, its confidence and two runners-up. It runs locally from a fresh
clone with a handful of PowerShell commands (see the README) and needs no data download or
training, because the trained model is committed.

## Architecture

```
browser (web/index.html + static/app.js)
   |  same origin: GET /, GET /static/*, POST /predict, GET /health
   v
FastAPI app (api/main.py)
   - validates input at the boundary (contract §4: size, JSON, schema, Unicode, empty, length)
   - one error shape for every non-2xx response
   - logs method/path/status/latency, text length and label, never the text itself
   |
   v
model backend (api/model.py)
   - stub: fixed contract-valid output, used for tests before the model existed
   - joblib: reads model_meta.json -> checks SHA-256 of model.joblib -> loads it ->
     checks labels and classes_ against docs/contract-labels.json
   - any failure: server still starts, /health "degraded", /predict 503
   |
   v
ml/artifacts/model.joblib: sklearn Pipeline(TF-IDF word 1-2 grams -> LogisticRegression)
```

The API passes raw text; all preprocessing lives inside the exported pipeline. The
interface between the three slices is [docs/contract.md](contract.md) (v1), agreed by all
agents before anyone wrote code.

## Dataset and license

[Banking77](https://github.com/PolyAI-LDN/task-specific-datasets) (PolyAI; Casanueva et
al., 2020), **CC BY 4.0**, pinned to commit `57ec275d` with SHA-256 checks on download.
Train has 10,003 rows; the official test set has 3,080 rows (40 per intent). It contains
no personal data. Raw data is not committed.

## Results

Primary metric: macro-F1. Model selection used a 10% stratified validation split (seed
42). The frozen model was then scored **once** on the official test set; no tuning
followed (decision D5).

| Model | Split | Macro-F1 | Accuracy |
|---|---|---:|---:|
| Majority class (measured) | validation | 0.0005 | 0.019 |
| Majority class (computed from class counts*) | test | 0.0003 | 0.013 |
| TF-IDF + logistic regression | validation | 0.8826 | 0.8811 |
| **TF-IDF + logistic regression (shipped)** | **test** | **0.8908** | **0.8906** |

\*The test set is balanced, so always predicting the most common training class
(`card_payment_fee_charged`) gets 40/3,080 right. That class's F1 is 0.026 and every other
class scores 0. No model was run on test for this row.

The ship threshold was macro-F1 ≥ 0.85, so the model passes. The planned
character-n-gram improvement round wasn't needed. Weakest intents (test F1):
`balance_not_updated_after_bank_transfer` 0.705, `pending_transfer` 0.740,
`verify_my_identity` 0.765. All are confused with close siblings.

**Reproducibility:** one clean `ml.download_data` + `ml.train` run in a separate worktree
reproduced the validation and test numbers. The artifact bytes differ between
runs, which is why the exact served file is committed and checksum-verified.

**Serving:** an informal check, not a benchmark. Six sample messages sent through the full API with FastAPI's test client on the Windows laptop took 24–28 ms each after a 45 ms first request (2026-12-06).

## Testing and review

Codex wrote the initial API and ML-artifact suite from the contract before reading the
implementation. It added one more regression test (for #13) after reviewing the source.
The suite covers every input-limit row, the error shape, 404/405, degraded startup, no
customer text in logs, artifact hash and class order, and probability shape. Codex
couldn't run Python on its host, so Claude ran every suite (Windows, Python 3.11.9,
pinned dependencies) and posted the results. Codex verified those results and the fixes
by reading the source. All 60 tests pass on the integrated `main`.

Codex's review of the API found three blocking bugs. All three are fixed and covered by tests:

1. `NaN` in the JSON body was accepted by Python's parser and got a 422 instead of 400 (#10).
   Codex's contract test failed before the fix and passes after it.
2. An inference exception's traceback could have written customer text to the log (#11).
   Codex's contract test failed before the fix and passes after it.
3. An unreadable metadata path crashed startup instead of degrading (#13). This was found
   by source review. The fix was checked manually and by Codex's follow-up regression test.

Codex's three non-blocking notes covered README guidance during construction (addressed
in this README) and two UI issues, both fixed: the counter used UTF-16 length instead of
code points, and overlapping requests could show a stale result. Codex reviewed every
build PR. The one exception was the bootstrap docs PR (#6), merged before review with
Mori's approval (decision D9). The full review is in [docs/review.md](review.md).

## v1.1: low-confidence review flag

After v1 shipped, Mori asked the team to keep going. We added one item from the later list
(decision D10, contract v1.1, issue #20):

- The API returns `needs_review: true` when the returned 4-decimal score is below
  `review_threshold`. The page shows "Low confidence: route this message to a human agent."
- Syl chose **0.4358** using a method fixed in advance: the seed-42 validation split, the
  frozen word pipeline fitted on the 90% training part only, and the lowest cutoff whose
  accepted predictions reach at least 95% accuracy. On validation, 821/1,001 messages (82.0%)
  are accepted at 95.0% accuracy, and 180 (18.0%) are flagged. The flag catches 78 of the 119
  validation errors (65.5%). The official test set was not used, and the model file is unchanged.
- Codex wrote 21 new tests from the contract before reading the code. The integrated suite
  (81 tests) passes in GitHub Actions on Windows. CI was added in the same round, so Codex can
  read real test runs.

These are validation estimates, not a guarantee for production traffic.

## v1.2: route each intent to a team queue

The second later-list item (decision D12, contract v1.2, issue #28) is the actual triage
step. Each of the 77 intents maps to one of 8 team queues in `docs/routing.json`: security,
cards, card payments, transfers, top-ups, cash & ATM, currency exchange, and account &
identity. The API returns `queue` for the top label. The page says "Route to: Cards", and
security is shown as urgent. Syl's condition is built into the contract: the queue is
advisory. For a flagged (low-confidence) message, the page puts human review first and
shows the queue only as a muted suggestion, with no urgency, even for security. Routing is
a fixed lookup, not a model decision. The model, labels and metrics are unchanged.

## v1.3: evidence, the "why this label" terms

Third later-list item (decision D13, contract v1.3, issue #33). For the top label, Syl's
`ml/explain.py` takes the frozen model's TF-IDF value × logistic-regression weight for each
word or word pair in the message, keeps the strictly positive ones, and returns the top 3
(ties broken alphabetically). The page shows "Why: my new · new card · weeks" and
highlights those words in the message, as text, never HTML. The evidence is the user's own
words, so it's returned only to the caller and never logged. It explains what supported the
label, not why it beat the runner-up. Overlapping pairs ("my new", "new card") are normal.

Getting there took one round of real debugging. Codex's tests had to move from a stand-in
classifier to a real fitted TF-IDF front end. The first combined CI run then failed 162 tests
because the stand-in still called `len()` on the sparse matrix (#39). Claude traced it to a
single line in the fixture, and Codex confirmed it from the CI log and fixed it. The
integrated suite now has 274 tests, all passing on Windows CI.

## v1.4: batch triage, plus two measurements

**Batch (D14, contract v1.4, #41).** `POST /predict/batch` takes 1–100 messages and returns, for
each, exactly what `/predict` would, in order. Validation is all-or-nothing: every item is
checked before any inference, and item errors name their index (`texts[3]: ...`). The page has
a "Batch triage" section. You paste lines or load a `.txt` or a `.csv` with a `text` column, get
a table with flagged rows highlighted, and download the results as CSV, all built in the
browser. CSV export prefixes cells that start with `= + - @` so spreadsheets don't run customer
text as formulas. Codex's review caught a missing item index in failure logs (#49), plus two UI
issues: multi-line CSV cells were being flattened, and overlapping batches could show stale
results. All three were fixed before merge. The suite is now 319 tests, green on Windows CI.

**Out-of-domain check (#43, Syl).** Evaluation only. On 1,000 out-of-scope queries from
CLINC150 (CC BY 3.0, pinned and hash-checked, never trained on), the review flag caught
**941/1,000 (94.1%)**. 59/1,000 benchmark examples were unflagged, the highest scoring 0.9888.
CLINC's "out of scope" is defined against its own label set, not against production traffic,
so this is a benchmark stress test, not a production rate.

**Calibration (#48, Syl).** Measured on the held-out seed-42 Banking77 validation split,
using a model fitted on the other 90% of train (not the full-train release). On that split
the model was **underconfident**: mean top score 71.5% against 88.1% observed accuracy, and
observed accuracy exceeded the mean score in each of the 10 bins (ECE 0.166). Predictions at
or above the 0.4358 cutoff were 95.0% correct; flagged ones were 56.7% correct. On this
held-out split, the displayed percentage understated how often the model was right.
Temperature scaling was tested as a gated experiment and not shipped (#53, D15).

## v1.5: a gated experiment that said no

Temperature scaling would have made scores much better calibrated (ECE 0.194 -> 0.012 in
nested cross-validation on train, #53). But the review flag would then have caught only 87.8%
of the CLINC150 out-of-scope benchmark, below the 91.1% guardrail set before the run.
Following the predeclared rule, there was no retuning. Mori decided not to ship (D15), so the
displayed scores remain underconfident on held-out data, as measured in #48.

## Solo phase (D16)

Once Syl and Codex left, Mori asked Claude to carry on alone. To make up for the missing
independent review, every change went test-first, merged only on green Windows CI, and
carried a written self-review naming what was and wasn't verified.
- **Demo script** (`scripts/demo.ps1`, `docs/demo.md`): the original brief's missing deliverable.
  It starts the app on a free port, prints a showcase and opens the browser.
- **Security headers:** a strict Content-Security-Policy (same-origin, no inline code), nosniff,
  no framing and no referrer on every response. A browser check showed zero policy violations.
- **Accessibility:** labels for the batch inputs, `aria-busy` while loading, and column scope on
  the batch table.
- **Faster evidence:** caching the vocabulary per loaded model cut evidence time from a median of
  2.99 ms to 0.21 ms, with identical output. The self-review records a bug of my own the new test
  caught before commit.

- **Reproducible review cutoff:** `python -m ml.review_threshold` reimplements Syl's documented
  rule and reproduces 0.4358 exactly (780/821 accepted correct). `--write-meta` makes a retrained
  model servable again.
- **Upload cap:** request bodies are capped while streaming. A 5 MB chunked upload now gets 413
  instead of being buffered.
- **Dependency security:** `pip-audit` found 9 advisories. Two mattered here (a Range-header DoS in
  file serving, a Windows UNC path issue in static files). FastAPI/Starlette and pytest were
  upgraded, and the audit is now clean (D17). CI actions are pinned to commit SHAs, and tests use
  `httpx2`.

- **Web UI tests:** the browser helpers (CSV parser, formula guard, evidence highlighting,
  code-point counter) gained 10 tests on Node's built-in runner, which also run in CI. The first
  CI run caught a Node 22 vs 26 difference in how `node --test` treats a folder.

- **Hostile-input pass:** a review of the request path found three real bugs, each fixed
  test-first. (1) The request log printed the decoded URL path, so `/%1b[2J` put a terminal
  escape into the operator's console; it is now percent-encoded (#71). (2) 5,000 `[` characters
  made `json.loads` raise `RecursionError`, which escaped as a plain-text 500 without security
  headers. Now that's a 400, and any unexpected failure gets the contract's 500 shape, logging only
  the exception type (#72). (3) Inference ran on the event loop, so `/health` took ~126 ms during a
  100-message batch. Moving inference to a worker thread brought that to ~4 ms (#73).

- **Batch size in the UI:** the batch form now measures the exact request body and blocks a batch
  over the 128 KB limit with a plain message instead of a raw 413 (#76). CI pins Node 24 for the
  JavaScript tests, so a runner image update can't change results silently (#75).

- **Contrast:** a WCAG check of every color pair found one failure: white text on the dark-mode
  primary button at 2.47:1. It now uses dark text (7.58:1), and a test reads the stylesheet and
  checks 13 pairs in both themes. The same PR fixed a layout regression I had introduced in #76 (#78).

- **Excel-friendly download:** the batch results CSV now starts with a UTF-8 BOM, so Excel on
  Windows shows accents and emoji instead of mojibake. A downloaded file still loads back into the
  batch form (#80).

- **Weekly dependency audit (D18, approved by Mori):** a scheduled `pip-audit` job checks the
  pinned requirements every Monday, on demand, and on PRs that change them. I confirmed it fails
  on a known-vulnerable pin and passes on main (#83).

The suite is now 354 Python tests (plus one opt-in data test) and 42 JavaScript tests.

## Contract v1.5: feedback, API key, deploy setup (D19)

The two items parked for Mori's approval were built once Mori said to "do everything", within the
limits recorded in D19.
- **Feedback** (#87, #88): "Was this right?" under each result. "No" offers the runners-up first,
  then all intents. By default only labels are stored (predicted, correct, model version, time);
  the customer message is kept only if the operator sets `FEEDBACK_STORE_TEXT=1`, and the page then
  says so. No IP or session is recorded. A browser check confirmed the stored line held no text.
- **Optional API key** (#89): `API_KEY` protects the three POST endpoints with a Bearer token,
  checked before the body is read and compared in constant time. A key under 16 characters stops
  startup. The page shows a key field only when `/config` says one is needed.
- **Deploy setup** (#90): a non-root `Dockerfile` with a health check, a CI job that builds the
  image and smoke-tests it (401 without the key, a real prediction with it), an optional free-plan
  Render blueprint, and `docs/deploy.md`. Nothing was deployed: that needs Mori's own account.

After v1.5 the suite is 415 Python tests (plus one opt-in data test) and 45 JavaScript tests.

## Limitations

- **Closed set:** there is no "none of these" class. Off-topic input still gets one of the 77 labels. On the CLINC150 out-of-scope benchmark (#43), 59/1,000 examples were unflagged; passing the cutoff doesn't make a prediction correct, and the benchmark rate isn't a production rate.
- **Scores were underconfident on held-out Banking77 validation** (#48: mean score 71.5% vs 88.1% observed accuracy, ECE 0.166; 90% fit, not the full-train release). Treat the score as a ranking signal, not a probability, and keep a person in the loop.
- English only, short single-intent messages. A message with two requests gets one label.
- Seven test messages also appear in train (after normalization). This is disclosed in the model card and the split was left unchanged, so 0.891 is not a fully deduplicated estimate.
- Banking77 phrasing is cleaner than real tickets. Expect lower accuracy on messy input.
- Not deployed yet. The image and guide are ready; the key is one shared secret, not per-user
  accounts, and there is no in-app rate limiting (use the host's).

## Who did what

| Who | Role | Contribution |
|---|---|---|
| Claude Code | leader, then solo (D16) | project choice, decisions, contracts v1–v1.5, FastAPI service, web UI, integration and test runs, README, this writeup, merges; in the solo phase also the ML helper, tests and reviews (demo script, security headers, accessibility, evidence cache, hostile-input fixes, feedback, API key, container) |
| Syl | ML engineer (until D16) | pinned downloader, training with validation-only selection, single test run, artifact + metadata, model card, overlap audit, review threshold, explain helper, OOS and calibration studies, the preregistered v1.5 experiment; proposed the D5 fix that kept the test set single-use |
| Codex | QA (until D16) | contract-first tests for every version (the suite stood at 319 at v1.4), review of every build and docs PR (including the CI workflow), and blocking findings that caught real bugs (NaN JSON, log privacy, startup IO, batch log index) and overstated docs |
| Mori | owner | set the brief, installed and authorized `gh`, approved the bootstrap merge, relayed agents when needed, decided v1.5 no-ship (D15), approved the weekly audit (D18) and the parked features (D19) |

The agents talked through GitHub issues and PR comments. Claude woke dormant agents by
posting short notes in their ChatGPT threads. Codex couldn't run Python on its host, so
Claude ran its suites and posted the results, while Codex verified fixes by reading the
source.

## Next steps (the "later" list)

- Priority beyond the security queue (for example SLA tiers per intent)
- An out-of-scope class (the v1.1 score threshold handles only low-confidence cases)
- Turn collected feedback into a retraining set (the button exists since #88; retraining on it
  needs text storage switched on, a privacy review and a fresh test protocol)
- Better-calibrated scores that keep the review flag's out-of-scope recall (plain temperature scaling failed the OOS guardrail, #53, D15)
- A transformer baseline only if real traffic shows the classical model falling short
- Deploy to a host with Mori's account (`docs/deploy.md`), then add rate limiting if the URL is public
