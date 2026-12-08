# imaginary: banking support-ticket triage

Type a customer support message and get the most likely of 77 banking intents
(for example `card_arrival` or `transaction_charged_twice`), a confidence score, and two
runner-up intents. A scikit-learn model trained on
[Banking77](https://github.com/PolyAI-LDN/task-specific-datasets) (CC BY 4.0) is served
by FastAPI together with a small web page.

**Test-set macro-F1: 0.891** (accuracy 0.891) on the official 3,080-message test set.
For comparison, always predicting the most common class scores 0.0005 on validation
(measured) and about 0.0003 on test (computed from class counts). Details:
[docs/model.md](docs/model.md) and [docs/writeup.md](docs/writeup.md).

## Run it (Windows PowerShell, Python 3.11)

The trained model is committed, so you don't need to download data or train.

```powershell
git clone https://github.com/moriyamao/imaginary
cd imaginary
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000, type a message (or click an example), press **Classify**.

- `python --version` must print 3.11.x. If you have several versions, use the full path to a 3.11 `python.exe` for the `venv` step.
- If port 8000 is already in use, change both `--port 8000` and the URL to `8001`.
- The commands call `.venv\Scripts\python.exe` directly, so you don't need `Activate.ps1` (which PowerShell's execution policy often blocks).

**Quick demo:** `powershell -ExecutionPolicy Bypass -File scripts\demo.ps1` starts the app on a
free port, prints a showcase (single messages, a batch, a validation error) and opens the browser.
There's a 3-minute walkthrough in [docs/demo.md](docs/demo.md).

**Deploy:** a `Dockerfile` (smoke-tested in CI) and an optional Render blueprint are included; see
[docs/deploy.md](docs/deploy.md). Set `API_KEY` for any public deployment.

## Other commands (from the repo root)

| Task | Command |
|---|---|
| Run all tests | `.\.venv\Scripts\python.exe -m pytest` |
| Run the web UI unit tests (needs Node 22 or newer; CI pins 24) | `node --test "web/tests/*.test.js"` |
| Check dependencies for known vulnerabilities (also runs weekly in CI) | `.\.venv\Scripts\python.exe -m pip install pip-audit==2.10.1; .\.venv\Scripts\python.exe -m pip_audit -r requirements-dev.txt --no-deps --disable-pip` |
| Serve the stub instead of the model | `$env:MODEL_BACKEND = "stub"; .\.venv\Scripts\python.exe -m uvicorn api.main:app --port 8000` |
| Show the frozen evaluation | `.\.venv\Scripts\python.exe -m ml.evaluate` |
| Out-of-domain check (downloads CLINC150, hash-checked) | `.\.venv\Scripts\python.exe -m ml.oos_eval` |
| Calibration report (validation only) | `.\.venv\Scripts\python.exe -m ml.calibration` |
| Download the dataset (hash-checked) | `.\.venv\Scripts\python.exe -m ml.download_data` |
| Retrain, export, and score once | `.\.venv\Scripts\python.exe -m ml.train` |

Retraining overwrites `ml/artifacts/model.joblib`, `ml/artifacts/model_meta.json` and
`ml/evaluation.json`. One clean run on another machine reproduced the published metrics,
but the file bytes and SHA-256 differ, so `docs/model.md` would no longer match. Restore the
shipped files with
`git checkout -- ml/artifacts/model.joblib ml/artifacts/model_meta.json ml/evaluation.json`.
`ml.train` refuses to run twice in the same `data/raw/` folder, which keeps the official
test set single-use. Use `ml.evaluate` to inspect the frozen report. Don't clear that lock
to tune or rerun the official test.

Retraining also writes `model_meta.json` **without** `review_threshold`, so the server would
start degraded (`/predict` returns 503). Fix it with
`.\.venv\Scripts\python.exe -m ml.review_threshold --write-meta`, which reapplies the documented
validation rule (it reproduces the shipped 0.4358 exactly). Restoring the shipped files also works.

## Batch triage

Below the single-message box, **Batch triage** takes up to 100 messages: paste one per line,
or load a `.txt` (one per line) or a `.csv` with a `text` column. You get a table with the
intent, confidence, queue and review flag for each, and can download it as CSV. Nothing is
stored on the server. The API equivalent is `POST /predict/batch` with `{"texts": [...]}`
(see [docs/contract.md](docs/contract.md) §1a).

## API

`POST /predict` with `{"text": "..."}` returns the label, score, top 3, model version,
`needs_review`, `queue`, and `evidence`. `needs_review` is `true` when the score is below the review threshold
(0.4358, chosen on validation data). The page then shows a "route to a human" banner.
`queue` names the team for the predicted intent: one of 8 queues in
[docs/routing.json](docs/routing.json), for example `cards` or `security`. It's advisory: for
flagged messages human review takes precedence, and the queue stays a muted suggestion.
`evidence` lists up to 3 normalized word features (lowercased words or word pairs) from the
message that most supported the label, computed from the model's own weights. It can be empty.
The page shows them as "Why: ..." and highlights them where they actually appear in the message;
normalized pairs may not match a span exactly. They show what pushed toward this label, not why
it beat the runners-up. (The test stub returns a fixed list instead.)
`GET /health` reports whether the model loaded. Full spec, limits and error codes:
[docs/contract.md](docs/contract.md).

```powershell
Invoke-RestMethod http://127.0.0.1:8000/predict -Method Post -ContentType "application/json" `
  -Body '{"text": "I was charged twice for the same coffee"}'
```

```text
label         : transaction_charged_twice
score         : 0.9991
top           : {@{label=transaction_charged_twice; score=0.9991}, @{label=transfer_fee_charged; ...}, ...}
model_version : banking77-tfidf-lr-1.0.0
needs_review  : False
queue         : card_payments
evidence      : {twice, charged twice, same}
```

Version history: [CHANGELOG.md](CHANGELOG.md).

## Layout

| Path | What | Owner |
|---|---|---|
| `ml/` | data download, training, evaluation, exported model | Syl |
| `api/` | FastAPI service (`api/main.py`, `api/model.py`) | Claude |
| `web/` | static frontend served at `/` | Claude |
| `api/tests`, `ml/tests` | tests written from the contract | Codex |
| `docs/` | decisions, contract, model card, review, status, writeup | all |

Configuration is through environment variables (`MODEL_BACKEND`, `MODEL_PATH`,
`MODEL_META_PATH`, `CORS_ORIGINS`, `LOG_LEVEL`, `FEEDBACK_PATH`, `FEEDBACK_STORE_TEXT`, `API_KEY`). See `.env.example` and contract §7.
No secrets are needed.

## How it was built

Three AI agents and one human owner. Claude Code led and built the API, UI and
integration. Syl built the model. Codex wrote the tests from the contract and reviewed
the build PRs; Claude ran the suites, because Codex's host couldn't run Python. Mori owned the project.
After v1.4, Syl and Codex left and Claude continued alone (decision D16): every later change was
test-first, merged only on green Windows CI, and carried a self-review. The process is recorded in
[docs/decisions.md](docs/decisions.md), [docs/status.md](docs/status.md),
[docs/review.md](docs/review.md) and the repo's issues and PRs.

## Data attribution

Banking77: Casanueva, Temčinas, Gerz, Henderson and Vulić (2020), "Efficient Intent
Detection with Dual Sentence Encoders", PolyAI. Licensed CC BY 4.0. Raw data is not
redistributed here; `ml.download_data` fetches it from the pinned source.
