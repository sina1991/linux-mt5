# Next agent — v2.2 dashboard

Owner verified both inventories empty and both receipts stopped at 02:43:59 UTC in step 2.5. No deployment or maintenance evidence yet. Never replay stop. Owner approved stages 3 and 4. Owner verified staged at 02:48:24 UTC; journal 1/9. Step 3.2 blocked in backup preflight with BACKUP_SYMLINK_REJECTED at 02:51:23 UTC, before any evidence or advance. Owner confirmed the single rejection is linux-mt5-dashboard.socket, trusted same-base target. Review exact new candidate CI and get owner approval before staged-only supersession; do not retry old SHA or remove links. Never issue a parallel Coordinator command. Capture fresh independent broker observations at 3.2. Keep the candidate pinned to c46dd87. No new VPS result is implied by the test suite. [راهنمای آزمون VPS](VPS-STEP-CHECKS.md)

Cold MT5 startup now records the process only after one terminal from the new Windows job remains stable. Existing, ambiguous and unrelated processes require review. VPS reboot acceptance is pending.

Guarded terminal release and start are available through the runtime CLI and local management dashboard. See [Dashboard](DASHBOARD.md). VPS acceptance pending.

Shared Login 42 · Fresh interactive installs use one mt5-linux identity selected by the root-owned /etc/30na-mt5-linux marker. Existing hosts retain linux-mt5. Both verified live balances are required. VPS acceptance pending.

**VPS acceptance:** Owner reported first-run fresh-install PASS for `9a39757` and post-reboot PASS for both accounts. Boot-time observer retries and independent clock evidence remain open. See [verification evidence](FRESH-FINAL-VERIFICATION.md).

Same-SHA fresh installer recovery: encrypted-only prepared checkpoint, runtime-ready and accounts-ready checkpoints, retained payload/adapter checks and exact saved binding validation; completed hosts remain rejected. Owner recovered 146e498 with 0b1c8eb helper and post-reboot PASS (PROP restarts=1, PERSONAL=2); no orders, clock evidence and full VPS gates pending. New resume path requires live acceptance.

Fresh account activation: owner rebuild of 146e498 reached 85% then TERMINAL_BUSY; PROP later verified/owned, PERSONAL inactive. Bounded retries for the two idempotent startup-policy flags on explicit lock rejection and status reads only; known-SHA final verification recovery extended. Fresh-install/reboot proof for this revision pending.

Fresh installer progress: public package/download output and milestone percentages stream to the terminal and root-only log; account diagnostics remain private, blank Nano forms and verified per-account balance are preserved. Fresh install of this revision and reboot acceptance remain owner tests.

[Fresh final verification recovery](FRESH-FINAL-VERIFICATION.md) — Owner observed TERMINAL_BUSY at final verification of 82dd673 on 26 Dec 2026; both accounts subsequently authenticated and empty via the live observer. Verified-only recovery and bounded busy retry added. Owner verified recovery completion and post-reboot account readiness on 82dd673 (26 Dec 2026 UTC); observer auto-restarts PROP=2/PERSONAL=1. Remaining VPS gates pending.

**2.3.0a1 · develop/v2.3** — [30nA shared login](SHARED-LOGIN.md) adds optional owner-only read access via a systemd socket. Local access remains independent. VPS acceptance pending. Release information below applies to 2.2.0.

[v2.2.0 software distribution](RELEASE-2.2.md) · VPS acceptance pending. Public main remains on v2.1.0. Use the tagged installer for this version.

[Mission 03 · owner VPS acceptance](VPS-ACCEPTANCE.md) — Pending host evidence. Candidate installer accepts verified registered MT5 modes 0–2. The audit adapter routes M1 and clock reads to the worker. Dashboard Positions & Orders uses authenticated host snapshots on demand. Coordinated deployment checks packaged web assets.

**Role: A2. Manager: A1. Repo: sina1991/linux-mt5.** Published stable v2.1.0 SHA `042c35494ca90f6589c9ea0465ab0731dc3f2a3f`. Continue on develop/v2.2; check remote HEAD. Owner alone runs VPS commands. Public installer remains pinned to v2.1.0.

