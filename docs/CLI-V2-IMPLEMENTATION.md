# v2.1.0 — unified CLI management implementation

Release tree; check GitHub for actual publication. Prior stable tag v2.0.0 preserved.
No connected order test or execution authorization. Owner rc3 coordinated upgrade/startup/rollback to rc2 and restored runtime completed; see evidence below.

## Actual command surface

Read-only monitoring (run as the dedicated runtime user):

```bash
mt5 --version
mt5 status
mt5 status --full
mt5 status --json
mt5 status --live --interval 2 --count 5
mt5 doctor
mt5 terminal status --json
mt5 watchdog status
mt5 time status
mt5 time diagnose
mt5 risk status
mt5 logs
mt5 backup "$HOME/mt5-backup-new"
mt5 simulator status
mt5 report list
mt5 account role:prop balance
mt5 account role:personal equity
mt5 account role:prop margin
mt5 account role:prop positions
mt5 account role:prop orders
mt5 account role:prop history
mt5 account role:prop verify
mt5 strategy list
mt5 strategy spike info
mt5 strategy spike config
```

Read-only status text is compact by default; `--full` restores expanded text and JSON retains the full versioned envelope. Each live iteration reads cached account data, no implicit login, terminal start or order. The CLI discovers the current non-root user's private canonical D-Bus socket when present with matching UID, without requiring shell exports. Unknown, stale or inaccessible evidence never means an active managed process. Per-role ownership is positive only if the wrapper is active and the authenticated warm probe reported current-boot Windows process identity/creation receipt verification within five seconds. The observer already performed that check before the broker probe; no additional worker or broker call is added. A stopped observer cannot furnish a positive current ownership claim.

Administration (use an authorized administrative SSH user from a **trusted root-owned checkout** of the candidate; do not sudo a runtime-writable executable or broaden sudo access). Model/account catalogue reads use existing noninteractive sudo authorization, mutations the existing interactive path. Role-explicit reads directly use authenticated warm UNIX sockets. An unselected reserve has no live balance; no implicit selection. Catalogue names/IDs below are examples.

```bash
mt5 account list
mt5 account add
mt5 account id:1 status
mt5 account edit id:3
mt5 account remove id:3
mt5 account select id:3 personal
mt5 start --role prop
mt5 stop --role prop
mt5 restart --role prop
mt5 model list
mt5 model create example --type twoside --prop id:1 --personal id:2 --strategy spike --symbol XAUUSD --volume 0.10
mt5 model example config
mt5 model example status
mt5 model remove example
```

The above observer lifecycle remains observer-only. Terminal wrapper lifecycle is separate, credential-backed, one role at a time, and requires explicit confirmation **after** external/manual writers, relevant observer, watchdog timer/worker and all trading units have been quiesced. This does not start/stop them automatically or override desired/manual stop/boot holds. Stop uses existing current-boot shutdown semantics and broker exposure checks. A timeout/failure requires review, not retry. The CLI reports wrapper/START helper states, not fresh inventory while the observer is off.

```bash
mt5 terminal stop --role prop --confirm-quiesced
mt5 terminal start --role prop --confirm-quiesced
```

### Offline examples

Run from the reviewed checkout at its root. The input files are synthetic [fixtures](../examples/README.md), not broker performance. No credential, actual account login or order. The replay engine is independent and uses explicit synthetic balances/markets/entry events; it does not generate a model's strategy from those events.

```bash
mt5 strategy spike test --input examples/spike-preview.json --now 1798027205
mt5 simulator create demo --input examples/twoside-replay.json
mt5 simulator step demo
mt5 simulator pause demo
mt5 simulator resume demo
mt5 simulator run demo
mt5 simulator report demo
mt5 simulator stop demo
```

Example named, model-bound simulation: use an authorized administrator's own local state, not the trading worker. The existing price replay has defined two-sided semantics; its input symbol and PROP volume must match the catalogue model; synthetic account IDs are required. No single/mirror replay engine is invented.

```bash
mt5 model create replay-demo --type twoside --prop id:1 --personal id:2 --strategy manual --symbol EURUSD --volume 0.80
mt5 model replay-demo start --mode simulation --input examples/twoside-replay.json --run trial
mt5 model replay-demo status --run trial
mt5 model replay-demo step --run trial
mt5 model replay-demo pause --run trial
mt5 model replay-demo resume --run trial
mt5 model replay-demo run --run trial
mt5 model replay-demo report --run trial
mt5 model replay-demo stop --run trial
```

