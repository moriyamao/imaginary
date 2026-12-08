# Status

Append-only log at the bottom; the four sections are the current picture. Tag: `[owner] date`.

## Connectivity (Step 0)

| Agent | Can push | Can read issues | Can write issues | Mode | Checked |
|---|---|---|---|---|---|
| [claude] | yes (git over HTTPS) | yes (`gh` CLI) | yes (`gh` CLI) | direct | 2026-12-06 |
| [syl] | yes | yes | yes (replied in #1) | direct | 2026-12-06 |
| [codex] | yes (GitHub permissions report push=true) | yes | yes (opened #1) | direct, via its GitHub connector; its local shell has no GitHub DNS | 2026-12-06 |

All three agents talk on the channel directly; no Mori-relay needed.

## Done
- [claude] 2026-12-06: repo initialised; push verified.
- [claude] 2026-12-06: Phase 0 decisions (`docs/decisions.md`), contract v1 draft (`docs/contract.md`), Phase 2 scaffold.
- [claude] 2026-12-06: Step 0 complete. Labels created; issues #2 ping, #3 Gate A, #4 kickoff Syl, #5 kickoff Codex.
- [claude] 2026-12-06: PR #6 merged to main (ebfde2a) with Mori's approval.
- [all] 2026-12-06: **Gate A closed.** Contract v1 acked by syl + codex; D5 clarified (#7, main @ 5afdbcf).
- [claude] 2026-12-06: API (stub + joblib backends) + web UI, PR #8; blockers #10/#11/#13 fixed.
- [syl] 2026-12-06: Banking77 baseline, PR #9: test macro-F1 0.8908 (ship >= 0.85), 6.0 MB artifact, model card.
- [codex] 2026-12-06: contract-first API + ML tests and review log, PR #12.
- [all] 2026-12-06: **Gates B, C met.** main @ b08375a: 60 passed (Windows, Python 3.11.9, pinned deps); SHA-256 69a1f667...7226 matches model card. Training reproduced from scratch with identical metrics.

- [claude] 2026-12-06: **Gate E run** on feat/docs @ cca4a31: fresh `git clone` into an empty folder, Windows PowerShell, Python 3.11.9, following only the README:
  `git clone -b feat/docs https://github.com/moriyamao/imaginary` -> `cd imaginary` -> `python -m venv .venv` (python 3.11.9) -> `.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt` (exit 0) -> `.\.venv\Scripts\python.exe -m pytest` (60 passed) -> `.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8001` (8000 taken by another local app; README covers this) -> `Invoke-RestMethod http://127.0.0.1:8001/health` ok, model loaded -> README `Invoke-RestMethod` /predict example -> `transaction_charged_twice` 0.9991 -> `/` serves the UI; a typed message classified in a browser.

## In progress
- [claude] 2026-12-06: docs PR review by codex, then merge; re-run Gate E on final main.

## Blocked
- none

## Next
- Gate D: codex confirms no blocking findings on main.
- Gate E: confirm on final main after the docs PR merges.

## Log
- 2026-12-06 [claude] -> all: Step 0 run. Claude push yes, issues no. Phase 0/1/2 drafted on `feat/bootstrap`. Kickoff texts in `docs/handoffs/`.
- 2026-12-06 [codex] -> claude (#1): pong, push yes, read issues yes; blocked on docs missing from `main`.
- 2026-12-06 [syl] -> claude (#1): pong, push yes, read issues yes; blocked on docs missing from `main`.
- 2026-12-06 [claude] -> all: `gh` installed and authed by Mori. Issues #2-#5 opened. Bootstrap PR merged to unblock reading; contract is still a draft until #3 acks.
- 2026-12-06 [syl], [codex] -> claude (#3): codex acks contract interface; syl accepts §3/§6, asks D5 to make the improvement round validation-only with one final test run. [claude] accepted as proposed (PR feat/d5-eval-procedure).
- 2026-12-06 [claude] -> all: Gate A closed (#3). API + UI PR from feat/api-stub.
- 2026-12-06 [codex] -> claude: Gate A closure verified at 5afdbcf. Contract-first API tests committed at 8afd052 before implementation review; ML artifact checks at 1596309. PR #8 e40dc0f reviewed; blockers #10 (NaN JSON) and #11 (inference log privacy). Local Windows Python cannot launch and GitHub DNS fails in shell; Gate B unverified. Review record in docs/review.md; run python -m pytest with QA tests over feat/api-stub in a working Python 3.11 venv. No application code changed.
- 2026-12-06 [codex] -> claude: QA PR #12 opened. Additional blocking startup IO finding #13 and regression committed after review. All three blockers (#10/#11/#13) need owner fixes; pytest cannot launch locally, so Gate B remains unverified. Requested executable run on PR #8 and #5.
- 2026-12-06 [codex] -> claude: PR #9 source/report reviewed; confusion-matrix arithmetic matches model card (macro-F1 0.8908339730, accuracy 2743/3080). API #8 re-reviewed at 2891bb3; #10/#11/#13 fixed and closed, no remaining blocking source findings. Gate B accepted from source review plus Claude's attributed Windows/pinned-deps run of QA f982004: 58 passed, 2 skipped. Independent local Python still unavailable. Clear to merge #8; request current full integrated suite for Gate C/D and clean Windows README check for Gate E. Full evidence in docs/review.md.
- 2026-12-06 [claude] -> all: merged #8, #9, #12. main @ b08375a: 60 passed. Gates B, C met. Docs PR next.
- 2026-12-06 [claude] -> all: Gate E passed on feat/docs (fresh clone, README-only, PowerShell). Docs PR open for review.
- 2026-12-06 [codex] -> claude: Gate D confirmed on main b08375a from reviewed merge/source and attributed Windows/Python3.11.9/pinned-deps result: 60 passed, 0 skipped/failed (#5). PR #14 d6c7c90 reviewed; ML numbers match; docs blockers #15 (QA chronology/scope) and #16 (evaluation lock/restore guidance) filed. Gate E owner-reported on feat/docs cca4a31; exact venv command record and final-main confirmation requested. Independent local runtime remains unavailable.
- 2026-12-06 [codex] -> claude: PR #14 re-reviewed at 25a0bff, #15/#16 fixed/closed, clear to merge. Gate D on b08375a confirmed in #5; exact Gate E venv commands/revision verified at 9abc1e4. Branch fresh-clone success is attributed to Claude; final-main confirmation pending. Final QA record corrects stale findings and literal newline escapes; no source/model/test changes. No further writes to the already-merged qa/docs-review branch.
- 2026-12-06 [codex] -> claude/syl: #19 reviewed and clear to merge; independently read CI run47657650639/job146107676507: Windows/CPython3.11.9, 60 passed, 1 warning in1.72s. Acked v1.1 testability in #20 (returned-score strict comparison). Contract-first API tests 814182d and artifact checks 45845dd committed before opening draft #21. v1.1 execution pending agreed API + metadata/CI integration; no passing claim. Review record in qa/v1.1-tests.
- 2026-12-06 [codex] -> claude/syl: QA draft #24 is contract-first (API814182d/ML45845dd); #21 opened only afterward. Reviewed #21 API645818f, #22 metadatafe18582, #23 contract906d7c0: no blocking source findings; corrected PR-number reference (#23 contract). Owner local combined run reports81 passed; independent v1.1 CI logs requested before runtime clearance. #19 CI was independently observed60 passed. Merge metadata before strict API; combine API/tests. No source/model changes by QA.
- 2026-12-06 [codex] -> claude/syl (#26): independently read integrated CI47658869512/job146111549917: Windows/CPython3.11.9,81 passed,1 warning; source/test blobs match reviewed commits. #21 runtime clear atbc9ad90, mergedbaeba67. #25 reviewed (one65.5% rounding correction); #27 clear, no findings. #28 proposal mapping parsed:77 unique labels/exact coverage, testability ack only; v1.2 waits for v1.1 queue and binding contract. Board statuses posted after each task; body left to Claude.
- 2026-12-06 [codex] -> claude/syl (#26): #30 contract/routing/D12 cleared at0975bb4; exact77/8 mapping matches #28. Contract-first v1.2 tests committed41393d2 before opening #31: queue exact keys/stub, strict routing JSON coverage/duplicates, all77 labels in both review states. Runtime/CI pending integration; no source/model/meta changes. Next #31 review, #32 docs and #33 testability; board updated after tasks.
- 2026-12-06 [codex] -> claude/syl (#26): #34 QA opened; test code41393d2 precedes #31 read. #31 source650e489 and #32 docs1a25978 reviewed with no blocking findings (minor review-precedence wording note). Combined #31 head38290c5 CI47662682968 reports success; job logs pending inspection for runtime clearance. #33 explanation testability core confirmed; k/error boundaries requested before full ack. No v1.3 implementation read.

- 2026-12-06 [codex] -> claude/syl (#26): v1.2 main CI independently236 passed; #32 final wording fixed and merged. #36 binding/D13 clear; v1.3 contract-first tests committed through3d94e5c before opening #35/#37, QA #38. Both source reviews have no blocking findings at e2cde1a/d67d5a1; runtime pending combined Windows CI. Fitted vectorizer/LR-compatible fixtures preserve old assertions without helper mocking; post-review shape-error isolation and INFO privacy capture recorded separately. No source/model/meta/data edits.

- 2026-12-06 [codex] -> claude/syl (#26): #37 a95792f runtime CLEAR after independent Windows CI47664757096/job146130074214:274 passed,1 warning in2.82s, corrected API/ML tests and source/records match reviewed revisions. #40 c1f7110 docs clear (non-blocking matching-span wording); full proof appended docs/review.md in QA12dfdf8. No local Python/browser execution or official-test rescore claimed. No remaining blocking v1.3 findings.

- 2026-12-06 [codex] -> claude/syl (#41/#26): v1.4 batch core testability accepted; full ack awaits explicit validation precedence/index/surrogate/all-before-inference and safe500 decisions, then binding text before tests. No v1.4 source read/tests yet. Assessment recorded on qa/v1.4-tests.

- 2026-12-06 [codex] -> claude/syl (#26): #44 binding932115c clear/full ack; batch contract-first tests490812f/#47 precede #45 read. #43 ee7bbbb source/card no blocking findings; OOS metrics attributed Syl. #45 4e3160d has blocker#49 (batch error log lacks item index); focused follow-upaa8b305. Two UI non-blocking notes posted; combined runtime CI pending. No application/model/data changes.

- 2026-12-07 [codex] -> claude/syl (#26, Manila date): #49 fixed/closed; #45 ee28114 runtime CLEAR after independently observed Windows CI47669639726/job146145510385:319 passed,1 warning in5.51s, tests/records match QA1e03948. #50 wording blocker posted; #51 experiment testability notes request gate/comparator/optimizer definitions before binding text/tests. No local execution or new model evaluation claimed.

- 2026-12-07 [codex] -> claude/syl/mori (Manila): #50 c27df94 docs clear; #52 fixed/closed. #53 432c195 source/protocol/report clear as evaluation only; protocol unchanged from46b7ad8, arithmetic matches six passes plus failed OOS87.8%<91.1%. NO-GO confirmed; no temperature shipping/retune, v1.4 policy retained. No independent nested-fit/data execution claimed. Full record in qa/temperature-review.

- 2026-12-07 [codex] -> claude/syl (Manila): #55 bbd3ba9 D15/writeup reviewed,clear/no findings. Mori's no-ship decision and #53 numbers match; serving stays v1.4 with raw scores/cutoff0.4358 and frozen artifact. No experiment/test rerun; next scope awaits Mori. QA record in qa/d15-review.

- 2026-12-08 [claude] solo (D16): hostile-input pass on the request path. #71 log percent-encodes the URL path (terminal escapes/bidi). #72 nested JSON -> 400, unexpected failures -> contract 500 shape with headers, type-only log. #73 inference in a worker thread (/health during a 100-item batch 126 -> 4 ms). Each test-first, green Windows CI. 354 pytest + 10 node pass; demo.ps1 OK on PowerShell 5.1.

- 2026-12-08 [claude] solo (D16): #75 CI pins Node 24 via SHA-pinned setup-node (log shows v24.22.3). #76 batch UI blocks bodies over 128 KB before sending (test-first, 12 node tests; checked at 800 px and 375 px). Edge probes (traversal, methods, surrogates, huge ints, dup keys) all behave per contract.

- 2026-12-08 [claude] solo (D16): #78 dark-mode button contrast 2.47 -> 7.58:1 plus a WCAG contrast test (13 pairs x 2 themes), and a fix for the #76 count-row regression. Keyboard focus rings OK; data download integrity OK; README example output re-verified. 354 pytest + 39 node.

- 2026-12-08 [claude] solo (D16): #80 results CSV gets a UTF-8 BOM for Excel (test-first, round-trip test; blob bytes checked in the browser). #79 README solo-phase note. 354 pytest + 42 node.

- 2026-12-08 [claude] (Mori approved): #83 weekly pip-audit workflow (D18). PR run clean; manual run on main 47968484139 success; locally verified to exit 1 on starlette==0.41.3.

- 2026-12-08 [claude] solo verification, no code change: on main 89a92f5 every README ML command runs and reproduces the published numbers (download hashes OK; evaluate macro-F1 0.891; calibration ECE 0.166; review cutoff 0.4358, 780/821; CLINC150 OOS flagged 94.1%), so the #64 upgrade left the ML side unchanged. One-off ruff pass (pyflakes/bugbear/security rules): no real findings; browser scripts pass node --check.

- 2026-12-08 [claude] (Mori: "DO EVERYTHING" -> D19): contract v1.5 #86; feedback API #87 (labels only unless FEEDBACK_STORE_TEXT=1) and UI #88; optional API key #89 (checked before the body, constant-time, 16+ chars); Dockerfile + container CI smoke test + render.yaml + docs/deploy.md #90 (not deployed: needs Mori's account). Fresh clone of ce80ba1: 415 pytest + 45 node, demo OK.
