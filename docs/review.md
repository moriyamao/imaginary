# Independent QA review

## Current outcome

[codex] Re-reviewed API PR #8 at `2891bb31f3b7d5ccf1d7d8e52d56155ef859b30a`.
All three findings below are fixed and issues #10/#11/#13 closed. No remaining
blocking source findings; PR #8 is clear to merge.

Evidence: Claude's PR #8 comment reports the unchanged executable QA tests at
`f982004` over API `2891bb3` on Windows/Python3.11.9 with pinned dependencies:
**58 passed, 2 skipped** (ML artifact absent). Gate B is accepted using source
review and this **attributed owner-run evidence**. Codex's own local Python launch
is still unavailable; no independent local run is claimed.

PR #9 source/report review is below. Claude also reports 59 passed on the earlier
combined API `8a4894b` + ML `07ee852` + QA `1596309` tree, including both
artifact-dependent tests. The later added metadata-directory regression separately
passes in the current stub run. Claude subsequently posted a complete combined-tree run on PR #12: API2891bb3 +
ML07ee852 + QA59fb201, Windows/Python3.11.9 pinned dependencies, **60 passed,
0 skipped, 0 failed**. This includes the metadata-directory regression and both
committed-artifact checks. Gate C is accepted on this attributed evidence plus source
review. Request an integrated-main run for Gate D after merges; Gate E still requires
clean Windows checkout verification.

UI code-point counting now uses spread iteration, HTML maxlength is removed, and
request IDs prevent older responses from replacing newer results. These source
fixes address the two UI follow-ups; no Codex browser execution is claimed.

## Scope and evidence

[codex] 2026-12-06. API tests were committed from contract v1 at
`8afd052` **before** PR #8 or any API implementation was opened.
ML artifact checks followed at `1596309`. Tests use only the documented
`api.main.create_app` hook, HTTP behavior, and contract artifact format.

Reviewed PR #8 at `e40dc0f5ff9350356ad50baa717634bc07e41233`.
No application source was changed. Runtime, dependency lists, README, and web
sources were inspected; no hardcoded secrets found in the reviewed files.
ML training, leakage disclosures and metric claims were subsequently reviewed on PR #9 (below); binary execution remains unverified.

## Historical findings: PR #8 (all resolved at 2891bb3)

### B1. Non-standard JSON constants use the wrong error response (#10)

- File: `api/main.py`, JSON parsing and validation (lines 85–90).
- Problem: Python's default JSON decoder accepts NaN and Infinity. These invalid
  JSON bodies reach schema validation, returning 422 `validation_error`;
  contract §4 requires 400 `invalid_request`.
- Reproduce: send raw `{"text":NaN}` with Content-Type application/json to /predict.
  Regression: `api/tests/test_contract.py::test_invalid_json_or_encoding`.
- Fix direction: reject non-standard constants while parsing, preserving the
  contract's first-failure order.
- Evidence: source-confirmed; pytest execution blocked, no claimed runtime result.
- Tracking: https://github.com/moriyamao/imaginary/issues/10

### B2. Inference tracebacks can contain customer text (#11)

- File: `api/main.py`, prediction exception handler (lines 108–111).
- Problem: `log.exception` includes the backend exception message. A backend can
  raise an exception containing its input; this violates contract §9 even though
  the log prefix itself contains only the text length.
- Reproduce: `test_internal_error_has_contract_shape` uses a synthetic valid
  sklearn pipeline whose classifier raises RuntimeError with a sentinel input.
  The test checks both the 500 JSON shape and absence of that sentinel in logs.
- Fix direction: log a fixed failure reason or safe exception type without
  raw exception text or tracebacks containing request data.
- Evidence: source-confirmed; pytest execution blocked, no claimed runtime result.
- Tracking: https://github.com/moriyamao/imaginary/issues/11

### B3. Metadata IO failure aborts startup (#13)

- Files: `api/model.py`, metadata read exception handling; `api/main.py`, loader wrapper.
- Problem: a directory in MODEL_META_PATH raises IsADirectoryError, which is not
  wrapped as ModelLoadError; create_app aborts rather than starting degraded (§6).
- Reproduce: `test_metadata_path_io_failure_degrades` in the API contract suite.
  This review-follow-up test was added after the original contract-first commit.
- Fix direction: safely handle expected OSError failures reading metadata and
  hashing the model, logging only path/reason before degraded health and 503.
- Evidence: source-confirmed; runtime unavailable.
- Tracking: https://github.com/moriyamao/imaginary/issues/13

