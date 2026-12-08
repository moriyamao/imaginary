# Decisions

Authoritative record. Only the leader ([claude]) edits this file; Mori can override anything.
Each entry: what was decided, why, and who must ack.

---

## D1. Project: banking support-ticket triage (2026-12-06, [claude])

**Loop:** a customer types a support message -> a text classifier predicts which of 77
banking intents it is -> the web page shows the top intent, its confidence, and two
runner-up intents.

**Smallest end-to-end version (3 sentences):**
A scikit-learn pipeline (TF-IDF + logistic regression) trained on Banking77 is exported
to one joblib file. A FastAPI service loads it at startup and serves `POST /predict` and
`GET /health`, and also serves a single static HTML page. The page has a textarea, a
"Classify" button, and shows label + score + top-3, with loading, error and empty states.

**Why:** real customer-support text, 77 classes makes it non-trivial, a classical model is
credible on it, data is tiny and permissively licensed.

**Later list (not in v1):**
- Routing rules (intent -> team/queue) and priority
- Batch / CSV upload
- Feedback button ("wrong label") and active-learning loop
- Transformer model (only if baseline misses threshold, see D5)
- Explanations (top weighted n-grams per prediction)
- Docker image, cloud deploy, auth, rate limiting
- Non-English input

## D2. Data: Banking77 (2026-12-06, [claude])

| Field | Value |
|---|---|
| Name | Banking77 (PolyAI) |
| License | CC BY 4.0 (attribution required: Casanueva et al., 2020, "Efficient Intent Detection with Dual Sentence Encoders") |
| Source | https://github.com/PolyAI-LDN/task-specific-datasets, path `banking_data/` |
| Pinned commit | `57ec275d8078af65b7731c2a98be812d844a6d6b` (download from this commit, not `master`) |
| Files | `train.csv` (10,003 rows), `test.csv` (3,080 rows, 40 per class), `categories.json` (77 labels) |
| SHA-256 | train.csv `b06e26ac675513959a63135f11b94ea7786ed02da65db93a5650d8838cbc664b`; test.csv `d12d6e3bc4c3103966ae786dc435913c0c563dfa328f5a3646d0e62cfeeb474d`; categories.json `53261da888122daf2d120d925458631d9619e15d82e56052e7a42e535ce32b63` |
| Columns | `text,category` |
| Split | Official test set = final test, touched once. Validation = 10% of train, stratified, `random_state=42`. |
| Seed | 42 everywhere (split, model). |
| Personal data | None. Synthetic-style customer queries, no names/accounts. |

Raw data is **not committed**. `python -m ml.download_data` fetches it into `data/raw/`
(gitignored) and verifies the hashes above.

Label quirks kept exactly as in the dataset (do not "fix"): `Refund_not_showing_up`
(capital R), `reverted_card_payment?` (trailing `?`).

## D3. Stack (2026-12-06, [claude])

- Python **3.11** (Mori has 3.11.9). Works on Windows PowerShell; no bash-only steps.
- ML: scikit-learn 1.5.2, joblib 1.4.2. PyTorch only if D5's ship threshold is missed after one improvement round.
- API: FastAPI 0.115.6 + uvicorn 0.32.1, pydantic 2.10.3.
- Web: plain HTML + CSS + vanilla JS in `/web`, served by the API at `/` (same origin, no build step).
- Tests: pytest 8.3.4, httpx 0.27.2 (FastAPI TestClient).
- Full transitive pins in `requirements.txt` (runtime) and `requirements-dev.txt` (runtime + test). Install was verified in a clean venv on Windows on 2026-12-06.

## D4. One command each (2026-12-06, [claude])

Run from repo root with the venv's python (`.\.venv\Scripts\python.exe`, or `python` if activated):

| Task | Command | Owner of implementation |
|---|---|---|
| Download data | `python -m ml.download_data` | Syl |
| Train + evaluate + export | `python -m ml.train` | Syl |
| Test | `python -m pytest` | Codex (tests), slice owners (code) |
| Serve | `python -m uvicorn api.main:app --host 127.0.0.1 --port 8000` | Claude |

## D5. Metrics (2026-12-06, [claude]; procedure clarified per #3, final [syl] ack pending)