Start creates/resumes no background process: a named replay is initially ready, then explicit step/run advances it; pause/resume persist, stop is terminal and retains history. A repeated start of the same model/run/scenario returns the existing state, not an implicit reset. Without `--run`, start is a synchronous non-persistent preview. Dry-run is an existing Immediate/Spike signal-only preview (single or twoside, matching symbol/volume and synthetic aliases), never a broker preview or actual execution:

```bash
mt5 model example start --mode dry-run --input examples/spike-preview.json --now 1798027205
```

Model config is root-owned; the offline replay DB is per-invoking-user state, in the existing isolated simulations-v1 namespace, bound to the immutable model config hash. The unified CLI refuses remove with unfinished local replays; an independent root catalogue action remains config-only and never deletes replay DBs. This is not a globally scheduled model service, strategy-to-simulator automatic mapping, or live running state. A fully terminal named replay may be removed from the catalogue while its report remains via the simulator. No unsupported model/strategy capability claimed.

## Boundaries and open work

- Add/edit use the private Nano metadata form and hidden encrypted password capture for add. Protected selected/historical/model-referenced accounts permit **display-name-only** edits with unchanged identity, Type and Role; retirement is restricted to never-selected unreferenced records and retains ciphertext and stable ID. Identity changes require a separate new record and guarded selection; no fake reserve connectivity. Legacy CLI compatibility remains.
- Orders/positions use read-only warm observer and never return fake empty data on broker failure; max 200 rows. History queries at most a 24h window and 200 rows, and requires configured UTC-native history; raw broker timestamps are not inferred offsets. Over-limit returns explicit error. Owner rc2 validated empty Positions/Orders on both DEMO roles; History returned HISTORY_TIME_UNVERIFIED for both. UTC-native history remains unverified.
- Manual display-only, other catalogue strategies remain unimplemented pending approved specification. Existing Immediate/Spike signal provenance unchanged. Mirror configuration remains available; simulation is only defined for twoside and single/twoside signal preview. No automatic trading schedule, entry signal-to-price replay integration or credential access in model replay.
- `--json` emits one versioned envelope per result; `schema_version: "2.1"`, `ok`, `data` or `error.code`. Exit 2 means command failure, Ctrl+C 130. Aggregate status may return a successful envelope with per-component unknown/stale errors; not a health certification. Help on action-first subcommands; ref-first accepted. Logs are bounded redacted metadata. Time diagnose uses repeated timedatectl selectors in rc3; host_sync_claim remains nullable yes/no, and host_sync_error reports failed, incomplete, timed-out or unavailable query. It separates host sync claims from independently attested UTC; it does not create evidence, change OS clock or revoke gates. Clock evidence and advancing tick offsets require independent VPS observations.
- Stable v2.1.0 published after exact tree CI and owner bounded-scope/release approval; owner fresh install and reboot verified on exact SHA (PROJECT_STATE / FRESH-INSTALL). Owner rc3 coordinated upgrade/rollback, admin privilege/account catalogue, and named offline replay verified. rc2 owner upgrade, role snapshots and ownership without D-Bus exports, positions/orders and expected History failures already verified. Run owner-only read benchmarks, verify independent UTC if available (never fabricate), retain no-order authorization, and obtain release approval. Dashboard now develops separately on develop/v2.2; stable tag immutable.

## Installation and rollback

Local/offline installer adds mt5 alongside unchanged legacy executables; package script and version match. Upgrade/rollback must use [coordinated deployment](COORDINATED-DEPLOYMENT.md); avoid clean bootstrap on existing host. rc1 SHA `a7c24685ab7a33cf28d64f1028f0329f1738f05d` owner upgrade completed all nine journal stages and restored two DEMO observers/terminals/watchdogs; both balances read live, zero exposure before maintenance, ciphertext preserved. Terminal/watchdog status required D-Bus exports, ownership was not exposed, clock evidence missing. rc2 exact SHA `3573a60594e6a983bbdd292983dcb562ab00bd84` owner upgrade completed all nine journal stages, 51 backup files, ciphertext preserved and zero migration changes. Both DEMO terminals/observers/watchdogs restored, ownership verified without D-Bus exports. Owner subsequently installed exact rc3 SHA `24d21ce0fe390c1356e7a9daa3b96c961f3392ab`, all nine stages passed and 55 files backed up, no migration changes. Both accounts authenticated empty/dry-run and ownership verified after startup. Owner verified 55 backup hashes and completed authorized rollback to rc2; no live database restored, account profiles preserved, journal rolled_back=true/no inflight; both roles verified again after restart and watchdog restoration. This release tree changes version/launcher/docs/test metadata only; [launcher](../install.sh) defaults to v2.1.0 when published, public main remains unchanged until promotion. Exact final installation not yet performed. Existing local CLI snapshot covers trading ledgers and config, not the private account book or isolated replay DBs. Coordinated deployment preserves those replay DBs in place; do not treat a CLI bundle as a full-host backup.

