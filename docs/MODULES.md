# Module map — read only the affected rows

Coordinator supports explicit staging-only supersession; Journal marks the successor and profile_engine gates execution on its complete run. [Coordinated deployment](COORDINATED-DEPLOYMENT.md)

scripts/vps_stop.py is a separate owner-only step 2.5 tool with inspection by default and a single-use stop option. See tests/test_vps_stop.py. scripts/vps_check.py and tests/test_vps_check.py cover the owner checkpoints for the pinned deployment. [راهنمای آزمون VPS](VPS-STEP-CHECKS.md)

Same-SHA fresh installer recovery: encrypted-only prepared checkpoint, runtime-ready and accounts-ready checkpoints, retained payload/adapter checks and exact saved binding validation; completed hosts remain rejected. Owner recovered 146e498 with 0b1c8eb helper and post-reboot PASS (PROP restarts=1, PERSONAL=2); no orders, clock evidence and full VPS gates pending. New resume path requires live acceptance.

Fresh account activation: owner rebuild of 146e498 reached 85% then TERMINAL_BUSY; PROP later verified/owned, PERSONAL inactive. Bounded retries for the two idempotent startup-policy flags on explicit lock rejection and status reads only; known-SHA final verification recovery extended. Fresh-install/reboot proof for this revision pending.

Fresh installer progress: public package/download output and milestone percentages stream to the terminal and root-only log; account diagnostics remain private, blank Nano forms and verified per-account balance are preserved. Fresh install of this revision and reboot acceptance remain owner tests.

[Fresh final verification recovery](FRESH-FINAL-VERIFICATION.md) — Owner observed TERMINAL_BUSY at final verification of 82dd673 on 26 Dec 2026; both accounts subsequently authenticated and empty via the live observer. Verified-only recovery and bounded busy retry added. Owner verified recovery completion and post-reboot account readiness on 82dd673 (26 Dec 2026 UTC); observer auto-restarts PROP=2/PERSONAL=1. Remaining VPS gates pending.

**2.3.0a1 · develop/v2.3** — [30nA shared login](SHARED-LOGIN.md) adds optional owner-only read access via a systemd socket. Local access remains independent. VPS acceptance pending. Release information below applies to 2.2.0.

[v2.2.0 software distribution](RELEASE-2.2.md) · VPS acceptance pending. Public main remains on v2.1.0. Use the tagged installer for this version.

[Mission 03 · owner VPS acceptance](VPS-ACCEPTANCE.md) — Pending host evidence. Candidate installer accepts verified registered MT5 modes 0–2. The audit adapter routes M1 and clock reads to the worker. Dashboard Positions & Orders uses authenticated host snapshots on demand. Coordinated deployment checks packaged web assets.

Strategy changes start at [ADD-STRATEGY](ADD-STRATEGY.md). Mixed execution uses units/mixed_execution.py, local_execution.py, coordinator.py and resolution.py. Root grants and settlement use deploy/accounts/profile_engine.py, profiles.py, profile_runtime.py and management/broker_profile_run.py. Coverage lives in tests/test_chain.py, deploy/accounts/test_profile_engine.py and benchmarks/mixed_ownership.py.

Paths below are relative to `src/linux_mt5/` unless prefixed with `deploy/`, `scripts/`, `tests/` or `systemd/`. Current release state lives in [PROJECT_STATE](PROJECT_STATE.md); historical evidence remains in the v2.0.0 tag.

