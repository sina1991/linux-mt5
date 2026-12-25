# Current project state (A2-0030)

| Item | Reference |
|---|---|
| Stable core | [`v2.0.0`](https://github.com/sina1991/linux-mt5/releases/tag/v2.0.0) / `5ac410ad856276f009fa718f0bbc1c5836364fac` |
| Stable branch | `main`, also `release/v2.0.0`; never rewrite tags |
| Previous stable | `v1.0.0` / `f63751e78f150879a6e5803e00bc8ba016f66a47` (unchanged) |
| Active development | `develop/v2.1`, branched from v2.0.0; inspect current remote HEAD, do not reset to base |
| Next version | 2.1.x unified CLI; 2.2.x dashboard only after CLI stable |

## Verified baseline, not a live-order release
- v2.0.0 exact-SHA CI: [Simulator contracts, six jobs](https://github.com/sina1991/linux-mt5/actions/runs/51712384099), [documentation](https://github.com/sina1991/linux-mt5/actions/runs/51712384197) PASS. Local 504 core tests (503 pass, 1 real-systemd skip), 81 account-adapter tests pass.
- Owner tested fresh Ubuntu 24.04 amd64 installation and reboot of `307f41b444d21fe5f189ccdb297b4179bd75e906` (1.0.1 candidate). Both independent DEMO observers active; authenticated warm status with balance/equity and `stale=false`, `dry_run=true`, `trading_authorized=false`. Final post-reboot audit returned `QUOTE_STALE`; read-only balances/identity verified separately. v2.0.0 changes version, launcher integration, docs/tests, not trading logic; exact-release VPS install/upgrade was not performed. Earlier A3-0016/A3-0021 prove selected lifecycle/fixture recovery operations, not live order execution.
- Headless Xvfb, WineHQ 11, Windows Python 3.11.9, NumPy 1.26.4, MetaTrader5 5.0.6231; two portable slots, shared warm Wine infrastructure, role-specific encrypted credentials, observers and watchdogs. Installer uses Wine 9 only for isolated vendor extraction, not production runtime.
- Independent UTC attestation and advancing-tick offset validation remain open (`CLOCK_EVIDENCE_MISSING`, 120 minutes is configured initial value, not attested). No new broker entry authorized; no real orders, credential changes or VPS installation by developer.

## Owner VPS evidence — rc1, 25 Dec 2026

- Exact SHA `a7c24685ab7a33cf28d64f1028f0329f1738f05d`: coordinated upgrade from installed 1.0.1 completed all 9 stages; 48 backup files, ciphertext preserved, zero migration changes, CLI/adapter/units checks passed. Both accounts authenticated DEMO, zero exposure before maintenance, no order permission. Both terminals, observers and watchdog timers active after owner restart. Balance/equity read live through persistent workers; no credential values collected.
- rc1 terminal/watchdog display recovered after setting XDG_RUNTIME_DIR/D-Bus manually. CLI ownership was false by design; CLOCK_EVIDENCE_MISSING remains. Two shell command-substitution syntax errors were reported during startup but services became active; origin not established. rc2 addresses CLI-specific deficiencies; see current owner evidence below.
- rc1 exact-SHA CI: [contracts](https://github.com/sina1991/linux-mt5/actions/runs/51715845017) and [docs](https://github.com/sina1991/linux-mt5/actions/runs/51715845025) passed.

## rc2 local evidence
- 525 core tests (524 passed, one real-systemd skip); 86 account-adapter tests passed. Offline CLI examples (signal, simulation/create/run/report), Bash syntax and generated indexes passed. Comparative warm Pair and client-adaptation benchmarks are in [CLI implementation](CLI-V2-IMPLEMENTATION.md). Exact rc2 SHA CI: [contracts](https://github.com/sina1991/linux-mt5/actions/runs/51741390546) and [docs](https://github.com/sina1991/linux-mt5/actions/runs/51741390547), all seven jobs passed.

## Owner VPS evidence — rc2, 25 Dec 2026
- Exact deployed SHA `3573a60594e6a983bbdd292983dcb562ab00bd84`: all nine coordinated journal steps completed; 51 backup files, ciphertext preserved, zero migration changes, local checks passed. No rollback performed. systemd credential host-key storage on unencrypted media was reported; do not infer full-disk encryption.
- Owner verified both DEMO accounts empty/dry-run before shutdown; safely stopped both terminals sequentially after observers/watchdogs paused, restored terminals, observers and watchdogs. Runtime CLI 2.1.0rc2, compact status and private D-Bus discovery worked without exports; both ownership claims verified. Live broker identity and balances verified on restart. No authorization or orders.
- Authenticated observer-live benchmark: 59/60 successful; one PROP TERMINAL_BUSY. See implementation document for latency, client CPU/RSS and limits. Offline Spike signal and generic synthetic replay/report verified on VPS, phase passed and awaiting approval; no broker execution.
- Host timedatectl reported NTP active but clock not synchronized, htpdate unit absent. CLI host sync claims unknown; reason not yet established. CLOCK_EVIDENCE_MISSING remains; no independent attestation, no clock changes or entry authorization.
- Pending: connected CLI positions/orders/history and explicit failure behavior, safe catalogue/admin and named model tests, rollback acceptance, bounded-mode scope acceptance and owner stable approval. Dashboard remains gated.

## Available now
- Existing `trade`, `mt5-admin`, `mt5-account` cover read-only monitoring, account book, exposed operational CLI, lifecycle/desired state, simulator/strategies and pair engine. Unified `mt5` development candidate 2.1.0rc2 includes automatic current-UID D-Bus, positive fresh observer ownership, guarded wrapper lifecycle, compact status and independent offline model replays; dashboard not started. See [actual behavior and gaps](CLI-V2-IMPLEMENTATION.md). Account Book records plus two active role slots are different concepts; Reserve is catalogue-only until explicitly selected.
- Detailed behavior: [module map](MODULES.md), [targeted API handbook](AGENT_HANDBOOK.md), [contracts](contracts.md), [fresh install](FRESH-INSTALL.md), [coordinated upgrade](COORDINATED-DEPLOYMENT.md).
- Release scope and pending work: [CLI contract](CLI-V2.md), [tasks](TASKS.md), [gates](REMAINING-STAGES.md). All pre-v2.0.0 historical mission reports and older documents are preserved at [stable tag](https://github.com/sina1991/linux-mt5/tree/v2.0.0), root CHANGELOG and Git history. Do not reread them unless diagnosing a relevant regression.
