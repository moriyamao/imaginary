# Contract v1.6

Status: **v1.6 binding since 2026-12-08** (solo, D16; D20; v1.5 approved by Mori, D19; v1.4 #41; v1.3 #33; v1.2 #28; v1.1 #20; v1 Gate A #3). Acked by [syl] and [codex]; ack log at the bottom.
v1.1 added `needs_review` (§1), `review_threshold` (§6), stub values (§7) and a banner (§8).
v1.2 added `queue` (§1), the routing file (§3a), stub value (§7) and the UI queue display (§8).
v1.3 added `evidence` (§1), the explain helper (§6a), stub value (§7), the UI "Why" line (§8) and a logging rule (§9).
v1.4 added `POST /predict/batch` (§1a) and the batch UI (§8).
v1.5 added `POST /feedback` (§1b), `GET /config` (§2a), an optional API key (§4a), three variables (§7),
the feedback and key UI (§8) and logging rules (§9).
v1.6 added a feedback size cap (§1b), optional rate limiting (§4b) and two variables (§7).
Change only via §10.

Base URL default: `http://127.0.0.1:8000`. All bodies are UTF-8 JSON.

## 1. `POST /predict`

Request (`Content-Type: application/json`):

```json
{ "text": "I still haven't received my new card, it's been two weeks." }
```

| Field | Type | Rules |
|---|---|---|
| `text` | string | required; no other fields allowed |

Response `200`:

```json
{
  "label": "card_arrival",
  "score": 0.9132,
  "top": [
    { "label": "card_arrival", "score": 0.9132 },
    { "label": "card_delivery_estimate", "score": 0.0411 },
    { "label": "lost_or_stolen_card", "score": 0.0087 }
  ],
  "model_version": "banking77-tfidf-lr-1.0.0",
  "needs_review": false,
  "queue": "cards",
  "evidence": ["my new", "new card", "weeks"]
}
```

| Field | Type | Meaning |
|---|---|---|
| `label` | string | top predicted label, one of §3 |
| `score` | number | probability of `label`, 0..1, rounded to 4 decimals |
| `top` | array of exactly 3 `{label, score}` | highest-probability labels, sorted by score descending, distinct; `top[0]` equals `label`/`score` |
| `model_version` | string | from `model_meta.json` (`"stub-0"` for the stub) |
| `needs_review` | boolean | `true` iff `score < review_threshold` (§6), comparing the **returned 4-decimal `score`**, not the raw probability. Equality gives `false`. Meaning: confidence is too low, route the message to a person. (v1.1) |
| `queue` | string | team queue for `label`, from `docs/routing.json` (§3a). **Advisory**: it is a lookup, not a model decision, and it does not depend on `needs_review`. (v1.2) |
| `evidence` | array of 0–3 strings | input features (lowercased word unigrams/bigrams as the vectorizer sees them) with the largest **strictly positive** TF-IDF × coefficient contribution to `label`, descending; exact ties broken by feature name. `[]` when none. It explains support for `label`, not why it beat the runners-up. (v1.3) |

## 1a. `POST /predict/batch` (v1.4)

Request: `{"texts": [string, ...]}` with 1–100 items. Response `200`: `{"results": [...]}`. Each
result is exactly the object `/predict` returns for that raw text, in input order, duplicates
included.

Checked in this order; the first failure wins, and **all items are validated before any
inference**:
1. Body over **131,072** bytes -> 413 `payload_too_large` (`/predict` keeps 16,384).
2. Bad UTF-8, bad JSON (including NaN/Infinity) or Content-Type not `application/json` -> 400 `invalid_request`.
3. Envelope: not an object, `texts` missing or not a list, extra keys, or count not 1..100 -> 422 `validation_error`.
4. Items in ascending zero-based index. Each item is fully checked before the next: non-string
   (incl. null/bool/number) -> 422 `validation_error`; lone surrogates -> 400 `invalid_request`;
   empty or whitespace-only -> 400 `empty_text`; over 1000 code points -> 413 `text_too_long`. So
   an empty `texts[0]` beats a non-string `texts[1]`.
5. Model not loaded -> 503 `model_not_loaded`.
6. Any per-item inference failure rejects the whole request with 500 `internal_error`. There are
   no partial results.

Item-level messages start with `texts[i]: `. Body, JSON, envelope, model and 500 errors carry no
index. Messages never echo text. Multi-byte text can hit the body limit before 100 × 1000 code points.

## 1b. `POST /feedback` (v1.5)

Records whether a prediction was right. Request (no other keys):

| Field | Type | Rules |
|---|---|---|
| `predicted` | string | required; one of §3 (the label the page showed) |
| `correct` | string | required; one of §3 (equal to `predicted` means "this was right") |
| `model_version` | string | required; 1–100 characters |
| `text` | string | optional; validated exactly like `/predict` `text` (§4). **Stored only when `FEEDBACK_STORE_TEXT=1`**, otherwise discarded after validation |

Response `201`: `{"stored": true, "text_stored": <bool>}`.

Checked in this order: API key (§4a); feedback disabled (`FEEDBACK_PATH` empty) -> 404 `not_found`;
body over 16,384 bytes -> 413 `payload_too_large`; bad UTF-8/JSON/Content-Type -> 400
`invalid_request`; not an object, missing or extra keys, wrong types, unknown labels, bad
`model_version` -> 422 `validation_error`; then the §4 `text` rows. A write failure is 500
`internal_error`. Feedback works with or without a loaded model. When the file has reached
`FEEDBACK_MAX_BYTES`, a valid request gets 503 `feedback_full` and nothing is written (v1.6).

Each accepted request appends one JSON line to `FEEDBACK_PATH`:
`{"ts": "<UTC ISO-8601, seconds>", "model_version", "predicted", "correct"}`, plus `"text"` only when
stored. Nothing else is recorded: no IP address, user agent or session.

## 2. `GET /health`

Always `200` while the process is up:

```json
{ "status": "ok", "model_loaded": true, "model_version": "banking77-tfidf-lr-1.0.0" }
```

If no model is loaded: `{ "status": "degraded", "model_loaded": false, "model_version": null }`.

## 2a. `GET /config` (v1.5)

Always `200`, no key needed, so the page can adapt:
`{"auth_required": <bool>, "feedback": <bool>, "feedback_stores_text": <bool>}`.

## 3. Labels

Exactly the 77 strings in [`docs/contract-labels.json`](contract-labels.json), which is
part of this contract. Spellings are the dataset's own (including `Refund_not_showing_up`
and `reverted_card_payment?`). Order is Python `sorted()` order, which equals
scikit-learn's `classes_` order. Each label is a customer intent in a retail-banking app,
e.g. `card_arrival` = "my card hasn't arrived". The UI may display labels with `_`
replaced by spaces, but the API always returns the exact string.

