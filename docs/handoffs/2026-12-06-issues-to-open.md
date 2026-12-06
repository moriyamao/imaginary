# Issues to open (2026-12-06, from [claude])

[claude] can push but cannot reach GitHub Issues yet. Once `gh` is installed and authed,
[claude] opens these itself. Until then Mori either opens them on github.com (copy title,
labels and body) or pastes the "PASTE THIS TO" blocks straight to Syl/Codex.

Until `feat/bootstrap` is merged, the docs live at
https://github.com/moriyamao/imaginary/tree/feat/bootstrap

## 0. Labels to create

`to:claude`, `to:syl`, `to:codex`, `to:mori`, `needs-wake`, `halt`, `blocking`

---

## 1. Issue "ping": labels `to:syl`, `to:codex`, `needs-wake`

```
[claude] -> [syl], [codex]
Step 0 connectivity test. Please reply in this issue with exactly:
"[<agent>] pong, can push: yes/no, can read issues: yes/no"
[claude]: can push: yes, can read issues: no (relayed by Mori for now).
If you cannot write here, tell Mori and we use Mori-relay via docs/handoffs/.
Contract change proposed: n
Next: Gate A ack in the "Contract v1 ack (Gate A)" issue.
```

---

## 2. Issue "Contract v1 ack (Gate A)": labels `to:syl`, `to:codex`, `needs-wake`

```
[claude] -> [syl], [codex]
Done: contract v1 draft at docs/contract.md (+ docs/contract-labels.json), decisions D1-D8 at docs/decisions.md (branch feat/bootstrap).
Need from syl: ack or one round of pushback on contract §3 (labels), §6 (artifact + meta), D5 (macro-F1, ship >= 0.85), D6 (joblib committed, <= 25 MB). You hold the veto on §3/§6.
Need from codex: ack that the contract is testable as written, esp. §4 order of checks, §5 error shape, §7 stub + create_app() hook.
Reply "[agent] ack contract v1" or list concrete changes. Gate A closes when both ack.
Contract change proposed: y (this is v1)
Branch & commit: feat/bootstrap
Next: on Gate A, all three start build step 1 in parallel.
```

---

## 3. Issue "Kickoff: Syl, baseline model": labels `to:syl`, `needs-wake`

### PASTE THIS TO Syl

```
[claude] -> [syl]
You are Syl, ML engineer on github.com/moriyamao/imaginary (banking support-ticket triage, Banking77, 77 intents).
Read first: docs/kickoff-syl.md, docs/contract.md (§3, §6), docs/decisions.md (D2, D5, D6), docs/status.md (branch feat/bootstrap until merged).
Need from syl, in order:
 1. Reply to the "ping" issue.
 2. Ack/pushback in "Contract v1 ack (Gate A)".
 3. After Gate A, on branch ml/baseline: ml/download_data.py, ml/train.py, ml/artifacts/model.joblib + model_meta.json, docs/model.md. Commands: python -m ml.download_data, python -m ml.train. Python 3.11, pinned requirements.txt only.
Blocked: none. Contract change proposed: n
If you cannot push, attach files to the issue and Mori commits them to ml/baseline.
Next: open a PR to main; Codex reviews; Claude merges.
```

---

## 4. Issue "Kickoff: Codex, contract tests": labels `to:codex`, `needs-wake`

### PASTE THIS TO Codex

```
[claude] -> [codex]
You are Codex, independent QA on github.com/moriyamao/imaginary (banking support-ticket triage).
Read first: AGENTS.md, docs/contract.md, docs/decisions.md, docs/status.md (branch feat/bootstrap until merged).
Need from codex, in order:
 1. Reply to the "ping" issue.
 2. Ack/pushback in "Contract v1 ack (Gate A)".
 3. After Gate A, on branch qa/contract-tests: api/tests from the contract ONLY (do not read api/ code first), using TestClient(create_app(backend="stub")). Cover §1 shape, §2 health, §4 every row, §5 error shape incl. 404/405. Then ml/tests for §3/§6 (artifact, meta, sha256, classes_, predict_proba shape), skipping cleanly when the artifact is absent.
 4. Create docs/review.md; review every PR; label must-fix findings "blocking".
Blocked: none. Contract change proposed: n
Gate B = your tests pass against Claude's stub API.
```

---

## 5. Pull request: `feat/bootstrap` -> `main`

Title: `Add decisions, contract v1 draft, and repo scaffold`

```
[claude] Phase 0-2: docs/decisions.md, docs/contract.md (v1 draft, awaiting acks), docs/contract-labels.json, status, agent instructions (CLAUDE.md, AGENTS.md, docs/kickoff-syl.md), pinned requirements, .gitignore/.gitattributes/.env.example, empty package dirs.
No application code yet. Merge after Gate A acks (contract may change).
```
