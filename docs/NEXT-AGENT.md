# Next agent — v2.2 dashboard

**Role: A2. Manager: A1. Repo: sina1991/linux-mt5.** Published stable v2.1.0 SHA `042c35494ca90f6589c9ea0465ab0731dc3f2a3f`. Continue on develop/v2.2; check remote HEAD. Owner alone runs VPS commands. Public installer remains pinned to v2.1.0.

## Read only what is needed
1. `AGENTS.md` (all) → `PROJECT_STATE.md` (all) → this document; inspect branch/SHA/diff.
2. `CLI-V2.md` (contract for the current phase) → `TASKS.md` (checklist) → relevant `MODULES.md` rows. README quickstart; `REMAINING-STAGES.md` for gates.
3. Find source/tests using `rg -n 'function_or_command' src deploy tests`. Read affected functions and tests before changing them. For the handbook, list headings with `rg -n '^#{1,3} ' docs/AGENT_HANDBOOK.md`; select only relevant chapter or generated file entry. Consult relevant sections of `ARCHITECTURE.md`, `contracts.md`, and operational docs via module map. Do not paste the whole repo/handbook, duplicate reports, API blobs, CI logs or scan all old commits. Review exact changed files (`git diff --stat`, `git diff -- <path>`), targeted CI failures; run full regression once per delivery, not for each small edit. Reuse earlier accepted evidence only for unchanged components; exact-SHA CI remains mandatory.

## Execute in order

- Mission 01 stages 1–4: V39 design, owner accepted source preview.
- Mission 02 stages 5–9: independent role-free catalogue and saved account slots implemented; read [DASHBOARD](DASHBOARD.md) for precise contracts, owner opt-in and safe migration. Owner provided exact a2 plan and requested Mission 03; a2 runtime CRUD acceptance still open. Internal account data is an opening balance, not a trading ledger. Slot lock is configuration only; existing host bindings remain independent, no implicit reassignment.
- Mission 03 stages 10–15: saved active phase and planning-chain contract, guarded cross-profile continuation, private settlement verifier/publisher, UI/CLI and scoped audit. See [Dashboard](DASHBOARD.md). No operational publisher wired to existing broker engine, no order authorization. Owner explicitly approved Mission 04. Exact a3 CI passed; owner VPS acceptance pending.
- Mission 04 (16–25), a4 **partial**, see [PROFILE-EXECUTION](PROFILE-EXECUTION.md). Local-only execution is now connected to the existing Chain/Coordinator and private phase publisher, with owner runtime fence, durable receipts, verified pass and manual failed-pair resolution. Current external/mixed routes remain blocked. a5 adds independent concurrent profile fences, maintenance lock exclusion and read-only route/host binding/credential readiness. Next: finish operational external account binding and durable ownership between pairs, trusted credential-backed broker publisher integration (existing phase_progress verifier), mixed/local contract policy, persistent runtime supervision and explicit controls. Do not loosen the RC9.1 order or time gates; separate owner authorization and connected verification required. Keep local-only route explicitly distinct, do not mislabel it as broker execution. Finish Mission 04 before Mission 05.

## Delivery
Work autonomously within the approved scope: implement real code, focused tests then integration, benchmark, update canonical docs/index, commit/push using available repository capabilities; do not just propose work or ask owner to fix code. Report blockers concretely. Update TASKS/PROJECT_STATE and NEXT-AGENT with verified SHA before handoff. Do not claim skipped tests passed, publish without release gate, run VPS/real broker actions, or invent fake data. No generic repeated reports.

User-facing reports in Persian, concise: stage, verified SHA/branch, tests+CI links, latency deltas/method, open issues and one next action. Preserve stable installation command and existing operator systems.