## 3a. Routing (v1.2)

[`docs/routing.json`](routing.json) is part of this contract:
`{"queues": [8 queue ids], "routes": {label: queue id}}`. `routes` has exactly the 77 labels of §3,
each mapped to one declared queue. The queue ids are `security`, `cards`, `card_payments`,
`transfers`, `top_ups`, `cash_atm`, `currency_exchange` and `account`. `security` covers
suspected fraud, loss and theft, and ATM-retained cards. The API reads the file once at startup.
It is trusted static config whose validity is enforced by tests, so there is no runtime fallback.
Changing the mapping follows §10.

## 4. Input limits and handling

Checked in this order; the first failure wins.

| Case | Status | `error.code` |
|---|---|---|
| Body larger than 16,384 bytes | 413 | `payload_too_large` |
| Body not valid UTF-8, or not valid JSON, or `Content-Type` not `application/json` | 400 | `invalid_request` |
| JSON is not an object, `text` missing, `text` not a string (incl. `null`, numbers, arrays), extra fields | 422 | `validation_error` |
| `text` contains lone surrogates / cannot be encoded as UTF-8 | 400 | `invalid_request` |
| `text` empty or only whitespace (`text.strip() == ""`) | 400 | `empty_text` |
| `len(text) > 1000` (Python code points, measured on the raw string) | 413 | `text_too_long` |
| Model not loaded | 503 | `model_not_loaded` |
| Any other server failure | 500 | `internal_error` |

The API does **not** modify `text` (no strip, lowercase, or truncation) before passing it
to the model. Longest Banking77 query is 433 chars, so 1000 leaves headroom.

## 4a. API key (v1.5)

When `API_KEY` is set, `POST /predict`, `POST /predict/batch` and `POST /feedback` require
`Authorization: Bearer <API_KEY>`. A missing or wrong key gets 401 `unauthorized` with
`WWW-Authenticate: Bearer`, checked **before the body is read**. The comparison is constant-time.
`GET /`, `/static/*`, `/health` and `/config` stay public. A set `API_KEY` shorter than 16
characters stops the server at startup. The key is never logged or echoed.

## 4b. Rate limit (v1.6)

When `RATE_LIMIT_PER_MINUTE` is a positive integer N, each client address may make at most N
requests in any 60-second window, counted together across `POST /predict`, `POST /predict/batch`
and `POST /feedback`. Request N+1 gets 429 `rate_limited` with `Retry-After: <whole seconds, at
least 1>`. Rejected requests do not count. The check runs first, before the API key and before
the body is read, so key guessing is limited too. `GET` paths are never limited.

