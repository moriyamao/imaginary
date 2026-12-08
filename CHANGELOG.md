# Changelog

Contract versions refer to [docs/contract.md](docs/contract.md); decisions (Dn) to
[docs/decisions.md](docs/decisions.md). The model artifact (`banking77-tfidf-lr-1.0.0`,
SHA-256 `69a1f667…7226`) has not changed since v1.0.

## Unreleased: solo hardening (D16, D17)
- **Feedback (contract v1.5, D19):** `POST /feedback` records whether a prediction was right.
  It stores labels only unless `FEEDBACK_STORE_TEXT=1`, with no IP or session. `GET /config` tells
  the page which features are on (#87).
  The page asks "Was this right?" under each result; "No" offers the runners-up first, then all
  intents (#88).
- **Optional API key (contract v1.5):** set `API_KEY` (16+ characters) to require
  `Authorization: Bearer <key>` on the POST endpoints, checked before the body is read. The page
  then shows a key field and keeps the key for the tab only (#89).
- **Deploy setup (D19):** `Dockerfile` (non-root, runtime files only, health check), a CI job that
  builds and smoke-tests the image, an optional free-plan Render blueprint, and `docs/deploy.md`.
  Not deployed: that needs Mori's own hosting account (#90).
- **Security:** web dependencies upgraded after `pip-audit` (FastAPI 0.165.2 / Starlette 1.10.0,
  pytest 9.2.0); no known vulnerabilities (#64, D17). CI actions pinned to commit SHAs (#65).
  The test client now uses `httpx2`, Starlette's named successor to `httpx` (#67).
- **Security:** request bodies are capped while streaming, so chunked uploads can't be buffered
  without limit (#63). Every response now carries a strict CSP, nosniff, no framing and no
  referrer (#59). The request log percent-encodes the URL path, so a crafted path can't put
  terminal escapes or bidi overrides into the operator's console (#71).
- **Contract compliance:** deeply nested JSON (`[[[[…`) now gets 400 `invalid_request` instead
  of a plain-text 500, and any unexpected failure returns the contract's 500 `internal_error`
  shape with security headers, logging only the exception type (#72).
- **Reproducibility:** `python -m ml.review_threshold [--write-meta]` re-derives the review
  cutoff and reproduces 0.4358 exactly (#62).
- **Performance:** evidence words median 2.99 ms → 0.21 ms (cached vocabulary) (#60).
- **Performance:** inference runs in a worker thread, so a 100-message batch (~128 ms) no longer
  stalls other requests: `/health` during a batch went from ~126 ms to ~4 ms (#73).
- **Accessibility:** labels for the batch inputs, `aria-busy`, table header scope (#59).
- **Demo:** `scripts/demo.ps1` and `docs/demo.md` (#58).
- **Tests:** web UI helpers moved into `web/static/lib.js` with 10 Node built-in unit tests in CI
  (CSV parsing, formula guard, evidence highlights, code-point counting) (#69).
- **Batch UI:** the form measures the exact request body and blocks a batch over the 128 KB limit
  with a plain message ("too much text … split the batch") instead of a raw server 413 (#76).
  CI pins Node 24 for these tests (#75).
- **Accessibility:** dark-mode primary buttons had white text at 2.47:1 contrast; they now use
  dark text (7.58:1). A new test checks WCAG AA contrast for 13 color pairs in both themes from
  the stylesheet. Also restores the character count beside the example chips, which #76 had
  pushed onto its own line (#78).
- **Batch download:** the results CSV starts with a UTF-8 BOM, so Excel on Windows shows accents
  and emoji correctly; re-uploading the file still works (#80).
- **Security:** a weekly `pip-audit` workflow checks the pinned requirements for new advisories
  (also on demand and on PRs that change requirements) (#83).

## v1.5: not shipped (D15)
- Temperature scaling, a preregistered experiment (#53): ECE 0.194 → 0.012, but the review flag
  would catch 87.8% of the CLINC150 out-of-scope benchmark, below the 91.1% gate. Mori decided not
  to ship (#55).

## v1.4: batch triage (contract v1.4, D14)
- `POST /predict/batch` (1–100 texts, all-or-nothing validation, indexed item errors) and the
  "Batch triage" UI with CSV/TXT import and CSV export (#44, #45, #47, #50).
- Measurements (evaluation only): out-of-domain review-flag recall 94.1% on CLINC150 (#43);
  calibration ECE 0.166, underconfident on held-out validation (#48).

## v1.3: evidence (contract v1.3, D13)
- `evidence`: up to 3 input terms that most supported the label, shown as "Why: …" with
  highlights (#35, #36, #37, #38, #40).

## v1.2: routing (contract v1.2, D12)
- `queue`: each of the 77 intents maps to one of 8 team queues (`docs/routing.json`); security
  is styled urgent unless the result is flagged (#30, #31, #32, #34).

## v1.1: human-review flag (contract v1.1, D10)
- `needs_review` when the score is below `review_threshold` (0.4358, chosen on validation)
  (#21, #22, #23, #24, #25). CI on Windows added (#19).

## v1.0: first release (contract v1)
- Banking77 TF-IDF + logistic regression: macro-F1 0.891 on the single official test run
  (#9). FastAPI `/predict` + `/health`, web UI, contract-first tests (#6, #7, #8, #12, #14).
