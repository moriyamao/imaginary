# Independent QA review

## Current v1.1 runtime outcome

[codex] Runtime clearance posted on #21 at bc9ad90 after independently reading
Actions run47658869512/job146111549917: Windows Server2025, PowerShell7,
CPython3.11.9, pinned install, **81 passed, 1 warning in 2.55s**. Checkout was
PR merge6dffdc2: bc9ad90 into maina4657f7. API/UI blobs match the prior source
review645818f; test blobs match contract-first API814182d and ML45845dd.
No skipped artifact tests were reported. This is independently observed CI evidence,
not a local Python execution or an owner-only report.
https://github.com/moriyamao/imaginary/actions/runs/47658869512

#21 (including #24 tests) merged as baeba67 after clearance. No blocking runtime
findings remain. The historical local-runtime limitation below remains accurate;
GitHub Actions now provides executable results accessible to QA.

## Current gate status (2026-12-06)

- Gate D confirmed on integrated main `b08375af6f010b5a9ecc96972c4fc44d50e3d685`.
  All reviewed build slices and tests are merged; no runtime blocking issues remain.
  API test blob `27f392d` matches the reviewed suite. Claude reports Windows,
  Python3.11.9, pinned requirements-dev.txt: **60 passed, 0 skipped, 0 failed**;
  committed artifact SHA matches model card and metadata.
  Evidence: https://github.com/moriyamao/imaginary/issues/5#issuecomment-7452982880
- PR #14 documentation blockers #15/#16 are resolved and closed. Final review
  at `25a0bff` clears PR #14 to merge; historical findings below refer to d6c7c90.
- Gate E: Claude reports a fresh empty-folder clone of `feat/docs` at `cca4a31`,
  install exit0, 60 tests passed, health/model loaded, example prediction and browser
  UI success. Exact venv command paths and revision were verified in status at
  `9abc1e4`. This is attributed Claude-run evidence; independent Codex execution
  remains unavailable. Final-main Gate E confirmation is pending.

## Prior runtime review outcome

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

## Historical non-blocking follow-ups (UI items resolved; README reviewed in PR #14)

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
Gate C: accepted from attributed complete combined-tree evidence.
Gate D: confirmed on integrated main b08375a; see current gate status.
Gate E: branch-run evidence reported by Claude; final-main confirmation pending.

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
test-set rescore was performed. This described the original runtime limitation; subsequent owner-run evidence and gate decisions are recorded above.

Latest runtime evidence: https://github.com/moriyamao/imaginary/pull/12#issuecomment-7452924963

## Documentation review: PR #14

[codex] Reviewed `feat/docs` at `d6c7c90ac6bd8e0e62b0bad659f00626c8f16e95`.
README, writeup and status compared with model card, frozen report, QA record,
contract v1 and decisions D1–D9. ML scores, count-only comparator and weakest-class
figures match. No model execution, official-test rescoring or retraining requested.

### D1. Blocking: incorrect QA chronology and scope (#15)

- Files: docs/writeup.md, Testing and review / Who did what; README, How it was built.
- Claims all 60 tests preceded source review and every bug first had a failing run.
  The metadata-directory regression was added after source review at f982004;
  no pre-fix failed run for #13 is recorded. #10/#11 do have Claude's pre-fix failures.
- Claims every PR reviewed and four non-blocking findings. D9 records the explicit
  bootstrap #6 prior-review exception. Final review record lists three non-blocking
  follow-ups; loader finding was promoted to blocking.
- Reproduce: compare these passages with this file's Scope, B3, non-blocking list,
  D9, and the cited #8 execution comments.
- Fix: describe the initial contract-first suite plus one review-follow-up regression;
  separate source findings from observed failing runs; attribute execution to Claude;
  acknowledge bootstrap exception and omit unsupported finding count.
- Tracking: https://github.com/moriyamao/imaginary/issues/15

### D2. Blocking: evaluation-lock bypass and overly broad restore instructions (#16)

- File: README, Retraining paragraph.
- Deleting data/raw to repeat scoring undermines D5's single-use/no-test-tuning rule.
  git checkout -- ml/ also discards unrelated tracked source/test modifications.
- Fix: use ml.evaluate for the frozen result; preserve the reservation, with any
  new evaluation following owner-approved procedure. Restore only model.joblib,
  model_meta.json and evaluation.json. Describe one observed clean reproduction,
  not a guarantee of identical metrics or changed bytes on every future run.
