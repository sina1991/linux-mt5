# v2.1.0rc1 — unified CLI development handoff

Development candidate only. Stable installer and tag v2.0.0 are unchanged.
No connected order test, VPS change, execution authorization or public release.

## Actual command surface

```bash
mt5 --version
mt5 status --json
mt5 status --live --interval 2 --count 5
mt5 doctor
mt5 terminal status
mt5 watchdog status
mt5 time status
mt5 risk status
mt5 logs
mt5 backup "$HOME/mt5-backup-new"
mt5 simulator status
mt5 report list
mt5 account list
mt5 account add
mt5 account id:1 status
mt5 account role:prop balance
mt5 account role:personal equity
mt5 account role:prop margin
mt5 account role:prop positions
mt5 account role:prop orders
mt5 account role:prop history
mt5 account id:1 verify
mt5 account edit id:3
mt5 account remove id:3
mt5 account select id:3 personal
mt5 start --role prop
mt5 stop --role prop
mt5 restart --role prop
mt5 model list
mt5 model create example --type twoside --prop id:1 --personal id:2 --strategy spike --symbol XAUUSD
mt5 model example config
mt5 model example status
mt5 model remove example
mt5 strategy list
mt5 strategy spike info
mt5 strategy spike config
mt5 strategy spike test --input /path/to/approved-snapshot.json --now 1700000000
```

All examples use placeholder IDs and paths; selection and mutations require an explicit operator decision. Run status/doctor/backup as the runtime user (existing environment, user bus and configured state). Account book/model administration runs only through the existing root-owned `/usr/local/sbin/mt5-account --machine` adapter. An authorized administrative SSH user may run CLI from a trusted checkout; the CLI uses existing sudo permissions and does not widen them. Noninteractive reads use sudo -n and fail if authorization is absent; mutations use the existing interactive path. Never sudo a runtime-user-writable checkout or grant unrestricted sudo to the runtime user. Role-explicit reads (`role:prop`, `role:personal`) directly use authenticated warm UNIX sockets with UID validation, not a cold connection. ID/name/login resolution uses the protected book; no silent selection. Account list reports currency only from a fresh identity-matched snapshot. Reserve is unverified until explicitly selected.

`--json` emits one versioned envelope per result, `schema_version: "2.1"`, `ok`, `data` or `error.code`. Exit 2 means command failure, Ctrl+C 130. Aggregate status may return a successful envelope with per-component unknown/stale errors; this is not a health certification. Help is available on action-first subcommands (e.g. `mt5 account status --help`); the ref-first forms above are accepted. Status polling uses bounded socket/systemd timeouts and never starts/login/dispatches a terminal. Clock status evaluates current evidence read-only, without revoking or creating ledger state. Risk status reports validated configuration, not a trade decision. Logs deliberately return bounded journal metadata without messages. Backup is the existing local snapshot (not a replacement for coordinated encrypted host backup).

## Boundaries and open work

- Lifecycle currently operates **only on independent observer services**, not terminal, trade, paper or recovery services; explicit role required. Existing terminal lifecycle and exposure/desired-state gates are unchanged. Terminal status currently reports systemd state, not independent Windows PID ownership; do not treat it as ownership evidence.
- Add/edit use a temporary private Nano metadata form plus existing hidden encrypted password capture for add. Edit/remove are restricted to never-selected unreferenced catalogue records; active or historically authorized identities are protected. Identity edit is rejected; add a separate record instead. Retirement preserves ID and ciphertext for audit, does not remove a broker account. The existing guarded select path is reused. Legacy direct editing is still subject to old documented restrictions.
- Orders/positions use read-only warm observer and never return fake empty data on broker failure; max 200 rows. History queries at most a 24h window and 200 rows, and requires configured UTC-native history; reports raw broker timestamps, not inferred offset. Over-limit returns explicit error. No live verification yet.
- Models are independent root-owned versioned config records, stable monotonic IDs, unique names, validated account mapping; account edits/removals reject model references. Configuration-only single/twoside/mirror. Model start/stop are deliberately unsupported until approved model-to-simulator/dry-run lifecycle and scenario mapping exist. No fake running state. Legacy simulation remains available via trade; report listing is read-only and does not create ledgers.
- Immediate/Spike use existing legacy provenance and pure signal generation. Manual display-only, other catalogue strategies unimplemented. Historical --now only for signal testing; no dispatch. New algorithm approval remains required.
- Before stable: finish terminal ownership/lifecycle presentation, independent model simulation/dry-run lifecycle, privilege and live read validation (including real rows/history error behavior), and verify full coordinated upgrade/rollback on owner VPS. Do not start dashboard or publish stable until all required gates pass.

