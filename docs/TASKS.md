# Current work checklist

**develop/v2.3** — ورود به نمونه‌های تازهٔ تیک نیاز دارد. ثبت دستی شاهد UTC اختیاری است. پذیرش مشاهدهٔ VPS برای `10a665e` ثبت شده و پذیرش نامزد جدید هنوز باز است. [Time Manager](TIME-MANAGER.md)

- [ ] Owner accepts exact new candidate CI and verifies staged-only supersession, backup, and Shared Login preservation on VPS. [Coordinated deployment](COORDINATED-DEPLOYMENT.md)

- [ ] Owner runs the new read-only step 2.3 check and reviews independent observation before shutdown. [راهنمای آزمون VPS](VPS-STEP-CHECKS.md)

Cold MT5 startup now records the process only after one terminal from the new Windows job remains stable. Existing, ambiguous and unrelated processes require review. VPS reboot acceptance is pending.

Guarded terminal release and start are available through the runtime CLI and local management dashboard. See [Dashboard](DASHBOARD.md). VPS acceptance pending.

Shared Login 42 · Fresh interactive installs use one mt5-linux identity selected by the root-owned /etc/30na-mt5-linux marker. Existing hosts retain linux-mt5. Both verified live balances are required. VPS acceptance pending.

Same-SHA fresh installer recovery: encrypted-only prepared checkpoint, runtime-ready and accounts-ready checkpoints, retained payload/adapter checks and exact saved binding validation; completed hosts remain rejected. Owner recovered 146e498 with 0b1c8eb helper and post-reboot PASS (PROP restarts=1, PERSONAL=2); no orders, clock evidence and full VPS gates pending. New resume path requires live acceptance.

Fresh account activation: owner rebuild of 146e498 reached 85% then TERMINAL_BUSY; PROP later verified/owned, PERSONAL inactive. Bounded retries for the two idempotent startup-policy flags on explicit lock rejection and status reads only; known-SHA final verification recovery extended. Fresh-install/reboot proof for this revision pending.

Fresh installer progress: public package/download output and milestone percentages stream to the terminal and root-only log; account diagnostics remain private, blank Nano forms and verified per-account balance are preserved. Fresh install of this revision and reboot acceptance remain owner tests.

[Fresh final verification recovery](FRESH-FINAL-VERIFICATION.md) — Owner observed TERMINAL_BUSY at final verification of 82dd673 on 26 Dec 2026; both accounts subsequently authenticated and empty via the live observer. Verified-only recovery and bounded busy retry added. Owner verified recovery completion and post-reboot account readiness on 82dd673 (26 Dec 2026 UTC); observer auto-restarts PROP=2/PERSONAL=1. Remaining VPS gates pending.

**2.3.0a1 · develop/v2.3** — [30nA shared login](SHARED-LOGIN.md) adds optional owner-only read access via a systemd socket. Local access remains independent. VPS acceptance pending. Release information below applies to 2.2.0.

[v2.2.0 software distribution](RELEASE-2.2.md) · VPS acceptance pending. Public main remains on v2.1.0. Use the tagged installer for this version.

[Mission 03 · owner VPS acceptance](VPS-ACCEPTANCE.md) — Pending host evidence. Candidate installer accepts verified registered MT5 modes 0–2. The audit adapter routes M1 and clock reads to the worker. Dashboard Positions & Orders uses authenticated host snapshots on demand. Coordinated deployment checks packaged web assets.

Current truth: [PROJECT_STATE](PROJECT_STATE.md). Acceptance and sequence: [NEXT-AGENT](NEXT-AGENT.md), [CLI-V2](CLI-V2.md), [release gates](REMAINING-STAGES.md). Older checklists are preserved at immutable v2.0.0 and in Git.

## Completed
- [x] v2.0.0 Stable Core published; main/release tag verified, v1.0.0 preserved.
- [x] Owner fresh install/reboot of 1.0.1 candidate, both DEMO status connections verified; exact-release VPS upgrade not performed.
- [x] Develop branch v2.1 created at stable core.
- [x] Compact onboarding and CLI/dashboard development contract (A2-0027, documentation only).

## v2.1.x — 2.1.0 published