## rc2 local performance (25 Dec 2026)

One paired comparison on shared Linux executor, Python 3.12.16/SQLite 3.55.0; 1000 pairs each, 10 warmup, ms, one sampled process/three threads. Client fixture adaptation 5000 calls, 100 warmup; no UNIX RPC included.

| Metric | Version | P50 ms | P95 ms | P99 ms | Max ms | CPU % | Peak RSS KiB | Throughput/s |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Pair warm end-to-end | rc1 | 2.033 | 2.985 | 6.657 | 84.021 | 101.35 | 23432 | 245.4 |
| Pair warm end-to-end | rc2 | 2.107 | 2.874 | 5.025 | 23.269 | 101.05 | 23688 | 247.1 |
| Local management adaptation | rc1 | 0.002224 | 0.002343 | 0.003335 | 2.072630 | 100.00 | 21604 | 297373 |
| Local management adaptation | rc2 | 0.002283 | 0.002403 | 0.002544 | 0.087560 | 100.00 | 21216 | 389914 |

Pair lane start skew (P50/P95/P99/max ms): rc1 0.059/0.180/0.299/2.000; rc2 0.060/0.123/0.262/2.417. CPU can be >100% with multithreading. One shared-executor pair of runs, not a hard real-time claim or proof of improvement. No order dispatch hot-path change; rc2 ownership copies existing probe evidence. Owner may run read-only benchmark (no client login or trade; client CPU/RSS only, server resources separately). Run as runtime user from reviewed checkout:

```bash
PYTHONPATH=src python3 benchmarks/management_read.py --mode observer-snapshot --role prop --count 30
PYTHONPATH=src python3 benchmarks/management_read.py --mode observer-live --role personal --count 30
```

These modes measure authenticated cached or persistent-worker reads with at least 1.25s spacing, maximum 100 attempts, failures counted separately. No made-up server or broker latency.

### Owner VPS rc2 — 25 Dec 2026

Authenticated observer-live, 30 attempts per role, existing persistent worker, spaced requests:

| Role | Success/attempts | P50 ms | P95 ms | P99 ms | Max ms | Client CPU % | Peak client RSS KiB | Success/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| PROP | 29/30 | 56.051 | 68.872 | 71.220 | 71.220 | 0.0707 | 27368 | 0.7658 |
| PERSONAL | 30/30 | 52.486 | 69.177 | 69.202 | 69.202 | 0.0776 | 27368 | 0.7936 |

One PROP TERMINAL_BUSY counted as failure, source of contention not established. 59/60 successes; percentiles exclude the failure. CPU/RSS are client-only; neither order latency nor full server resources measured. No order authorized.

Owner isolated-state offline example: Spike returned signal/submitted=false/execution=false; generic replay cursor 2, phase passed, TARGET_REACHED, awaiting_approval; simulated PROP 6000 to 6480, PERSONAL 200 to 134.90 (net -65.10); report execution=false, broker_verified=false. These are fixture values, not live balances or strategy performance. Named model and root catalogue list subsequently verified from exact rc3 source: create/start/step/pause/resume/run/report/stop/remove in isolated replay state, stopped OPERATOR_STOP, removed=true, execution=false, trading_authorized=false. Disposable unselected Reserve add/list/name-edit/retire subsequently passed via exact rc3 source and installed rc2 adapter; ACCOUNT_NOT_SELECTED returned, encrypted retired credential retained, original selected roles unchanged. No actual selection change or broker login for the disposable record.

Host status: NTP=yes, NTPSynchronized=no, timesyncd active, packet count zero, htpdate.service absent. Only the repeated-selector command showed these properties in the supplied VPS output; rc2 comma-joined diagnostic reports unknown. rc3 uses repeated selectors and reports query errors, with unit tests; owner exact-source CLI verified host claim NTP=yes, NTPSynchronized=no and no query error. Systemd journal shows repeated configured NTP IPv4/IPv6 UDP/123 reply timeouts. No underlying network cause inferred, clock changes or independent attestation. CLOCK_EVIDENCE_MISSING remains.

## Historical rc1 local performance evidence (25 Dec 2026)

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