## Read only what is needed
1. `AGENTS.md` (all) → `PROJECT_STATE.md` (all) → this document; inspect branch/SHA/diff.
2. `CLI-V2.md` (contract for the current phase) → `TASKS.md` (checklist) → relevant `MODULES.md` rows. README quickstart; `REMAINING-STAGES.md` for gates.
3. Find source/tests using `rg -n 'function_or_command' src deploy tests`. Read affected functions and tests before changing them. For the handbook, list headings with `rg -n '^#{1,3} ' docs/AGENT_HANDBOOK.md`; select only relevant chapter or generated file entry. Consult relevant sections of `ARCHITECTURE.md`, `contracts.md`, and operational docs via module map. Do not paste the whole repo/handbook, duplicate reports, API blobs, CI logs or scan all old commits. Review exact changed files (`git diff --stat`, `git diff -- <path>`), targeted CI failures; run full regression once per delivery, not for each small edit. Reuse earlier accepted evidence only for unchanged components; exact-SHA CI remains mandatory.

## Execute in order

**Current handoff after Mission 02**. For strategies use [ADD-STRATEGY](ADD-STRATEGY.md) directly. For accounts use the opening section of [PROFILE-EXECUTION](PROFILE-EXECUTION.md). Four routes, mixed recovery and per-account profile permissions supersede the earlier limitations below. Owner deployment, connected health, clock evidence and physical recovery acceptance remain open. No agent order authorization.

- Mission 01 stages 1–4: V39 design, owner accepted source preview.
- Mission 02 stages 5–9: independent role-free catalogue and saved account slots implemented; read [DASHBOARD](DASHBOARD.md) for precise contracts, owner opt-in and safe migration. Owner provided exact a2 plan and requested Mission 03; a2 runtime CRUD acceptance still open. Internal account data is an opening balance, not a trading ledger. Slot lock is configuration only; existing host bindings remain independent, no implicit reassignment.
- Mission 03 stages 10–15: saved active phase and planning-chain contract, guarded cross-profile continuation, private settlement verifier/publisher, UI/CLI and scoped audit. See [Dashboard](DASHBOARD.md). No operational publisher wired to existing broker engine, no order authorization. Owner explicitly approved Mission 04. Exact a3 CI passed; owner VPS acceptance pending.
- Mission 04 (16–25), a4 **partial**, see [PROFILE-EXECUTION](PROFILE-EXECUTION.md). Local-only execution is now connected to the existing Chain/Coordinator and private phase publisher, with owner runtime fence, durable receipts, verified pass and manual failed-pair resolution. Current external/mixed routes remain blocked. a5 adds independent concurrent profile fences, maintenance lock exclusion and read-only route/host binding/credential readiness. a7 adds owner pause and supervisor loss entry gating, with pending-pair drain and read-only intent. a8 adds explicitly requested transient systemd supervision, one-shot launch claim, authenticated dashboard pause and read-only observed external binding readiness. a9 adds root-armed local Start/Resume with durable one-shot revision and on-demand pinned-record external exposure preflight. a10 adds private broker-only pinned execution, durable ownership between pairs, exact receipt proof and private publication acknowledgment. Remaining after broker integration: verify credential services under separately approved policy, resolve failed/rejected/partial broker runs without unsafe replay or false pass, mixed/local contract policy, connected transient supervisor acceptance and external/mixed execution controls. Do not loosen the RC9.1 order or time gates; separate owner authorization and connected verification required. Keep local-only route explicitly distinct, do not mislabel it as broker execution. Owner explicitly reordered Mission 05 ahead of completing Mission 04. Mission 05 a6 adds monitoring and staged recovery; see [MONITORING](MONITORING.md). Mission 04 resumed at a7; do not imply external execution is complete.

## Delivery
Work autonomously within the approved scope: implement real code, focused tests then integration, benchmark, update canonical docs/index, commit/push using available repository capabilities; do not just propose work or ask owner to fix code. Report blockers concretely. Update TASKS/PROJECT_STATE and NEXT-AGENT with verified SHA before handoff. Do not claim skipped tests passed, publish without release gate, run VPS/real broker actions, or invent fake data. No generic repeated reports.

User-facing reports in Persian, concise: stage, verified SHA/branch, tests+CI links, latency deltas/method, open issues and one next action. Preserve stable installation command and existing operator systems.