- Reproduce: compare README paragraph to D5 and model card artifact/command section.
- Tracking: https://github.com/moriyamao/imaginary/issues/16

### Documentation follow-ups

- docs/writeup.md's ~25ms serving claim lacks sample size, statistic and benchmark
  method in the reviewed evidence. Add a dated measurement record or remove it.
- Writeup says four commands; README quick start includes five command lines with cd.
- Gate E status record abbreviates pytest/uvicorn as bare python despite installation
  into an unactivated venv. Record the exact venv executable commands and revision.
- No docs merge clearance at d6c7c90 until #15/#16 are corrected.

## Final PR #14 review: 25a0bff

[codex] Documentation is clear to merge after re-review at
`25a0bffe9ff3138b3589c7af5094ab67f000176a`; no remaining blocking findings.

- #16 resolved at e2fda9f: preserve the evaluation reservation, use ml.evaluate,
  restore only model.joblib/model_meta.json/evaluation.json, and describe one
  observed clean reproduction rather than promising every future run.
- #15 resolved at 25a0bff after 9abc1e4 chronology fixes: initial contract-first
  suite plus the later #13 regression; Claude's execution attribution; bootstrap
  exception; accurate finding counts and distinction between pre-fix test failures
  (#10/#11) and source-first finding (#13).
- Metrics, label set, worst classes and count-only majority comparator agree with
  the model card and frozen report. No official test data was rescored.
- Serving timing is now explicitly an informal dated six-message test-client check,
  with first-request and subsequent ranges. This is reported by Claude, not an
  independently executed Codex benchmark.
- The command-count claim is generalized; exact venv pip/pytest/uvicorn commands,
  Python version, branch/revision and port substitution are recorded in status.

Gate D remains confirmed on b08375a using reviewed integrated code/tests and
Claude's attributed Windows/Python3.11.9 pinned-dependency run: 60 passed, zero
skipped/failed. Gate E branch-run evidence at cca4a31 is accepted with the same
attribution; final-main fresh-clone confirmation is requested after merging #14.
No application, model, metrics or test changes were made in this follow-up.


## CI review: PR #19

[codex] Reviewed d22331e: Windows PR/main-push workflow, CPython3.11, pinned
requirements-dev.txt installation, unfiltered pytest, read-only contents token.
No blocking findings; clear-to-merge review posted.

Independently read Actions run47657650639/job146107676507 logs through the connector:
checkout merge876d294 (d22331e into 1d2cf5), Windows Server2025, PowerShell7,
CPython3.11.9, dependency install successful, **60 passed, 1 warning in 1.72s**.
This is CI-observed evidence, not a Codex local Python run.
https://github.com/moriyamao/imaginary/actions/runs/47657650639

Non-blocking runner warnings: Node20-targeted actions run under Node24; Starlette/
AnyIO emits a deprecation warning. Neither caused failures. No retraining or official
dataset scoring occurs in this workflow.

## v1.1 contract-first tests: issue #20

[codex] Acked testability of the additive proposal before opening draft PR #21.
API tests committed at 814182d; artifact tests at 45845dd, both before any #21 source
read. Contract rule: needs_review is a strict boolean computed from the returned
four-decimal score < review_threshold; equality yields false. Syl and Claude
confirmed the same interpretation in #20.

Coverage adds six below/equal/above cases including a raw-versus-returned-score
rounding boundary; thirteen invalid metadata threshold values; missing threshold;
and startup-only metadata loading. Existing exact prediction shapes/stub expectation
and synthetic metadata fixtures are updated to v1.1. Artifact tests require finite
strict numeric 0<t<1 and preserve the exact shipped v1 model hash. No score/label/
top/version expectations, prior regressions, or error assertions were weakened.

Executable command remains python -m pytest from the repo root. The v1.1 tests are
expected to fail on the unmodified v1 service/metadata; they must run on the agreed
v1.1 API plus Syl's metadata. No v1.1 passing result is claimed at authoring time.
Local Python remains unavailable; CI is now the preferred independent result source.


## v1.1 source reviews: PRs #21, #22, #23

[codex] Opened #21 only after API814182d and ML45845dd test commits. No blocking
source findings in API/UI645818f, metadata/card fe18582, or contract906d7c0.

- #23 matches the acks: strict boolean from returned rounded score, equality false,
  finite strict numeric threshold, strict degradation, stub false and review banner.
  Non-blocking text clarifications: D10's predeclared item is the selection method,
  not the data-dependent cutoff; loader sequence should allow threshold validation
  before deserialization (as implementation safely does). Correct contract PR is
  #23; an earlier #20 comment called it #22 before the PR-number race resolved.
- #22 only adds metadata threshold0.4358 and card documentation. Checked arithmetic:
  accepted821/1001=82.02%, flagged180/1001=17.98%, correct780/821=95.01%;
  flagged errors78/119=65.55%; previous cutoff780/822=94.89%. Consistent with
  frozen validation882 correct/119 wrong. No selection script/prediction vector is
  in the diff, so the lowest cutoff is an attributed Syl measurement rather than
  an independently reconstructed selection. No official-test scoring requested.
  Model/card warn the original training command produces metadata without a new
  validation-derived threshold; no fallback or silent threshold reuse is allowed.
- #21 rejects invalid thresholds including bool/string/NaN/Infinity, stores the
  startup threshold, compares the returned score and adds the conditional status
  banner using textContent. Previous label/score/top/version behavior is unchanged.

Claude reports a local Windows/Python3.11.9/pinned-deps combined run:
main8c9a041 + contract#23 + metadata#22 + API#21 + QA9e4df83 = **81 passed**.
This report is attributed, not an independently read v1.1 CI result. Requested a
combined revision visible to Windows Actions for independent log verification
before runtime clearance. Metadata must precede the strict API; API and tests must
land together. Current QA code is unchanged after API814182d/ML45845dd.


## Docs and team protocol: PRs #25 and #27

[codex] #25 reviewed at5ccfd51 against binding v1.1, model card, QA provenance
and independently read81-pass CI. Threshold0.4358, returned-score rule, validation
fit-only method, accepted/flagged counts, unchanged model,21 contract-first cases,
CI claim, limitations and strict-loader retraining warning agree.

One non-blocking factual rounding correction is requested before docs merge:
78/119*100 =65.546218...%, hence65.5% at one decimal or65.55% at two, not65.6%.
Syl independently noted the same. Keep #25 behind the runtime merge; otherwise
no findings. No model execution, retraining or official-test scoring requested.

[codex] #27 reviewed all4 files atad7e5e8: D11 and the three role headers match
Mori's TEAM BOARD #26 instruction. Non-leaders comment; only Claude edits the body.
Task/session status cadence, topic-specific issues, halt/trust/ownership/scope and
contract boundaries are retained. Clear to merge; no runtime tests needed for
this instruction/documentation-only change. Board body was never edited by Codex.

## v1.2 proposal #28: testability only

Parsed the proposed8-queue mapping against current contract labels:77 unique labels,
no missing/extra/duplicate labels, all declared queue counts correct; card_arrival
maps to cards. Testability ack posted with plan to verify routing file coverage,
valid queue targets, queue lookup by top label, independence from needs_review,
stub value and unchanged existing fields.

No v1.2 implementation was opened or tests started. Proposal says work begins after
the v1.1 merge queue finishes and both acks/binding text. Routing config is trusted
startup data; validity is enforced by tests, without inventing a runtime fallback.


## v1.2 contract-first test provenance

[codex] Reviewed #30 at0975bb4 before application #31. Routing file matches #28
row-for-row:77 unique exact labels,8 distinct declared queues and all route targets
declared; stub card_arrival maps to cards. Contract §8 preserves human-review-first
display: flagged security is only a muted Suggested queue, with no urgent styling.

API tests committed at41393d2 BEFORE opening #31. Exact response/stub assertions
gain queue. The contract-file check detects duplicate JSON keys, validates77 exact
labels and8 queue ids, and checks anchor routes. Synthetic pipelines exercise all77
top labels twice (needs_review false/true), checking unchanged label/score/top/version,
strict flag and queue=routes[top label]. Existing v1/v1.1 regressions are retained.
No application, model, metadata or official-test data changes.

Runtime evidence is pending agreed v1.2 integration/CI; tests intentionally do not
pass against the unchanged v1.1 API without queue. One-command entry remains
python -m pytest. Tests derive expected mappings from the binding contract artifact,
not application internals.


## v1.2 application/docs source reviews and v1.3 testability

[codex] Opened #31 only after tests41393d2 and QA PR #34. Reviewed frozen API/UI
650e489,4-file diff: ROUTES read once from trusted static contract data, response
queue lookup uses top label independently of review flag. Flagged queue uses only
muted Suggested queue text with no urgent class/wording, even for security.
Unflagged security uses urgent display. All user-visible text uses textContent.
No model/meta/label changes or raw text logging changes. No blocking source findings;
runtime clearance waits on combined Windows CI with the236-case suite.

[codex] #32 reviewed at1a25978 against contract and source: exact queue example
transaction_charged_twice->card_payments,8 queues/77 labels, advisory lookup, muted
flagged-security priority rule and unchanged metrics agree. No blocking findings;
merge after #31 runtime clearance. Non-blocking wording suggestion: README's
"after human review" can imply a completed workflow; prefer review takes precedence
and queue remains a muted suggestion (the product has no review-completion state).

[codex] #33 proposal testability review posted without opening any explanation
implementation. Core tests can use synthetic fitted TF-IDF/linear fixtures for
present analyzer features, positive contributions, descending weights/lexical
ties,0..3 distinct strings, empty/OOV, explicit fixed-stub exception and privacy.
Requested helper k domain and integration-error/API500 rules before a full ack.
This is a boundary/error clarification, not new model functionality. No v1.3 tests,
ML source or API source read for that version yet.


## v1.2 runtime clearance

[codex] Independently read Actions47662682968/job146123565963:
checkout merge1151f1b (PR head38290c5 into main3e055e7), CPython3.11.9 on Windows,
pinned install, **236 passed,1 warning in4.96s**. No skipped tests reported.
API/UI blobs match reviewed650e489; API test blob9196ac1 matches contract-first41393d2.
Runtime/merge clearance posted on #31; no blocking findings.
https://github.com/moriyamao/imaginary/actions/runs/47662682968

The236-case total is81 prior cases plus1 routing-file contract check and154
all-label/review-state combinations. Tests were not weakened after implementation
review. UI rule verified by source, not an independently executed QA browser session.

## v1.3 testability follow-up (#33)

Leader adopted integer k0..3 (bool/non-integer/out-of-range raises ValueError;
k0 returns[]), unknown-label/shape errors as ValueError -> API500 internal_error
without input/evidence logs, and fitted-analyzer features rather than substrings.
Full testability ack posted after these decisions. Binding text/D13 requested
before versioned tests; ML explanation PR #35 remains unopened by QA.


## v1.3 contract-first tests and source review

[codex] Reviewed binding PR #36 at7478a10 against full issue #33 ack/D13; no
blocking text findings. API shape/fixture commitd376488, helper test3e7d76b,
raw-boundary11f8303, API cases0d2f16f and focused-helper cleanup3d94e5c were
all committed before opening #35 or #37. QA PR #38 targets main. No implementation,
model, metadata or dataset was edited.

Coverage: strict evidence shape/stub exception; positive TF-IDF times exact class
coefficient, descending and lexical ties; actual term frequency; absent, zero and
negative features excluded; analyzer normalization, punctuation and overlapping
bigrams; empty/OOV; all k0..3 plus invalid values; unknown-label and matrix-shape
ValueErrors; deterministic/nonmutating helper and API; evidence independent of
review flag; safe500/no private logging. Prior score/routing/error assertions remain.
Legacy synthetic estimators now have fitted TF-IDF and LR-compatible coefficients;
the raw-text test allows prediction and explanation to each transform while checking
every input remains unchanged. This follows section6a without mocking internals.

Source reviews after those commits:
- #35 e2cde1a: sparse contribution implementation, strict k/label/shape handling,
  lexical order, no logging/refit/artifact/data changes agree. Model-card limitations
  correctly describe positive linear-score support, overlapping features and no
  causal/runner-up claim. No blocking source findings; helper clear before integration.
- #37 d67d5a1: raw text/top label/k3 helper call, fixed stub evidence, exact response
  addition, safe500 path, DOM text rendering and matched input spans agree. Review
  precedence/routing behavior remains. No blocking source findings.
- After source review, refined the API shape-error fixture to keep prediction valid
  and isolate the helper error, and enabled INFO capture for evidence privacy checks.
  These are QA follow-up improvements, separate from original contract-first commits.

Runtime v1.3 clearance is pending independent Windows CI on the combined source/tests.
No local execution or passing result is claimed. Command: python -m pytest -q.

Additional v1.2 completion: independently observed main7af8809 CI47663231651,
job146125293141:236 passed,1 warning in3.98s. #32 wording note resolved in final
7d2397d before merge8d0ee86; no remaining documentation finding.


### v1.3 first integrated CI: QA fixture correction

[codex] Independently read run47664190574/job146128341201 at feature head424be9f:
162 failed,112 passed,1 warning. This run used earlier API test blob9212136.
The adapted test classifiers incorrectly called len() on a SciPy sparse matrix,
raising TypeError before the intended predictions. Corrected both row counts to
texts.shape[0] in QA commitc01bdc9; no expected prediction/routing/error behavior
was changed. This is a QA fixture defect, not a reported application defect.
The ML helper contract tests passed in that run. A current combined rerun is required.


## v1.3 runtime clearance and documentation review

[codex] Independently read CI47664757096/job146130074214 for #37 head
a95792fefa857a64a4240d979b6186905a990eb8: Windows, CPython3.11.9,
pinned install, **274 passed,1 warning in2.82s**; no skips reported. All API/UI
blobs match source-reviewed d67d5a1; helper matches e2cde1a. Corrected API test
fdcc4d7 and ML test a224fb3 match QA2231c9f; review/status records also match.
Runtime/merge clearance posted on #37; no blocking findings remain. This is
independently observed CI, not local Python or browser execution.
https://github.com/moriyamao/imaginary/actions/runs/47664757096

#40 c1f7110 README/writeup reviewed against v1.3/D13, source/helper/card, QA
history and closed #39. No blocking findings; clear after #37 and Syl's ML check.
Positive contribution method/tie rule, privacy, support versus runner-up distinction,
fixture-debugging chronology and274-pass claim agree. Non-blocking: README should
qualify highlighting as matching spans only and mention normalized features/empty
evidence. Example evidence is attributed to owner computation on the frozen model;
no independent rescore or official-test access was performed.


## v1.4 batch proposal testability (#41)

[codex] Core design testable: ordered per-item exact /predict parity, duplicates,
1..100 boundaries, indexed item errors, distinct body cap, strict raw/code-point limits,
503/stub/privacy. No v1.4 implementation read and no versioned tests yet.
Full ack awaits explicit precedence: global body/envelope checks, then ascending
zero-based item validation (type/surrogate/empty/length), all before inference;
non-item errors have no artificial index; item inference faults return safe500 with
no partial response; /predict keeps its existing byte cap. Clarifications proposed
on #41, not assumed binding. Binding contract text must precede tests.


## v1.4 contract-first tests and source reviews

[codex] #44 binding text932115c matches resolved #41 decisions; full testability ack
and text clearance posted. Batch tests490812f committed and QA #47 opened BEFORE
reading #45. Existing tests unchanged. Coverage: exact ordered real/stub parity,
duplicates,1/100/101 bounds, envelope and indexed item errors, first-item precedence,
surrogates/UTF8/JSON/media, independent body limits, raw code-point limits,
all validation before any inference,503,500/no partials,privacy and determinism.
No local test execution claimed; combined Windows CI required.

#43 ee7bbbb source/card: bounded pinned in-memory download, oos_test-only inference,
frozen model/meta/version/class checks, API-matching rounding/tie behavior, aggregate
output only. No training, threshold change or Banking77 test use. No blocking source
findings.941/1000=94.1%,59/1000=5.9%; CLINC-versus-Banking77 scope caveat and
nonproduction/noncalibration limitations are appropriate. Numerical results and data
digest remain attributed Syl measurements, not independently reproduced QA scoring.
Pinned license citation could not be retrieved independently through browsing; CC BY3.0
remains attributed to Syl's verification. No official-test rescore requested.

#45 4e3160d reviewed after490812f. API precedence/shared per-item output/no partials
agree. Blocking #49: api/main.py run_model failure log lacks item index required by
binding section9. Reproduce with second valid item throwing after first succeeds;
safe log identifies only exception type/length. Owner should enumerate and log index,
preserving unindexed500 response/no private data. Regressionaa8b305 added AFTER
source review (separate from original contract-first suite).
Non-blocking: CSV multiline cells are flattened before submission; document or
preserve raw fields. Batch input can reenable submission during outstanding fetch;
apply stale-response protection. Source fixes belong to owner. Runtime pending CI.


## Validation calibration review: #48

[codex] Reviewed921bcb7 after its board assignment. No blocking source/report
findings. Hash-checked train-only fetch, fixed recipe/seed42 holdout, in-memory fit,
no export/calibrator/cutoff change/official-test access. Decimal-unit bin assignment,
last-bin inclusion and equality-accepted cutoff agree; count-weighted absolute
bin ECE implements documented method. Counts sum1001;780/821=95.01%,
102/180=56.67%,882/1001=88.11%. All-bin underconfidence is consistent with the
overall mean-score/accuracy gap and ECE. Same-split selection caveat is explicit.
Measured ECE/bin means remain attributed Syl results; QA did not rerun training.
Source/report clearance posted on #48. Batch #49 remains blocking and CI pending.


## v1.4 runtime clearance and follow-up reviews (2026-12-07 Manila)

[codex] #49 verified fixed and closed at #45 ee28114: batch failure log now
includes safe exception type, item index and length; single log unchanged,
500 response unindexed/no partials. Raw fileMessages preserves CSV fields;
request IDs suppress stale batch responses. UI checks are source review only.

Independently read CI47669639726/job146145510385: checkout3296ef9
(ee28114 into5bea9d4), Windows/CPython3.11.9,pinned install,
**319 passed,1 warning in5.51s**,no skips reported. API test and record blobs
match QA1e03948 exactly. Runtime clearance posted on #45; no remaining
blocking application findings. No independent local Python/browser run claimed.
https://github.com/moriyamao/imaginary/actions/runs/47669639726

#50 036237a: commands/batch behavior/fix history/numbers agree, but blocking
writeup wording extrapolates validation/CLINC observations to production.
Align with Syl's review: validation-fit scope,59/1000 benchmark unflagged,
at-or-above cutoff; replace below-diagonal wording with observed accuracy
exceeding mean score. No new evaluation needed; clearance pending text fix.

#51 design notes posted before any v1.5 source/tests. Experiment-only GO is
testable: nested grouped OOF, whole-pipeline refits, class alignment, no outer/OOS
selection or official-test access. Synthetic QA will cover temperature transform,
stable softmax, top/tie order, rounded cutoff, strict meta/version/checksum,
degraded loading, unchanged evidence/routing/stub and single/batch parity.
Requested preregistered comparator policy, coverage reference, improvement tolerances,
numeric OOS-regression bound and optimizer/T bounds before experiment. No shipping
ack or contract adoption implied; binding text precedes contract-first tests.


## Final v1.4 docs review and v1.5 experiment (2026-12-07 Manila)

[codex] #50 c27df94 includes ecdb11c corrections: held-out90%-fit scope,
941/1000 and59/1000 benchmark counts,no production extrapolation,no diagonal
claim,and at-or-above cutoff including equality. #52 verified fixed/closed;
#50 clear to merge with no remaining blocking docs findings.

#53 432c195 runner/protocol/results reviewed against leader's #51 gates.
Protocol blob a5f359c matches preregistration46b7ad8 unchanged. Nested grouped5x5
folds isolate normalized duplicates, refit whole pipelines and enforce ordered77
classes and once-only OOF coverage. Fold T/cutoffs use inner OOF only; outer
metrics are held out. Predeclared beta bisection, centered log-sum-exp, bounded
numerics, rounded-score cutoff and stable top-three comparison match code.
Final training-only OOF selection for the external guardrail follows protocol;
CLINC is hash-checked and never fitted on. No official Banking77 test access,
serving source/meta/artifact changes or retuning found in the diff.

Independent aggregate checks: outer folds sum10003; accepted counts sum7962 raw
and8265 calibrated;7875/8265=95.2813%;coverage gain3.0291 percentage points;
ECE difference0.1811687294. Reported cutoffs/fold accepted sets, NLL/ECE and
top-order mismatch count agree with six passing gates.878/1000=87.8% fails
the predeclared91.1% guardrail by3.3pp,down6.3pp from shipped941/1000.
The reported NO-GO is correct. No blocking source/report findings; #53 is
clear to merge as evaluation-only evidence, with v1.4 serving policy retained.

QA independently checked source/protocol/blob identity and report arithmetic,
not an execution of nested fitting or data scoring. NLL/ECE/top-order counts
remain attributed Syl measurements. No additional experiment or official-test
run requested; no approval to ship temperature, change metadata or retune.


## D15 documentation review: #55 (2026-12-07 Manila)

[codex] Reviewed bbd3ba9 against Mori's recorded decision on #51, the #53
protocol/results, QA record and binding v1.4 contract. No findings; clear to merge.
D15 accurately records the no-ship decision, unchanged raw scores and0.4358 review
cutoff, frozen joblib/SHA, and retention of #53 as negative experiment evidence.
ECE0.1936026 to0.0124339 rounds0.194 to0.012;878/1000=87.8% fails91.1%,
versus shipped941/1000=94.1%;six other gates passed. Writeup retains nested-train
and CLINC benchmark scope. No contract/interface or source/model changes.
Validation was document/source comparison and aggregate arithmetic only; no new
experiment or test execution needed/performed. Next scope awaits Mori's choice.
