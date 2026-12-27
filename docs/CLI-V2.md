# Unified CLI v2.1 — accepted product contract

[Implemented candidate behavior and limitations](CLI-V2-IMPLEMENTATION.md). This is the development target, not a claim that commands exist in v2.0.0. See TASKS for status. Keep `trade`, `mt5-admin`, `mt5-account` compatible; inventory their real behavior first. Use canonical subcommands, not overloaded `-status` flags. Account/model IDs stable, strict disambiguation; explicit flags, no shell-string assembly. All operations via shared Core services, with a thin CLI and future API adapter. Text default; `--json` stable versioned response and error codes; `--help` per command; `mt5 version` / `--version`. Clear/separate read-only versus mutation. No enable-live-trading path in this task.

## System and runtime
| Command | Behavior |
|---|---|
| `mt5 status [--live] [--interval 1] [--json]` | Aggregate verified runtime/account/service/clock status; cached or stale visibly labelled; live view read-only, bounded polling, Ctrl+C; no implicit login/start/order |
| `mt5 start`, `mt5 stop`, `mt5 restart` | Explicit managed lifecycle, per-role independence, normal exposure checks, preserve desired/manual stop/boot hold; operational services only, not trading activation |
| `mt5 doctor`, `mt5 logs`, `mt5 backup` | Existing diagnostic/snapshot/log mechanisms, finite/redacted output, backup destination validation; no root bypass |
| `mt5 terminal release --role personal --confirm-quiesced` | Guarded process stop through the existing credential-backed helper after observers, watchdogs and writers are paused. Account catalogue and bindings are retained. |
| `mt5 terminal status`, `mt5 watchdog status`, `mt5 time status` / `diagnose` | Existing independent ownership, health and clock gates; distinguish unavailable/unknown/active |
| `mt5 risk status`, `mt5 simulator status`, `mt5 report list` | Read-only existing risk/simulator/report contracts; exact capability from source or explicit unsupported; no ledger writes on status |

## Account book and broker reads
| Command | Behavior |
|---|---|
| `mt5 account list`, `mt5 account add` | List numbered metadata, active role and currency with real data only; add with separate Nano template, secure master password prompt/encryption; initial confirmation and balance after actual verification, not fake reserve connectivity |
| `mt5 account edit <ref>`, `mt5 account remove <ref>` | Explicit safe update/remove; do not invalidate active slot, model refs, exposure or unresolved receipt; protected binding and transactional/interruptible bookkeeping; prompt for credential only when necessary; no secrets persisted plaintext |
| `mt5 account select <ref> prop\|personal` | Explicit account-to-slot mapping, one verified identity per slot; preserve existing exposure, writer pause and recovery gates; Reserve is catalogue-only until selected |
| `mt5 account <ref> status\|balance\|equity\|margin\|positions\|orders\|history\|verify` | Authenticated independent read-only via existing observer/bridge, real timestamps & currency; quote stale distinct from account status; bounded history; fail closed if unavailable. `verify` must not silently activate or switch a slot |

`<ref>` numeric catalogue ID, unique name or login (numeric ambiguity resolved by explicit reference kind, e.g. `id:1`, `name:example`, `login:123`; optional role alias). Never guess between duplicate names/logins on different servers. Type DEMO/real is metadata, not permission; preserve current DEMO-only administrative safety gates, reject unsupported real activation. Store Name, Type, Server, Login, Password marker `[encrypted]`, Role = Prop/Personal/Reserve; optional real account type distinct from Forex Hedged metadata as appropriate. Do not store passwords in argv/logs/source or durable plaintext. Existing Account Book paths and format remain compatible; model references cannot dangle silently. Full broker reads for unselected reserve require explicit authorized selection or an independently approved read path, not implicit switching.

## Model and strategy
| Command | Behavior |
|---|---|
| `mt5 model list`, `mt5 model create NAME --type twoside --prop 1 --personal 2 --strategy spike --symbol XAUUSD` | Model catalogue with stable ID/name/type/account mapping and risk/strategy refs. `single` one account (`--account`), `twoside` opposite legs, `mirror` same direction; use type semantics only where existing approved engine supports them; configuration can exist without execution |
| `mt5 model <ref> config`, `mt5 model <ref> status`, `mt5 model remove <ref>` | Persist validated config, display-only queries, no change to pending/running/reserved model; removal guarded; explicit mode and state |
| `mt5 model <ref> start --mode simulation\|dry-run`, `mt5 model <ref> stop` | Explicit, bounded model lifecycle through approved existing engine/preview; no actual order send or direct protective-gate bypass. Preserve recovery/receipts. If no approved implementation, return unsupported rather than fake running |
| `mt5 strategy list`, `mt5 strategy <ref> info\|config\|test` | Registry stable IDs/names, version/schema and actual capability; info/config/test independent of Account/Execution; offline tests/signal-only from fixtures/history; keep Immediate/Spike golden provenance |

Approved strategy catalogue names for discovery: `immediate`, `spike`, `range-breakout`, `failed-breakout`, `ma-pullback`, `manual`. Existing Immediate/Spike logic unchanged. Additional strategy semantics require precise approved specification and tests before advertising runnable implementation. Manual signal selection is display-only, never an implicit execution command. `demo`/`live` are future explicit execution modes under separate authorization and evidence; reject in this delivery. Simulation and dry-run cannot convert to authorized orders; use isolated ledgers, do not overwrite existing receipts.