## Approved successor — 2026-12-27 UTC

Owner explicitly approved changing the deployment candidate from `c46dd87fcfdf0699dd61b5c4df9cf742bd16417c` to `1f4bb6644aad9f227a0bd18388c85607c8a96d87` and continuing only stages 3–4 after passing CI. Candidate CI [52047496997](https://github.com/sina1991/linux-mt5/actions/runs/52047496997) completed successfully (Python 3.11/3.12/3.13, pair-stress, Ubuntu, Windows); documentation CI [52047497003](https://github.com/sina1991/linux-mt5/actions/runs/52047497003) succeeded. Installed baseline is still `a6f9e71af14f180d65c3eda0784f8c31a38dba9b` per last operational report. No new VPS result or backup yet. Old candidate has completed only staged; earlier backup preflight rejected the dashboard socket enablement link, before evidence and quiescence. Leave that link intact.

Use [scripts/vps_successor.py](../scripts/vps_successor.py) (SHA256 `cefb4f08abed559c49470a9ddca9f09145253bb9017b5f0ecb7892667823dbb1`) from its reviewed tooling commit, not the deployment candidate. Clone the exact successor SHA to its separate root-owned review directory; keep the old checkout and old staging. Run the pinned helper via Python 3 isolated mode. `--approved-transition` checks both stopped inventories, local safety, rollback files and dashboard socket policy, explicitly retires the old staged journal through the new coordinator API, and stages the new candidate only. Expected: `old_staged_retired=YES`, `stage_verified=YES journal_steps=1/9 evidence=NOT_WRITTEN`, `RESULT=REVIEW authorization=NONE`. No blind replay if interrupted: default mode or `--check 3.1` is read-only. Report is private and emitted to clipboard using OSC 52 when the terminal supports it.

After the staging report is reviewed, `--approved-backup` checks retired journal, new staging, backup preflight and both stopped inventories, requests fresh independent-device evidence within 60 seconds, and submits only quiesced and backed_up. Expected: `backup_verified=YES journal_steps=3/9 installation=NOT_STARTED`. `--check 3.2` and `--check 4` are read-only. Never submit broker data in chat; only the sanitized output. Do not start installation, restore services, reboot, or declare Stable from this approval. Rollback execution remains untested on the VPS.

Offline owner-tool suite: 43 tests, 1 skipped (environment prerequisite), including seven new successor tests; candidate full CI is separate from tooling-only changes.


### VPS operational checkpoint — 2026-12-27 03:03:11 UTC

Owner report for the approved successor `1f4bb6644aad9f227a0bd18388c85607c8a96d87`: old staging retired without deletion; new staged journal 1/9, no inflight step or rollback; profiles and ledger PASS, execution IDLE; both terminal inventories empty with STOPPED receipts; observers, watchdogs and timers inactive; dashboard socket policy PASS; eight rollback safety files match (rollback execution UNTESTED). PERSONAL wrapper/start remain failed from earlier operational issue. Result REVIEW, no new broker evidence and no backup yet. Owner approval covers stages 3–4 only. Next authorized action: run the pinned successor helper using `--approved-backup`; after backup preflight, collect fresh independent-device evidence for both accounts within the existing 60-second bound. Stop on any blocker; no automatic replay or install. Installed SHA unchanged on the last known evidence.


### VPS operational checkpoint — 2026-12-27 03:04:14 UTC

Successor backup preflight PASS (dashboard socket blocker resolved); both stopped receipts/inventories and rollback-file checks PASS. The owner-facing helper returned `OWNER_ATTESTATION_CANCELLED` and `RESULT=BLOCKED NO_RETRY`. In the exact pinned `scripts/vps_backup.py`, this error is raised at the initial READY prompt, before saving evidence, creating the 3.2 attempt marker, or calling advance. This is not a failed/interrupted quiesce or backup. Do not recover, edit the journal, or blindly rerun. First verify read-only stage 3.1 (expected REVIEW, 1/9), both attempt markers (3.2 and 4) and the maintenance-evidence seal absent; only then may the owner start a fresh attestation under the existing stages 3–4 approval if ready to independently observe both accounts. Never reuse earlier observations. No backup or operational installation acceptance yet.
