# Mission 05 — management and monitoring

Owner approved completing this independently of outstanding Mission 04 external/mixed execution. The V39 navigation and stable v2.1.0 installer reference are unchanged.

## Interfaces

`mt5 monitor history|reports|services|performance|time|events --json` uses the same service as private dashboard GET /api/monitor/{history,reports,services,performance,time,events}. Existing status, logs, report, doctor and service commands remain compatible. The dashboard reads on page entry or explicit refresh (server cache five seconds); no new broker worker, order route, startup unit or background management sampler. Existing status refresh is visibility-aware; the browser can save 5/10/30-second preferences locally. The HTTP timing summary samples the last 100 successful status refreshes in the current tab.

- History uses read-only WAL snapshots and a bounded last 100 inserted pair records per ledger, separately for internal and broker journal. Profile labels come from the pinned local run record, not from selected browser phase. Missing ledgers and unreadable data are explicit. Journal observations are not broker history verification. Reports count only this window, report recorded dispatch timing percentiles where available and separately sum explicitly closed internal USD leg observations; neither inferred P/L nor aggregate broker currency totals are provided. No new direct broker request or time attestation.
- Service inventory is fixed, with active state, substate, startup enablement and systemd cgroup memory/cumulative CPU counters when available. Two bounded manager queries (up to two seconds each), no per-service process spawn. Journal events contain only existing redacted observer journal metadata. Service operations remain owner CLI operations using existing observer/lifecycle controls, not browser POST; no broad sudo or systemd permission installed. Clock shows host NTP claims separately from independent evidence. Existing account/risk/clock gates are unchanged.
- Performance samples aggregate host CPU counters over approximately 100 ms and host RAM/swap; unsupported/missing counters are null. Host CPU/RAM and HTTP statistics are not worker-specific or connected-order latency. Recorded dispatch measurements are historical journal values, not measurements of current VPS execution.
- General Settings exposes browser preferences, existing access scope and recovery instructions. No credential, risk, account binding or trading permission configuration changes are introduced by this mission.
- `mt5 backup "$HOME/mt5-backup-new"` and `mt5 restore "$HOME/mt5-backup-new" "$HOME/mt5-recovery-stage"` operate on a fresh directory, with SQLite online copy, checksums and integrity checks. The fixed allowlist now includes the profile-local SQLite ledger. Restore does not activate or overwrite live state. This is a runtime-user ledger/config bundle, not a coherent whole-system snapshot or a backup of root account book, ciphertext, or execution fences; use the existing coordinated maintenance backup for that. Never activate restored ledgers independently of the corresponding root execution state.

## Acceptance

Local unit/HTTP/DOM fixture tests, benchmark and exact candidate CI are distinct from owner VPS checks. Remaining: visual/browser and VPS acceptance, per-process and connected performance measurements, protected lifecycle integration with outstanding Mission 04, and coordinated whole-system recovery. No claims of completed external execution or trading readiness.

### Local verification (a6)

Core: 555 tests, 554 passed, one real-systemd skip. Account adapter: 107 passed. Focused monitoring tests (six) and V39 DOM contract passed. Fixture benchmark `PYTHONPATH=src python3 benchmarks/monitoring_read.py`: two temporary ledgers, 1,000 pairs each, 100 returned per ledger, 200 requests per operation. History P50/P95/P99/max 2.666/4.075/6.968/9.322 ms; reports 3.103/5.020/6.605/10.293 ms. Peak process RSS 24,592 KiB; ~100% one core under saturated local fixture workload. Not live broker latency, normal dashboard load or owner VPS evidence.