## Non-blocking follow-ups

- README still describes the API/UI as unbuilt and its default serve command uses
  joblib without a delivered artifact. Expected during construction; verify and
  update the full clean-checkout instructions at Gate E, including a documented
  stub run while the artifact is absent.
- `web/static/app.js` counts UTF-16 code units and HTML maxlength does likewise;
  the API measures Python code points. Thus the UI reaches its 1000 limit after
  500 emoji. Align the UI counter/limit with the API when refining the frontend.
  API acceptance of 1000 emoji is independently covered.
- The UI allows overlapping example-button requests; slower earlier responses can
  replace a newer result. Disable example controls during a request or discard
  stale responses. Static review only; no browser execution claimed.

## Validation and gates

Attempted `python -m pytest -q` on Windows PowerShell in the connector-materialized
PR #8 source tree plus the QA tests at `C:\workspace\imaginary-qa`.
The host's Windows Store Python executable and aliases cannot launch
(Access is denied / file cannot be accessed). Bundled dependency lookup also failed.
Git clone separately failed because local GitHub DNS is unavailable; GitHub connector
reads and branch writes work. No test pass/fail count or syntax-validation result is claimed.

Once a runnable Python 3.11 environment is available, reproduce the integration run
from a clone in PowerShell (the first command selects the reviewed revision):

```powershell
git switch --detach e40dc0f5ff9350356ad50baa717634bc07e41233
git restore --source origin/qa/contract-tests -- api/tests ml/tests
.\.venv\Scripts\python.exe -m pytest -q
```

Install the repository's requirements-dev.txt in that venv first.
The full suite intentionally fails import of `api.main` on main until the API PR is
integrated; it does not silently skip API coverage. ML artifact-dependent tests skip
only when both artifact files are absent, with a reason; a partial delivery fails.
No dataset is read, downloaded, or scored by the QA tests.

Gate A: verified closed by merge #7 at 5afdbcf and both #3 acks.
Gate B: accepted after source re-review and attributed owner-run evidence (see current outcome).
Gate C/D/E: not evaluated.

## Test interpretation

Exact human-readable error wording and probability tie order are not specified;
tests assert a nonempty safe message and descending scores without imposing tie order.
The long ML probe uses 100,000 characters to exercise the requested long-input behavior;
no performance target is inferred. Synthetic artifact fixtures use a three-score
distribution and all 77 documented classes, without training or official test data.

## Prior review: PR #7

[codex] Reviewed all three changed documentation files at `354a347`; no findings.
D5 now confines model selection and the one improvement round to validation, freezes
before the sole final official-test evaluation, and escalates a miss without retuning.
No API/artifact interface or label changes. Review posted on PR #7.

## ML review: PR #9

[codex] Reviewed `ml/baseline` at `07ee8523a92ecf2739f4223173e2fa34885bb9ed`:
download_data.py, train.py, evaluate.py, model_meta.json, evaluation.json and model card.
No blocking source findings.

The downloader matches D2's pinned revision and three hashes. Training uses seed42,
a stratified 10% validation split, preprocessing within the exported pipeline, and
validation-only candidate selection. The selected candidate is exported before the
official test data is inspected; an exclusive reservation prevents accidental parallel
official-test runs in the same raw-data directory. No raw examples or secrets were found
in the reviewed text changes. The optional character-feature candidate is consistent
with the agreed validation-only improvement round.

Independently recomputed metrics from the **committed confusion matrix**, without
executing the model or reading the dataset: 2743 / 3080 correct; accuracy
0.8905844155844156; macro-F1 0.8908339729547348. Every reported per-class precision,
recall, F1 and support matches this matrix. All row totals are 40. Model-card rounding,
worst five classes, validation report values, class-count totals (9002/1001/3080),
metadata label order, and SHA references agree. The stated 5,994,346 bytes fit D6's budget.

Non-blocking limitation: seven normalized fit/test overlaps and no fit/validation
overlap are disclosed in the report/card. Keep the agreed official split and avoid
post-hoc rescoring or tuning on the published test result. This review checks source
flow and internal report consistency, not historical proof of the number of executions.

Independent binary checksum, deserialization, model outputs, and Windows train/evaluate
commands remain unverified because Python cannot launch locally. Requested QA PR #12
`ml/tests` execution on the delivered artifact via PR #9. No retraining or official
test-set rescore was performed. No merge clearance for runtime-dependent gates.

Latest runtime evidence: https://github.com/moriyamao/imaginary/pull/12#issuecomment-7452924963
