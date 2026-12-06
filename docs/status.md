# Status

Append-only log at the bottom; the four sections are the current picture. Tag: `[owner] date`.

## Connectivity (Step 0)

| Agent | Can push | Can read issues | Can write issues | Mode | Checked |
|---|---|---|---|---|---|
| [claude] | yes (git over HTTPS, pushed `main`) | **no** | **no** | Mori-relay via `docs/handoffs/` until `gh` is installed + authed | 2026-12-06 |
| [syl] | pending | pending | pending | pending "ping" reply | |
| [codex] | pending | pending | pending | pending "ping" reply | |

## Done
- [claude] 2026-12-06: repo initialised; push verified.
- [claude] 2026-12-06: Phase 0 decisions (`docs/decisions.md`), contract v1 draft (`docs/contract.md`), Phase 2 scaffold on `feat/bootstrap`.

## In progress
- [claude] 2026-12-06: getting issue access (needs Mori: install + auth `gh`, see handoffs).

## Blocked
- [claude] 2026-12-06: cannot open issues (ping, Gate A, kickoffs). Drafts ready in `docs/handoffs/2026-12-06-issues-to-open.md`. Needs Mori.
- Gate A (contract v1 acks from [syl], [codex]) waits on the above.

## Next
- [syl]: reply to ping; ack contract §3/§6 + D5/D6; then download/train/export + model card.
- [codex]: reply to ping; ack contract; write API tests from contract against the stub.
- [claude]: build API on the stub (contract §7) on `feat/api-stub`; then web UI.

## Log
- 2026-12-06 [claude] -> all: Step 0 run. Claude push yes, issues no. Phase 0/1/2 drafted on `feat/bootstrap`. Kickoff texts in `docs/handoffs/`.