| Area | Source and responsibility | Tests (under tests/ unless specified) / specialist guide |
|---|---|---|
| CLI / schema | cli.py, contracts.py; existing trade entrypoint; new mt5 facade must delegate to independent services | test_standard.py, test_module_boundaries.py; [CLI-V2](CLI-V2.md), [contracts](contracts.md) |
| Unified management | management_cli.py, management/accounts.py, system.py, strategies.py, models.py, errors.py; facade and future API; no hot path dependency | test_management_cli.py, test_management_rc2.py, test_module_boundaries.py; [actual CLI](CLI-V2-IMPLEMENTATION.md) |
| Monitoring and reports | management/monitoring.py, ops/snapshot.py; bounded read-only ledger projections, host resources, fixed service/clock inventory, staged recovery; no execution imports | test_monitoring.py; [Monitoring](MONITORING.md) |
| Dashboard preview | dashboard/api.py, view.py, __main__.py, assets/ (V39 HTML/CSS/JS); read-only shared management projections; opt-in loopback/token guarded terminal lifecycle; no order routes | test_dashboard.py, dashboard_dom_check.js, test_module_boundaries.py; [dashboard](DASHBOARD.md) |
| Model configuration | deploy/accounts/model_book.py; protected account references, root configuration only; management/models.py uses isolated offline simulations by model fingerprint | deploy/accounts/test_model_book.py |
| Independent catalogue / planning slots | deploy/accounts/catalogue_v2.py, management/accounts.py, dashboard/api.py; root lock, encrypted legacy account records, local opening balances, durable slot revision; no broker dispatch | deploy/accounts/test_catalogue_v2.py, tests/test_dashboard.py; [Dashboard](DASHBOARD.md) |
| Profiles / planning chain | deploy/accounts/profile_plan.py, management/phase_progress.py, dashboard API and CLI profile; atomic active phase, revision and audit; private existing-policy verified settlement adapter, no hot-path dependency | deploy/accounts/test_profile_plan.py, tests/test_phase_progress.py, test_dashboard.py |
| Profile local execution (a4) | units/local_execution.py, management/profile_run.py, deploy/accounts/profile_engine.py, profile_runtime.py; existing Chain/Coordinator, root-owned fence, authenticated fixed quote/bar feed, local receipts and settlement publication | tests/test_profile_run.py, deploy/accounts/test_profile_engine.py, test_persistent_service.py; [Profile execution](PROFILE-EXECUTION.md) |
| Account catalogue / selection | deploy/accounts/account_book.py, profiles.py, manager.py, bridge_admin.py; bridge/accounts.py, settings.py; encrypted refs, identity and active role bindings | deploy/accounts/test_account_book.py, test_accounts.py; test_broker_accounts.py; [RC9 accounts](RC9-ACCOUNTS.md), [broker accounts](broker-accounts.md) |
| Observers / account RPC | deploy/accounts/credential_run.py, persistent_service.py, rpc_client.py, switches.py, audit_adapter.py, live_validate.py; bridge/monitor.py; role-specific read-only warm sessions | deploy/accounts/test_persistent_service.py, test_switches.py; test_account_monitor.py; [monitor](account-monitor.md) |
| Bridge / warm worker | bridge/client.py, transport.py, worker.py, executor.py, errors.py; serialized role requests, authenticated identity, result/receipt reconciliation | test_bridge.py, test_broker_executor.py, test_rc9.py; [bridge](mt5-bridge.md) |
| Process / desired state | bridge/windows_process.py, lifecycle.py, terminals.py, startup.py, terminal_policy.py, desired_state.py; ownership, locking, Boot ID, holds, independent intent | test_terminal_lifecycle.py, test_startup_coordination.py, test_terminal_desired_state.py, test_systemd_cgroup_ownership.py; [startup](STARTUP-COORDINATION.md), [desired state](TERMINAL-DESIRED-STATE.md) |
| Systemd ownership | deploy/accounts/credential_run.py, start_preflight.py, install.py, fixed START/STOP units and polkit rules; systemd/linux-mt5-terminal@.service; credential-fed lifecycle/ownership checks | deploy/accounts/test_start_preflight.py, test_install.py; test_systemd_cgroup_ownership.py; [accounts](RC9-ACCOUNTS.md), [lifecycle](terminal-lifecycle.md) |
| Watchdog | bridge/watchdog.py, deploy/accounts/watchdog_systemd.py; normal guarded starts and bounded budgets; independent timers | test_watchdog.py, deploy/accounts/test_watchdog_systemd.py; [lifecycle](terminal-lifecycle.md) |
| Time | bridge/time_policy.py (pure), clock_observation.py (clock/boot injection), time_manager.py (SQLite evidence); independent offset & fail-closed entry | test_time_manager.py; [Time Manager](TIME-MANAGER.md) |
| Strategy | units/strategy.py, strategy_engine.py, legacy_signals.py, legacy_m1.py; bridge/signal_feed.py; independent signal logic | test_strategy_engine.py, test_legacy_signals.py, test_live_bars.py; [strategy](strategy-engine.md), [golden signals](legacy-signals.md) |
| Risk / guard | units/risk.py, emergency.py, chain_policy.py; bridge/guard.py, daily.py, daily_math.py, evidence.py | test_guard.py, test_daily_risk.py; [risk](risk-guard.md), [daily](daily-risk.md), [dry run](account-dry-run.md) |
| Phase / chain | units/phase.py, phase_policy.py, chain.py, chain_ledger.py; bridge/preview.py; no dispatch from preview | test_phase_policy.py, test_chain.py, test_account_preview.py; [phase](phase-policy.md) |
| Pair lanes | units/prop.py, personal.py, leg.py, lane.py, pair.py, pair_supervisor.py, coordinator.py; separate leg decisions and peer supervision | test_pair_supervisor.py, test_coordinator.py, test_split_recovery.py; [pair](RC6-OPERATIONS.md) |
| Ledger / recovery | units/data.py, reservations.py, recovery.py, resolution.py; bridge/executor.py; durable independent receipts, explicit reconciliation and non-atomic pair outcomes | test_recovery.py, test_resolution.py, test_crash_windows.py; [pair/recovery](RC6-OPERATIONS.md) |
| Tracking / manuals | units/tracking.py, manual_ledger.py, manual_policy.py, display_leg.py; bridge/manual.py; read-only evidence & separate observations | test_manual.py; [manual](RC7-MANUAL.md), [tracking](chain-tracking.md) |
| Simulation / reports | units/simulation.py → simulation_policy.py, market_simulation.py, simulation_store.py, simulation_report.py; schema 1 closed pairs & schema 2 OHLC/fill/cost/recovery; isolated SQLite, no broker | test_simulation.py, test_market_simulation.py; [replay](THREE-PHASE-SIMULATION.md) |
| Operations / installer | ops/admin.py, runtime.py, services.py, snapshot.py; scripts/deploy.py, scripts/fresh_install.sh, scripts/validate_mt5_source.py, install.sh, systemd/; WineHQ 11 runtime, isolated setup, no VNC | test_ops.py, test_fresh_install.py; [fresh install](FRESH-INSTALL.md), [deployment](DEPLOYMENT.md) |
| Coordinated upgrade | ops/coordinated.py (orchestration), deployment_policy.py (gates), deployment_journal.py (durable stages), snapshot.py; SHA-specific artifacts; legacy records preserved | test_coordinated_deployment.py; [upgrade/rollback](COORDINATED-DEPLOYMENT.md) |
| Performance | units/latency.py; benchmarks/worker_roundtrip.py, ledger_latency.py, exit_probe.py, pair_latency.py, pair_concurrency.py | test_latency.py; [latency](RC8-LATENCY.md), [testing](TESTING.md) |