## Installation and rollback

Local/offline installer adds `mt5` alongside unchanged legacy executables; package script and version match. Upgrade/rollback must use [coordinated deployment](COORDINATED-DEPLOYMENT.md); avoid clean bootstrap on existing host. On CLI-only rollback to a prior release without mt5, the managed mt5 link is removed. Coordinated rollback recognizes the known additive model helper only when the backup lacked it and staged/installed hashes match; it never reverts model metadata, account files, credentials or trading receipts. This upgrade/rollback is offline-tested only; stable launcher continues pointing to v2.0.0.

## Local performance evidence (25 Dec 2026)

Python 3.12.16 / SQLite 3.55.0 / Linux x86_64 shared executor. Same warm pair
benchmark before/after, 1000 pairs per run, 10 warmup, 3 runs each. Values ms,
one sampled process and three threads in each pair run. Individual runs, not
pooled percentiles; CPU process-time/wall-time, peak RSS KiB, pairs per second.

| Run | P50 | P95 | P99 | Max | CPU % | RSS KiB | pairs/s |
|---|---:|---:|---:|---:|---:|---:|---:|
| Base 1 | 2.304 | 3.570 | 11.195 | 62.429 | 96.74 | 23556 | 200.5 |
| New 1 | 2.725 | 4.252 | 6.654 | 62.347 | 100.23 | 23684 | 187.3 |
| Base 2 | 2.517 | 3.616 | 7.078 | 21.103 | 100.76 | 24240 | 200.3 |
| New 2 | 2.570 | 4.404 | 7.227 | 29.744 | 100.13 | 23428 | 196.6 |
| Base 3 | 2.631 | 4.253 | 6.723 | 32.859 | 100.35 | 23984 | 193.0 |
| New 3 | 2.441 | 4.026 | 5.437 | 9.182 | 100.60 | 23556 | 210.4 |

Base/New lane start skew (P50/P95/P99/max ms): run 1
0.066/0.184/0.399/23.797 vs 0.080/0.225/0.450/2.151;
run 2 0.071/0.175/0.397/3.014 vs 0.077/0.280/0.641/6.340;
run 3 0.077/0.209/0.468/10.087 vs 0.072/0.186/0.416/2.815.
Variation is visible, especially P95; no hard real-time or no-regression claim.
No CLI dependency on execution hot path; rerun stress on dedicated owner host.

Warm local echo (5000, 10 warmup), before P50/P95/P99/max
0.044435/0.069302/0.090644/0.177922; after
0.044676/0.067620/0.098876/0.785849.
In-process fixture-only management adaptation (5000, 100 warmup),
baseline P50/P95/P99/max 0.000521/0.000591/0.001102/0.115951;
management 0.002204/0.003305/0.005147/0.366791 ms.
CPU 0.00522 vs 0.01524 s, RSS 21216 vs 21220 KiB, throughput 957455 vs
328015 queries/s; excludes UNIX socket, systemd, MT5 and network.
These numbers do not represent connected broker latency.

Reproduce with:
```bash
PYTHONPATH=src python3 benchmarks/pair_latency.py --mode warm --count 1000 --warmup 10
PYTHONPATH=src python3 benchmarks/worker_roundtrip.py --count 5000
PYTHONPATH=src python3 benchmarks/management_read.py --mode fixture
PYTHONPATH=src python3 benchmarks/management_read.py --mode management
```