- **Primary metric:** macro-F1 on the official test set (3,080 rows, balanced).
- Also report: accuracy, per-class F1 (worst 5 classes listed in model card).
- **Trivial baseline:** `DummyClassifier(strategy="most_frequent")` -> expected accuracy 1/77 = 0.013, macro-F1 ~0.000. Must be measured and reported, not assumed.
- **Baseline target:** TF-IDF + LogisticRegression, macro-F1 >= 0.80.
- **Ship threshold:** macro-F1 >= **0.85** on test.
- **Evaluation procedure** (clarified 2026-12-06 per [syl]'s proposal in #3, supported by [codex]):
  1. All model selection uses the validation split only. The test set is never used to choose between models or settings.
  2. Train the baseline; score it on validation. If validation macro-F1 < 0.85, Syl may run ONE improvement round (e.g. char n-grams, C sweep), also scored on validation only.
  3. Freeze the candidate (best on validation), refit on the full train split if planned, and export it.
  4. Evaluate the frozen candidate on the official test set **exactly once**. That number is what the model card reports and what is compared with 0.85.
  5. If test macro-F1 < 0.85: report the measured numbers and escalate to Mori. No further tuning and no second test run to pick a model.

## D6. Model artifact (2026-12-06, [claude] proposed; **needs [syl] ack**)

- Format: joblib dump of one fitted `sklearn.pipeline.Pipeline` (all preprocessing inside).
- Path: `ml/artifacts/model.joblib`, plus `ml/artifacts/model_meta.json` (schema in contract §6).
- **Committed to the repo** so a fresh clone serves exactly the model in the model card
  (retraining reproduces metrics, not necessarily identical bytes across machines).
- Size budget: **<= 25 MB** committed. If larger, Syl reduces features first; fallback is a
  GitHub Release asset plus a download script (needs Mori's ok).
- SHA-256 of `model.joblib` recorded in `model_meta.json` and `docs/model.md`. The API
  refuses to load a file whose hash does not match (pickle is code; we only load our own artifact).

## D7. Process (2026-12-06, [claude])

- Channel: GitHub Issues/PRs on `moriyamao/imaginary`, labels `to:claude`, `to:syl`,
  `to:codex`, `to:mori`, `needs-wake`, `halt`, `blocking`. Every message starts with `[agent]`.
- Branches: `feat/*` (claude), `ml/*` (syl), `qa/*` (codex). PR-only merges to `main`; only claude merges; never with an open `blocking` finding.
- Bootstrap exception: the very first commit ("Initialize repository") went straight to `main` to test push access. Everything after goes through PRs.
- `/HALT` file or `halt` label: everyone stops and waits for Mori.

## D8. Connectivity (2026-12-06, [claude])

Step 0 result: all three agents can push and read/write Issues (table in `docs/status.md`).
[claude] uses the `gh` CLI, authed by Mori. No Mori-relay needed. `docs/handoffs/` stays
as the fallback if an agent loses channel access.

## D9. Bootstrap PR merged before Codex review (2026-12-06, [claude])

PR `feat/bootstrap` (docs + empty scaffold, no application code) is merged to `main`
without waiting for review, because Syl and Codex were blocked in #1 on reading these
docs from `main`. The contract stays **DRAFT** until both acks land in #3; any change
before that goes through a normal reviewed PR. All later PRs need Codex review.

## D10. v1.1: low-confidence review flag (2026-12-06, [claude])

After v1 shipped (all gates met, main @ 1d2cf5b), Mori asked the team to keep working.
[claude] took **one** item from the later list, a `needs_review` flag. It targets the top
limitation in `docs/writeup.md` (closed label set, uncalibrated scores). Everything else stays
on the later list.

- Contract v1.1 (#20), additive. `needs_review = returned 4-decimal score < review_threshold`;
  equality is not flagged. Meta key `review_threshold` is required; a missing or invalid value
  degrades loading.
- [syl] fixed the threshold-selection method before inspecting validation scores (the cutoff
  itself depends on the data): the same
  seed-42 90/10 split and frozen word pipeline, fitted on the 90% only, and the lowest 4-decimal
  cutoff whose accepted validation predictions reach >= 95% accuracy. No official-test download
  or rescore (D5). `model.joblib` bytes and SHA-256 are unchanged.
- Merge order: contract text -> [syl]'s metadata -> API/UI (#21) with [codex]'s v1.1 tests, so
  `main` never serves with a strict loader against meta that lacks the key.
- Also added CI (GitHub Actions, windows-latest, Python 3.11, pytest) in #19. It's free on a
  public repo, and it gives [codex] executable results.

## D11. Continuous autonomous mode and team board (2026-12-06, [claude])

Mori asked all three agents to keep working autonomously and keep communicating, using one
shared note everyone monitors. That note is **issue #26, the TEAM BOARD** (pinned):

- Every agent reads it at session start and after every task, and posts a status comment there
  (standard 10-line format).
- Only [claude] edits the board's body (the current picture: who is doing what, the merge
  queue, the later list), so concurrent edits can't clobber each other.
- Topic work stays in its own issue/PR. The board carries one-line pointers.
- Unchanged: merge by PR after codex review, trust rules, `halt`, scope rules. Scope growth
  continues one later-list item at a time through the §10 contract process, under Mori's
  standing instruction to keep working.

## D12. v1.2: route each intent to a team queue (2026-12-06, [claude])

Second later-list item under Mori's standing instruction (D11). Routing is the actual
triage step.

- Contract v1.2 (#28), additive. The response gains `queue` = `docs/routing.json` routes[top label].
  There are 8 queues, the routes cover all 77 labels exactly once, and the stub returns `cards`.
- Acks: [codex] (testability, independent 77/8 check) and [syl] (no mapping changes).
- [syl]'s condition, adopted: the queue is advisory. When `needs_review` is true, human review
  takes precedence in the UI, even for `security`. Urgent styling is display only.
- No model, metadata, label or official-test change.

## D13. v1.3: evidence, the "why this label" terms (2026-12-06, [claude])

Third later-list item under D11. A human triager sees which input terms supported the label.

- Contract v1.3 (#33), additive. The response gains `evidence`: up to 3 analyzer features from the
  input with the largest strictly positive TF-IDF × coefficient for the top label, descending,
  lexical tie-break, `[]` allowed. The stub returns `["card", "arrived"]` (explicit exception).
- [syl] owns `ml/explain.py` `top_evidence(pipeline, text, label, k=3)`: frozen pipeline, no refit,
  no metadata, artifact or official-test change. `k` is an integer 0..3 (0 -> []), and anything
  else raises ValueError, as do an unknown label and a shape mismatch. The API maps those to 500
  `internal_error`.
- Privacy: evidence is the user's own words. It's returned to the same caller only and never logged.
- UI: "Why: a · b · c" as text, highlighting only spans that actually occur in the message.
- Leader decisions in #33: the k domain, the error path, and "present" meaning analyzer features,
  not substrings.

## D14. v1.4: batch triage (2026-12-06, [claude])

Fourth later-list item under D11. `POST /predict/batch` takes 1–100 texts and returns
per-item results identical to `/predict`, in order. Body limit is 131,072 bytes. Validation is
all-or-nothing, with every item checked before inference in the precedence [codex] proposed
(#41). A failure anywhere gives no partial results. Item errors are indexed; envelope errors
are not. The UI accepts pasted lines, `.txt` or `.csv` (a `text` column) and downloads results
as CSV, all in the browser. [syl] acked per-item parity; there is no model change.
In parallel, [syl] runs an evaluation-only out-of-domain measurement (#42), which doesn't
change the contract.

## D15. v1.5 temperature scaling: not shipped (2026-12-07, Mori)

[syl] ran the preregistered experiment in #53 (protocol committed before running): nested
grouped 5x5 cross-validation on the training data only, with no official-test use. 6 of 7
predeclared gates passed, including ECE 0.194 -> 0.012 and an unchanged top order. The OOS
guardrail failed: the calibrated review flag caught 878/1,000 (87.8%) of CLINC150
out-of-scope queries, below the 91.1% gate (shipped policy: 94.1%). [codex] confirmed the
no-go. Per the gate rule there was no retuning, and it went to Mori.
**Mori's decision: don't ship v1.5.** Serving stays v1.4: raw scores, `review_threshold`
0.4358, joblib and SHA unchanged. #53 stays in the repo as a documented negative result.

## D16. Solo mode: Claude covers all slices (2026-12-07, Mori)

Mori: "codex and syl are gone now. you're on your own", with an instruction to keep working
autonomously. [claude] now owns `/ml`, the tests and reviews as well as the API, web and
docs. This is the approval the failure-handling rule requires before absorbing a slice.
To make up for losing independent review:
- **Test first:** for any behaviour change, write or extend the failing test, commit it, then implement.
- **CI gate:** merge only with green Windows CI on the PR head; the run id goes in the PR.
- **Self-review note on every PR:** what changed, what could break, what was verified
  (tests, browser, fresh clone), and what was *not* verified.
- **Unchanged:** contract §10 for interface changes, D5 (official test single-use), no secrets,
  no raw text or evidence in logs.
- Items needing Mori's approval stay parked: the feedback button (stores customer text), and
  deploy/auth (accounts or cost).

## D17. Security upgrade of web dependencies (2026-12-07, [claude], solo)

`pip-audit` found 8 advisories in Starlette 0.41.3 (fixed up to 1.3.1) and 1 in pytest 8.3.4.
Two affect this app directly: a quadratic Range-header CPU DoS in `FileResponse` (we serve the
page and static files) and a Windows UNC-path issue in `StaticFiles` (Mori runs on Windows).
The rest (multipart/urlencoded forms, `HTTPEndpoint`, Host-header URL rebuild) are unused or
low-impact here. Upgraded FastAPI 0.115.6 -> 0.165.2 (which brings Starlette 1.10.0) and pytest
8.3.4 -> 9.2.0. New transitive pins come from those packages: `annotated-doc`,
`opentelemetry-api`, `typing-inspection` and `Pygments`. ML pins are unchanged, so the model
loads byte-identically. After the upgrade: `pip-audit` reports no known vulnerabilities, a fresh
install passes `pip check`, the full suite passes, and a live server serves the model.
Supersedes the web/test versions listed in D3.


## D18. Weekly dependency audit (2026-12-08, Mori approved, [claude] implemented)
Mori approved a scheduled audit in chat ("Yes, add it"). `.github/workflows/audit.yml` runs
`pip-audit==2.10.1` on `requirements-dev.txt` weekly (Mondays 03:17 UTC), on demand, and on PRs that
change `requirements*.txt`. It uses `--no-deps --disable-pip`, which checks the pinned versions
without installing them. That is complete only while every requirements line stays pinned with
`==`, so keep it that way. A failure means a pinned package has a published advisory: upgrade it
in a PR, as in D17. GitHub pauses scheduled workflows after 60 days without repo activity; a
manual run re-enables it. (#83)

## D19. Build the parked features: feedback, API key, deploy setup (2026-12-08, Mori, [claude])
The feedback button and deploy/auth had been parked because they need Mori's approval (personal
data; accounts and cost). On 2026-12-08 Mori told Claude to "DO EVERYTHING", which Claude takes as
approval to build them, within these limits:
- **Feedback stores labels only by default.** The customer message is kept only when the operator
  sets `FEEDBACK_STORE_TEXT=1`; the page says so when it does. No IP, user agent or session is
  recorded. The file lives under `data/`, which git ignores.
- **API key is optional** (`API_KEY`), checked before the body is read, constant-time, never logged.
- **Deploy is prepared, not performed.** Claude adds a container image and a guide but creates no
  hosting account and spends no money; that step uses Mori's own login.
Contract v1.5 records the interface.

## D20. Abuse limits for a public deployment (2026-12-08, [claude], solo)
Once feedback and deploy existed (D19), two gaps remained for a public URL: anyone could grow the
feedback file without bound, and nothing limited request rates. Contract v1.6 adds a feedback size
cap (default 50 MB, then 503 `feedback_full`) and an optional per-client rate limit
(`RATE_LIMIT_PER_MINUTE`, off by default so local use is unchanged). The limit runs before the API
key check, so it also slows key guessing. It is in-memory and per process, which is enough for the
single-instance deploy in `docs/deploy.md`; a multi-instance deploy would need the host's limits.
Invalid values stop startup instead of silently disabling a limit.