Keep dependency direction and independent state. No new CLI or Dashboard imports in execution or broker hot paths. No shared global lock replacing account-independent controls; preserve required lock order and durability. New facade/API calls the same management services. Update module-boundary tests when adding modules.

[Architecture](ARCHITECTURE.md) · [API index](AGENT_HANDBOOK.md) · [File index](FILE_INDEX.md)

Mission 04 a5: account adapter profile_engine owns per-profile fences and read-only route readiness; profile_runtime owns per-profile local runtime locks; coordinated deployment holds the shared maintenance gate exclusively.

Mission 04 a7: profile_engine owns root per-session pause control markers; profile_runtime owns fail-closed pidfd/marker gating; ProfileRun continues existing pending-pair reconciliation. Dashboard exposes intent only.

Mission 04 a8: profile_engine submits fixed transient per-profile systemd units with one-shot claim; catalogue_v2 exposes revision-bound pause only; management/accounts projects authenticated observer readiness; monitoring includes fixed unit names. No hot-path process or dashboard launch.

Mission 04 a9: profile_engine owns root-armed local web launch CAS and credential-bound host mapping; management/accounts provides on-demand parallel read-only exposure preflight; dashboard accepts only pinned launch revision. No execution-layer imports or broker mutation.

Mission 04 a10: management/broker_profile_run.py pins broker-only context/identity/risk, uses existing units/chain.py and coordinator.py, and verifies transport receipts with phase_progress.py. units/reservations.py, bridge/client.py and ops/deployment_policy.py enforce durable account ownership. tests/test_chain.py and benchmarks/profile_broker_hold.py cover the isolated runtime contract. No public/root launch wiring.

Broker Runtime Mission 01 supersedes the port-only scope. deploy/accounts/profile_engine.py owns root binding and receipt acknowledgment, profile_runtime.py injects credential-backed managed lanes and observer RPC, management/broker_profile_run.py owns drain and Core result persistence. management_cli.py and dashboard use the same catalogue CAS. Coverage in test_chain.py, test_profile_engine.py and test_management_cli.py.
