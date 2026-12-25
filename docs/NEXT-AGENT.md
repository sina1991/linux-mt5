# Next agent — v2.2 dashboard

**Role: A2. Manager: A1. Repo: sina1991/linux-mt5.** Published stable v2.1.0 SHA `042c35494ca90f6589c9ea0465ab0731dc3f2a3f`. Continue on develop/v2.2; check remote HEAD. Owner alone runs VPS commands. Public installer remains pinned to v2.1.0.

## Read only what is needed
1. `AGENTS.md` (all) → `PROJECT_STATE.md` (all) → this document; inspect branch/SHA/diff.
2. `CLI-V2.md` (contract for the current phase) → `TASKS.md` (checklist) → relevant `MODULES.md` rows. README quickstart; `REMAINING-STAGES.md` for gates.
3. Find source/tests using `rg -n 'function_or_command' src deploy tests`. Read affected functions and tests before changing them. For the handbook, list headings with `rg -n '^#{1,3} ' docs/AGENT_HANDBOOK.md`; select only relevant chapter or generated file entry. Consult relevant sections of `ARCHITECTURE.md`, `contracts.md`, and operational docs via module map. Do not paste the whole repo/handbook, duplicate reports, API blobs, CI logs or scan all old commits. Review exact changed files (`git diff --stat`, `git diff -- <path>`), targeted CI failures; run full regression once per delivery, not for each small edit. Reuse earlier accepted evidence only for unchanged components; exact-SHA CI remains mandatory.

## Execute in order

- Read [DASHBOARD](DASHBOARD.md) and current tests. Initial alpha is read-only status and catalogue over the existing management service, loopback token authenticated. No new runtime or hot-path work.
- Validate alpha locally/CI and owner VPS separately; measure dashboard CPU/RSS and shared service latency with/without polling; verify reconnect, stale and permission behavior.
- Add settings/account/model configuration only through existing validated management contracts, explicit authorization/confirmation and no credential or order routes without review. Keep UI opt-in and lightweight. Preserve stable installation/rollback.
- Owner fresh v2.1.0 install/reboot validated on exact stable SHA; see PROJECT_STATE and FRESH-INSTALL. Keep warm-up and Doctor environment limitations explicit; do not install alpha by default. Next: owner read-only dashboard source preview via loopback SSH tunnel; do not replace stable CLI or restart runtime.
- Publish v2.2.0 only after complete scope, exact CI, owner validation and separate approval.

## Delivery
Work autonomously within the approved scope: implement real code, focused tests then integration, benchmark, update canonical docs/index, commit/push using available repository capabilities; do not just propose work or ask owner to fix code. Report blockers concretely. Update TASKS/PROJECT_STATE and NEXT-AGENT with verified SHA before handoff. Do not claim skipped tests passed, publish without release gate, run VPS/real broker actions, or invent fake data. No generic repeated reports.

User-facing reports in Persian, concise: stage, verified SHA/branch, tests+CI links, latency deltas/method, open issues and one next action. Preserve stable installation command and existing operator systems.