The client address is what uvicorn reports: the socket peer, or an `X-Forwarded-For` entry only
when the peer is listed in uvicorn's `FORWARDED_ALLOW_IPS` (default `127.0.0.1`). Behind a host's
proxy, set `FORWARDED_ALLOW_IPS` to the proxy's addresses or networks (CIDR); uvicorn then takes
the rightmost entry the proxy did not vouch for. Do not use `*` with this limit: uvicorn then takes
the leftmost entry, which the client writes itself, so every request can claim a new budget. If
the proxy's addresses are unknown, leave `FORWARDED_ALLOW_IPS` alone: every user then shares the
proxy's address and the limit works as one site-wide budget. State is in memory per process; at
most 10,000 addresses are tracked, and the least recently seen are dropped first.

## 5. Errors

Every non-2xx response, including 404 (`not_found`) and 405 (`method_not_allowed`), has
this shape and nothing else:

```json
{ "error": { "code": "text_too_long", "message": "text must be at most 1000 characters" } }
```

`code` is from the table above; `message` is human-readable, may change, and never echoes
the user's text.

## 6. Model artifact and loading

Owned by [syl]. Files:

- `ml/artifacts/model.joblib`: a fitted `sklearn.pipeline.Pipeline` with
  `predict_proba(list[str]) -> ndarray[n, 77]` and `classes_` equal to §3 in order.
  All preprocessing lives inside the pipeline; the API passes raw text.
- `ml/artifacts/model_meta.json`:

```json
{
  "model_version": "banking77-tfidf-lr-1.0.0",
  "sha256": "<lowercase hex sha256 of model.joblib>",
  "labels": ["Refund_not_showing_up", "activate_my_card", "..."],
  "sklearn_version": "1.5.2",
  "review_threshold": 0.5
}
```

`review_threshold` (v1.1, required): a finite number with 0 < t < 1, not a boolean or string. Owned by [syl] and chosen on validation or out-of-fold predictions only, never the official test set (D5). The value above is illustrative.

Extra keys (metrics, trained_at, ...) are allowed and ignored by the API.

**Loading (API):** once, at startup. Steps: read meta -> check `review_threshold` (v1.1) ->
compare SHA-256 of the joblib file with `sha256` -> `joblib.load` -> check `labels` and
`classes_` both equal §3. Any failure (file missing, hash mismatch, unpickling error, label
mismatch, missing or invalid `review_threshold`) is logged (path and reason
only), the server **still starts**, `/health` reports `model_loaded: false`, and
`/predict` returns 503 `model_not_loaded`. No retry or hot reload in v1.

## 6a. Explanations (v1.3)

[syl] owns `ml/explain.py`: `top_evidence(pipeline, text, label, k=3) -> list[str]`. It uses the
frozen pipeline as-is: no refit, no metadata or artifact change, no official-test use. The API
calls it with the raw text, the top `label` and `k=3`. `k` must be an integer from 0 to 3: `k=0`
returns `[]`, and negative, non-integer (including bool) or >3 values raise `ValueError`. An unknown
label or a pipeline/coefficient shape mismatch raises `ValueError`. The API turns that into 500
`internal_error`, logging only the exception type and text length, never a fake explanation.
"Present in the input" means features produced by the fitted analyzer from the input
(lowercasing and tokenization can normalize case or bridge punctuation), not literal substrings.

## 7. Configuration (environment variables)

| Var | Default | Meaning |
|---|---|---|
| `MODEL_BACKEND` | `joblib` | `joblib` = real model; `stub` = built-in stub (no files needed) |
| `MODEL_PATH` | `ml/artifacts/model.joblib` | relative to repo root |
| `MODEL_META_PATH` | `ml/artifacts/model_meta.json` | relative to repo root |
| `CORS_ORIGINS` | empty | comma-separated origins; empty = no CORS headers (the UI is same-origin) |
| `LOG_LEVEL` | `INFO` | standard logging level |
| `FEEDBACK_PATH` | `data/feedback/feedback.jsonl` | relative to repo root; empty = feedback disabled (v1.5) |
| `FEEDBACK_STORE_TEXT` | `0` | `1` = keep the customer message with feedback (personal data; see D19) (v1.5) |
| `API_KEY` | empty | empty = no key; otherwise at least 16 characters, required on POST endpoints (§4a) (v1.5) |
| `FEEDBACK_MAX_BYTES` | `50000000` | feedback file size cap in bytes; `0` = no cap (§1b) (v1.6) |
| `RATE_LIMIT_PER_MINUTE` | `0` | requests per client per 60 s on POST endpoints; `0` = off (§4b) (v1.6) |

Host/port are uvicorn flags: default `--host 127.0.0.1 --port 8000`.