Options: `--symbol`, `--timeframe`, `--volume`, `--prop`, `--personal`, `--account`, `--strategy`, `--type`, `--mode`, `--interval`, `--json`; strict types, reject unused/conflicting values; do not accept arbitrary raw executable/input. `--live` means live display only, not live trading. Preserve legacy flags and JSON schema independently. Document actual examples using safe simulated/demo-read context; no confidential identifiers.

rc2 extends the management presentation with `mt5 terminal start/stop --role ROLE --confirm-quiesced` (existing credential-backed systemd wrappers only, no automatic quiesce or trade enablement). Named offline twoside replay uses `model REF start --mode simulation --input FILE --run NAME`, explicit step/run/pause/resume/stop/report and no daemon. Single/twoside Immediate/Spike dry-run uses explicit synthetic signal snapshot, not broker dispatch. Other mappings remain unavailable rather than fabricated. See actual examples and privilege requirements in CLI-V2-IMPLEMENTATION.

## Implementation and verification
- Fresh process CLI can call bounded admin IPC or fixed argv where OS privilege requires it; no per-tick shell, extra process/bridge/Wine startup or CLI invocation by hot loop. Existing runtime UID, encrypted service helpers, dedicated allowlists and warm observers preserved; shared API layer without web dependency.
- Tests: command parsing/help/error schemas, missing/ambiguous references, read-only no mutation, empty/unknown/stale, real vs simulator labeling, admin privilege/env, lifecycle holds and exposure, account book secure/atomic states, config dependencies, offline model/strategy behavior, no broker sends, compatibility old CLIs, module boundaries, update/rollback. Fake adapters in tests only; demonstrate real balances only with authenticated status.
- Measure baseline and new overhead (p50/p95/p99/max, CPU/RSS, throughput, sample/time), before optimizations; report warm vs cold and simulator vs broker. Preserve current receipt durability and lock scope; no concurrency changes without fail-closed tests.
- Release gates in REMAINING-STAGES; v2.2 UI consumes same Core functions/contracts, initially localhost read-only status, then safeguarded config operations. No dashboard or network dependency for v2.1.

Mission 02: `mt5 account catalogue --json` reads the new role-free catalogue and saved slots; old account commands retain compatibility. See [Dashboard](DASHBOARD.md).

Mission 03 introduces `mt5 profile list --json` plus `profile activate BLUE_OR_YELLOW PHASE --confirm`, `prepare`, `bind`, `transfer`, `archive` (lowercase profile identifiers). Configuration only via shared root catalogue helper with compare-and-swap revisions. See [Dashboard](DASHBOARD.md); verified automatic advancement is a private settlement publisher, not a CLI action. Mission 04 a4 adds root-only local runtime sessions via the separate fixed `mt5-account engine` helper; `mt5 profile list --json` exposes the execution fence and last closed local balance. a5 allows distinct profile owner sessions and optional --profile blue|yellow on resume/close/resolve/finish; required when both are held. Profile listing includes runs and read-only route readiness. No public engine write route or external/mixed order authorization. [Profile execution](PROFILE-EXECUTION.md).

Mission 05 a6: shared read-only `mt5 monitor history|reports|services|performance|time|events --json`; `mt5 restore SOURCE DESTINATION` verifies and restores only into a new staging directory. See [Monitoring](MONITORING.md).

Mission 04 a7: root-only `mt5-account --machine engine pause --profile blue|yellow` requests pause of the held local foreground session. It does not assert empty exposure or authorize orders. See [Profile execution](PROFILE-EXECUTION.md).

Mission 04 a8: root-only `mt5-account --machine engine background-start PROFILE --market-role ROLE` (same pinned JSON stdin) and `background-resume --profile PROFILE` request fixed transient services. No autorestart. `mt5 profile readiness --json` adds observed binding evidence, not execution permission. Authenticated dashboard can request pause only.

Mission 04 a9: root-only `mt5-account --machine engine arm-web PROFILE --market-role ROLE` reads the pinned local spec on stdin without launch; authenticated management dashboard can consume the one-shot Start/Resume revision. `mt5 profile preflight PROFILE --json` verifies external mapped identities and current exposure read-only. No broker order authorization.

Mission 04 a10: no new public CLI or dashboard command; the private broker-only ownership and publication port is tested offline. External/mixed launch and existing permission gates remain unchanged.

### Owner-armed session controls
Use `mt5 profile readiness --json` to obtain the exact run ID and current revision. The following share the dashboard's fixed catalogue helper. Stale values or absent owner arm fail closed.

```bash
mt5 profile start blue --run-id RUN_ID --revision WEB_LAUNCH_REVISION --confirm
mt5 profile pause blue --run-id RUN_ID --revision SESSION_REVISION --confirm
mt5 profile resume blue --run-id RUN_ID --revision WEB_LAUNCH_REVISION --confirm
```

Root-only broker drain and reconciliation use `mt5-account --machine engine stop --profile blue` and `mt5-account --machine engine recover --profile blue --cycles 1`. No broker session can be armed under installed RC9.1 policy. See [Profile execution](PROFILE-EXECUTION.md).

Mission 02 supersedes the older RC9.1 restriction for profile sessions. Root dry-run show/on/off applies independently to the selected external identity for this boot. Generic observer reads remain protected. See [current operating contract](PROFILE-EXECUTION.md) and [strategy guide](ADD-STRATEGY.md).
