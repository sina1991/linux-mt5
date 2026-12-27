# Remaining stages and release gates

**develop/v2.3** — ورود به نمونه‌های تازهٔ تیک نیاز دارد. ثبت دستی شاهد UTC اختیاری است. پذیرش مشاهدهٔ VPS برای `10a665e` ثبت شده و پذیرش نامزد جدید هنوز باز است. [Time Manager](TIME-MANAGER.md)

The old staging-only run is blocked by Shared Login socket compatibility. New candidate and owner-approved supersession required. [Coordinated deployment](COORDINATED-DEPLOYMENT.md)

VPS evidence remains open from step 2.3. Track the manual gates separately. [راهنمای آزمون VPS](VPS-STEP-CHECKS.md)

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

Current Mission 02 supersedes earlier DEMO-only and mixed-route blockers in development. See [runtime gates](PROFILE-EXECUTION.md). No installed release, connected test or production latency claim.

Version v2.1.0 is published and main promoted. develop/v2.2 starts from exact stable tag. Exact v2.1.0 fresh install and reboot on owner VPS verified. rc3 owner upgrade/startup/rollback verified. Open items and actual behavior are in [CLI implementation](CLI-V2-IMPLEMENTATION.md).

Mission 01 stages 1–4 implemented as read-only V39 integration. Owner accepted Mission 01. Mission 02 account catalogue and durable planning slots implemented; Mission 03 persisted active phases and guarded planning-chain continuation/verified publisher implemented. Mission 04 a4 integrates the local-account engine and private local publisher with an execution fence; a5 adds independent per-profile runtime ownership and read-only readiness; a7 adds foreground pause and supervisor-exit entry gate; a8 adds explicit transient background sessions, authenticated pause and observed external route readiness; a9 adds root-armed local dashboard Start/Resume and external live exposure preflight; a10 adds the private broker-only durable ownership and settlement port (offline proof); later Missions 01–02 added credential-backed external/mixed dispatch, connected acceptance remains open. Exact candidate VPS acceptance remains open. See [Profile execution](PROFILE-EXECUTION.md). See [TASKS](TASKS.md) for active checklist and [NEXT-AGENT](NEXT-AGENT.md) for development sequence. Only current gates here; RC-era plan remains available at v2.0.0.

| Gate | Required evidence |
|---|---|
| 2.1 core contract | Every supported command has help, actual behavior, correct errors, stable JSON schema; legacy CLI compatibility; no stub/fabricated broker state |
| Modularity | Independent admin, accounts, models, strategies, execution, Risk, Time, reporting/storage; module boundary tests; dashboard not in hot path |
| Safety | No secret leakage, no role ambiguity, no account replacement/removal with unresolved exposure/receipts, no live/demo orders enabled, manual stop/boot holds preserved; partition/partial/unknown fail closed |
| Performance | Comparable before/after warm read-only and simulator measurements, p50/p95/p99/max, CPU/RSS, throughput and leg skew where relevant. Report sample size, shared resources and broker/network separately; no unjustified regression or hard realtime promise |
| Release artifact | Consistent package/CLI/banner version and installer/upgrade/rollback docs; local focused and full regressions; exact SHA CI both workflows including Pair Stress; no generated-doc drift |
| v2.1.0 promotion | Completed: exact final CI, owner approval, published tag and main promotion. Exact-tag owner fresh install and reboot separately verified; connected trading is not authorized. |
| v2.2.0 promotion | v2.1 stable ancestor; lightweight UI + shared management API, auth and privacy, no public exposure by default, error/refresh tests, resource benchmarks, owner acceptance and CI |

Mission 05 was moved ahead of finishing 04 by owner approval; a6 implements independent management telemetry and staged recovery ([MONITORING](MONITORING.md)). Return to outstanding 04 before Mission 06.

Tick validation is an entry prerequisite. `CLOCK_EVIDENCE_MISSING` describes optional UTC diagnostics. A stale quote does not itself invalidate a fresh authenticated account balance. Protective exits/reconciliation remain independent of entry gate. Release labels describe management readiness, not authorized or verified live trading.

If a gate fails, report exact SHA, reason, evidence and next action; fix the smallest relevant component and retest, do not reset user data or release flags. Owner requested v2.2.0 software publication ahead of host acceptance. Main promotion still requires host evidence. Existing VPS uses [coordinated upgrade](COORDINATED-DEPLOYMENT.md), not fresh bootstrap.

Broker Runtime Mission 01 adds offline credential-session and Core acknowledgment coverage. Connected approval, mixed routing and failed-pair review remain gated. See [runtime limits](PROFILE-EXECUTION.md).