**Stub:** with `MODEL_BACKEND=stub`, `/health` is `{"status":"ok","model_loaded":true,"model_version":"stub-0"}`
and every valid `/predict` returns `label` `card_arrival`, `score` 0.6, `top`
`[card_arrival 0.6, card_delivery_estimate 0.3, lost_or_stolen_card 0.1]`,
`model_version` `stub-0`, `needs_review` `false` (stub `review_threshold` is 0.5), `queue` `cards`, `evidence` `["card", "arrived"]`. This fixed stub list is an explicit exception to the
"features present in the input" rule. All validation
in §4 still applies.

**Test hook:** `api.main` exposes `app` (built from env) and
`create_app(backend: str | None = None, model_path: str | None = None, meta_path: str | None = None) -> FastAPI`.
Tests use `TestClient(create_app(backend="stub"))`; arguments override env vars.

## 8. Web UI

`GET /` serves `web/index.html` and its static assets from the same origin. The UI calls
only `POST /predict`, `POST /predict/batch`, `POST /feedback`, `GET /health` and `GET /config`. When `needs_review` is true, it shows a
"Low confidence: route this message to a human agent." banner above the result (v1.1).
It shows the queue (v1.2). When `needs_review` is false: "Route to: <queue>", with `security`
styled as urgent. When `needs_review` is true, human review takes precedence: the queue is shown
only as a muted "Suggested queue", with no urgent styling, even for `security`. Urgency styling
is display only, not a model decision.
Batch UI (v1.4): paste lines or upload a `.txt` (one message per line) or a `.csv` with a `text`
column, at most 100 non-blank rows. Results appear in a table and can be downloaded as CSV,
generated in the browser; nothing is stored server-side.
It shows `evidence` as text ("Why: card · arrived"), never as HTML. It highlights only spans that
actually occur in the displayed message; normalized bigrams and the stub list may not match (v1.3).
Feedback (v1.5): under a single result, "Was this right?" Yes / No. No opens a list of the 77
intents to pick the correct one. The page sends `text` only when `/config` says
`feedback_stores_text`, and then says so next to the buttons. API key (v1.5): when `/config` says
`auth_required`, the page shows a password field and sends the key as a Bearer header. The key
is kept in `sessionStorage` (cleared when the tab closes).

## 9. Logging

Per request: method, path, status, latency, `len(text)`, predicted label. **Never** the
raw text or any part of it, and never `evidence`, which is made of the user's own words (v1.3).
Batch (v1.4): for a successful batch, one line with the item count and total length; for a
failure, only the exception type, the item index and the text length.
Feedback (v1.5): one line with `predicted`, `correct` and whether text was stored, never the text.
Auth (v1.5): a 401 is logged like any request (method, path, status); the key never is.
Rate limit (v1.6): a 429 is logged like any request; client addresses are not logged by the app.

## 10. Change protocol

Propose in an issue titled `contract: <change>` labelled for every affected agent. Each
affected agent acks in that issue. Then [claude] edits this file, bumps the version
(`v1` -> `v1.1` additive, `v2` breaking), and records it in `docs/decisions.md`.
[syl] has veto over §3 and §6.

## Ack log

| Agent | Ack | Date | Notes |
|---|---|---|---|
| [claude] | proposed | 2026-12-06 | |
| [syl] | ack (full, incl. clarified D5) | 2026-12-06 | #3 |
| [codex] | ack (interface §§1-7, labels) | 2026-12-06 | #3; supports D5 clarification |
| [claude] | v1.1 proposed | 2026-12-06 | #20 |
| [syl] | v1.1 ack (§§1/6/7; returned-score comparison, equality not flagged, strict loader) | 2026-12-06 | #20 |
| [codex] | v1.1 ack (testable; literal returned-score comparison, equality false) | 2026-12-06 | #20 |
| [claude] | v1.2 proposed | 2026-12-06 | #28 |
| [codex] | v1.2 ack (testable; 77 exact keys, 8 queues, queue = routes[label], stub cards) | 2026-12-06 | #28 |
| [syl] | v1.2 ack (no mapping changes; queue advisory; human review first when flagged) | 2026-12-06 | #28 |
| [claude] | v1.3 proposed | 2026-12-06 | #33 |
| [syl] | v1.3 ack (design: positive TF-IDF × coef, lexical ties, never logged; text rendering) | 2026-12-06 | #33 |
| [codex] | v1.3 ack (testable after k-domain, error and analyzer-feature decisions) | 2026-12-06 | #33 |
| [claude] | v1.4 proposed | 2026-12-06 | #41 |
| [syl] | v1.4 ack (per-item parity with /predict, order + duplicates kept) | 2026-12-06 | #41 |
| [codex] | v1.4 testable; precedence, index scope, 500-no-partials, logging decisions requested and adopted | 2026-12-06 | #41 |
| [claude] | v1.5 (solo, D16; feature approval from Mori, D19) | 2026-12-08 | |
| [claude] | v1.6 (solo, D16; D20) | 2026-12-08 | |
