# Next agent — v2.2 dashboard

**Role: A2. Manager: A1. Repo: sina1991/linux-mt5.** Published stable v2.1.0 SHA `042c35494ca90f6589c9ea0465ab0731dc3f2a3f`. Continue on develop/v2.2; check remote HEAD. Owner alone runs VPS commands. Public installer remains pinned to v2.1.0.

## Read only what is needed
1. `AGENTS.md` (all) → `PROJECT_STATE.md` (all) → this document; inspect branch/SHA/diff.
2. `CLI-V2.md` (contract for the current phase) → `TASKS.md` (checklist) → relevant `MODULES.md` rows. README quickstart; `REMAINING-STAGES.md` for gates.
3. Find source/tests using `rg -n 'function_or_command' src deploy tests`. Read affected functions and tests before changing them. For the handbook, list headings with `rg -n '^#{1,3} ' docs/AGENT_HANDBOOK.md`; select only relevant chapter or generated file entry. Consult relevant sections of `ARCHITECTURE.md`, `contracts.md`, and operational docs via module map. Do not paste the whole repo/handbook, duplicate reports, API blobs, CI logs or scan all old commits. Review exact changed files (`git diff --stat`, `git diff -- <path>`), targeted CI failures; run full regression once per delivery, not for each small edit. Reuse earlier accepted evidence only for unchanged components; exact-SHA CI remains mandatory.

## Execute in order

- Mission 01 stages 1–4: V39 design integrated with read-only services. Owner visual/VPS acceptance pending; use exact source preview and SSH tunnel in [DASHBOARD](DASHBOARD.md), without replacing stable CLI or restarting runtime. Stop at this boundary until owner approves mission 02.
- Mission 02 stages 5–9: independent account catalogue with no role field, common add/edit/remove, internal account creation under `mt5-linux`, guarded assignment of account IDs to profile/phase PROP/PERSONAL slots, lock/unlock, conflict prevention and safe migration of existing host role/credential bindings. Do not invent broker state or execution rights. Review the current adapters and operational policies before changing them.
- Following missions: two profiles only (profile Blue / profile Yellow), exactly one active phase per profile, manual phase selection, validated advancement and explicit safe cross-profile continuation. Full Automatic only. Other execution modes inactive. Complete management, performance, safety and deployment gates; owner authorizes any connected execution separately. Preserve prior versions and publish v2.2.0 only after complete acceptance.

## Delivery
Work autonomously within the approved scope: implement real code, focused tests then integration, benchmark, update canonical docs/index, commit/push using available repository capabilities; do not just propose work or ask owner to fix code. Report blockers concretely. Update TASKS/PROJECT_STATE and NEXT-AGENT with verified SHA before handoff. Do not claim skipped tests passed, publish without release gate, run VPS/real broker actions, or invent fake data. No generic repeated reports.

User-facing reports in Persian, concise: stage, verified SHA/branch, tests+CI links, latency deltas/method, open issues and one next action. Preserve stable installation command and existing operator systems.