Actual command surface, remaining gaps and deployment: [CLI implementation](CLI-V2-IMPLEMENTATION.md).
- [x] Inventory existing commands, capabilities, public compatibility and baseline benchmarks.
- [x] Thin `mt5` entrypoint and presentation; standard text/JSON/help, meaningful exit status, install/upgrade/rollback.
- [x] Compact system status, observer lifecycle, metadata logs, backup, clock/watchdog and live view; guarded terminal wrapper start/stop and current-boot ownership from fresh authenticated observer.
- [x] Verify rc2 terminal/watchdog discovery and ownership without exports, coordinated owner VPS upgrade with serial guarded stop/start and restored observers/watchdogs. Direct unified CLI lifecycle mutation not separately exercised.
- [x] rc1 owner VPS read-only DEMO balances and coordinated upgrade completed. Account book/observer commands; protected records permit name-only edits, retirement remains guarded.
- [x] rc2 owner connected DEMO Positions/Orders returned fresh verified empty lists; both History calls failed closed with HISTORY_TIME_UNVERIFIED.
- [x] rc3 root account catalogue list verified both selected IDs and currencies (installed rc2 adapter).
- [x] Owner disposable unselected Reserve add/list/expected ACCOUNT_NOT_SELECTED/name edit/retire passed; ciphertext retained, original active accounts and empty model catalogue verified after cleanup.
- [x] Owner non-admin catalogue read as nobody rejected; no policy widening.
- [x] Model configuration, synthetic two-sided named offline replay (start/step/run/pause/resume/stop/report), synchronous signal-only preview; root catalogue remains configuration-only.
- [x] Owner approved publication within documented bounded modes; additional single/mirror simulation and automatic strategy-to-price replay need defined semantics if required. No background/live scheduling.
- [x] Strategy catalogue/info/config/test via registry; existing Immediate/Spike provenance preserved; new strategies require defined policy/approval.
- [x] Isolated service tests, CLI contracts, privilege/failure tests, full local regression, benchmark deltas and generated docs for rc2.
- [x] Exact rc2 deployed SHA CI passed all seven jobs (contracts, Pair Stress, Windows/Ubuntu and docs). Recheck CI on subsequent commits.
- [x] Owner rc2 VPS generic synthetic replay/report and Spike signal, authenticated observer-live benchmark (59/60; one TERMINAL_BUSY).
- [x] Exact-source rc3 owner named model replay: create/start/step/pause/resume/run/report/stop/remove, isolated replay retained and no execution.
- [x] Exact rc3 coordinated upgrade/startup and actual rollback to rc2; 55 backup hashes verified, original account profiles preserved, journal rolled_back=true, no live database restored. Restored rc2 runtime health and ownership verified both DEMO roles. No automatic replay.
- [x] rc3 diagnostic correction: separate timedatectl selectors, explicit bounded errors, no attestation or clock change.
- [x] Exact rc3 CI all seven jobs passed; owner exact-source clock diagnostic and status verified, host NTP replies unavailable.
- [x] Prepare version 2.1.0 metadata, installer pin and version contract on development branch; main remains unchanged until promotion.
- [x] Exact final tree CI, owner bounded-scope/release approval and publish v2.1.0. Final VPS deploy and fresh install distinct from tested rc3 upgrade.

## v2.2.x — gated on v2.1.0
- [x] Mission 02 after broker integration. Four account combinations, independent journals, boot-scoped permissions, failed-pair review, mixed release replay and strategy guide.
- [ ] Owner coordinated deployment and connected verification. No orders during development.
- [x] Create separate development branch from v2.1.0.
- [x] Initial read-only status, balance/equity, health, role/account, model/strategy view via same services; no synthetic balances.
- [x] Mission 01 stages 1–4: V39 shell, two local view profiles, three phase selectors each, compact navigation, guarded status/catalogue/risk integration; no operational profile assignment.
- [x] Owner confirmed Mission 01 visual and source preview.
- [x] Mission 02 stages 5–9: role-free catalogue, external add/edit/retire, two-step internal creation/registration, persistent slot assign/lock, protected legacy migration and conflicts; local contracts tested.
- [ ] Owner exact-SHA Mission 02 coordinated adapter deployment and account CRUD/slot acceptance; no broker switch or execution from dashboard.
- [x] Mission 03 stages 10–15: exactly two profiles, three phases with one active each, explicit manual activation, durable chain planning/slot locks, cross-profile continuation, private verified advancement, history and Full Automatic-only configuration.
- [ ] Owner exact a3 deployment and profile/phase UI/CLI acceptance. a2 read-only plan verified, no exposure or CRUD deployment evidence yet.
- [x] Mission 04 a5: independent Blue/Yellow execution fences, backward-compatible journal, maintenance exclusion and external/mixed route readiness (no dispatch).
- [x] Mission 04 local-only subset: pinned root execution fence, distinct durable local cash accounts, existing Chain/Coordinator and legacy signals, independent sampled-price exits, restart, verified local phase advancement, explicit failed-pair resolution, local ledger backup/rollback guard.
- [x] Mission 04 a7: scoped owner pause, explicit resume token, supervisor exit/missing marker no-entry gate and pending pair reconciliation, dashboard intent read only.
- [x] Mission 04 a8: owner transient background run/resume, one-shot launch token, opt-in authenticated dashboard pause CAS, fixed service monitoring and external observer ownership readiness.
- [x] Mission 04 a9: owner-armed local dashboard Start/Resume with durable CAS, no auto-replay after unknown submission; live external identity/ownership/exposure preflight (read-only).
- [x] Mission 04 a10: private broker/broker pinned Chain adapter, durable account holds between pairs, recovery and verified transport/settlement proof with exact private publisher acknowledgment, deployment exclusion. Offline fixtures only.
- [x] Broker Runtime Mission 01 offline integration, durable publication replay and pinned CLI session controls.
- [ ] Independent owner approval and compatible credential policy before connected broker use.
- [ ] Mission 04 remaining: connected broker and mixed session acceptance, physical recovery verification, connected transient service acceptance, external/mixed execution controls, local fee/margin/native execution policy, exact VPS and connected evidence. Do not imply full Mission 04 completion.
- [x] Mission 05 implemented: bounded ledger history/reports, host clock/resources, fixed service inventory, journal metadata, browser preference and CLI staging restore including internal ledger.
- [ ] Mission 05 VPS/browser acceptance, protected lifecycle / recovery integration and measured VPS resource overhead.
- [ ] API/UI contract and error/refresh/reconnection tests, resource usage and latency comparison, owner verification and v2.2.0 release.

- [x] Owner fresh installation and reboot of exact published v2.1.0 on clean VPS; authenticated DEMO status and terminal ownership restored without restart.

## Independent blockers / explicitly out of scope
- [ ] Qualifying independent UTC attestation and per-account advancing-tick/offset validation.
- [ ] Broker execution permission, live order latency, live pair/recovery/partial execution, emergency behavior: no connected order test until independently approved.
- [ ] Forced live crash or exact-tag upgrade where required: owner-only separate review; do not infer from fresh install or fixtures.
