# Profile execution — Mission 02, develop/v2.2

## Current contract

One Full Automatic chain uses the two registered slots. MT5 trade_mode is metadata. The user selects the account. There is no separate execution path based on account type. All four combinations use the same entry policy, pair supervisor and phase rules.

| PROP | PERSONAL | Receipts |
|---|---|---|
| External | External | Two credential-backed MT5 lanes |
| External | mt5-linux | MT5 PROP and durable internal PERSONAL |
| mt5-linux | External | Durable internal PROP and MT5 PERSONAL |
| mt5-linux | mt5-linux | Two independent internal cash records |

Internal accounts use their own persisted cash and sampled authenticated quotes. No external position or native bracket exists for an internal leg. External positions can involve real money. Internal stops cannot execute during a feed/runtime outage. USD, XAUUSD, hedging, master permission, configured risk, independent clock evidence, validated tick offsets and role-specific managed terminals remain required where applicable. A disconnected account or stale receipt cannot prove closure.

## Owner operation after coordinated deployment

Do not reinstall over an existing host. Deploy the exact development SHA using [coordinated maintenance](COORDINATED-DEPLOYMENT.md), including the matching account adapter and Core. Check exposure, idle journals and backup first. No held profile or unresolved position may be rolled back. Stable installer remains unchanged.

1. Register accounts in the catalogue. Select each external account for the matching host role before assigning locked slots. An existing binding cannot be reassigned from under a slot. Verify login, server and account number. Select the active phase, lock both slots, then Prepare Chain.
2. Check both account services, ownership, effective profile dry run and time. Replace blue with yellow if needed. Readiness is configuration evidence only.
3. For each selected external role, the root command `mt5-account --machine dry-run ROLE off` grants new profile entries for that specific registered identity on this boot. ROLE is prop or personal. Use only after checking the actual account. It requires fresh authenticated empty exposure and never submits a trade. It is not a general permission for raw CLI or observer orders. A reboot or different binding invalidates the permission. Revoke before changing accounts. Both host and observer bridge files remain protected. The profile child builds an isolated in-memory execution config from verified bindings. The observer remains read-only. No password is passed in command arguments.
4. Use the existing owner-supplied config and arm-web for a single dashboard Start or Resume, or a root foreground session. Only start after checking all fields. A launch can submit orders. A failed submission is never resubmitted automatically. Local-only profiles still need a working market role. Example configuration fields are below.
5. During execution inspect both legs separately. Pause suppresses fresh entries while reconciliation continues. A profile containing an external account supports stop (drain), recover (no fresh entry) and explicit resolve after a verified rejection or partial execution. An existing held position can require protective exits during recovery. Stop is not immediate liquidation. Use the matching ledger's existing emergency halt before resolve. Do not retry unknown submissions, edit SQLite, clear holds or switch roles manually.
6. Verified phase success moves the active phase once. Bind its accounts and authorize its session separately. Blue/Yellow transfer uses the existing Continue action only after the originating fence is released. Open positions never transfer.

Read-only checks

```bash
mt5-account --machine engine status
mt5-account --machine dry-run prop show
mt5-account --machine dry-run personal show
mt5 profile readiness --json
mt5 profile preflight blue --json
mt5 time diagnose --json
```

Revoke new profile entries without clearing unresolved work

```bash
mt5-account --machine dry-run prop on
mt5-account --machine dry-run personal on
```

### Configuration contract

The owner JSON contains config, strategy, armed_at, daily_pairs, news_utc, news_valid_until, risk_percent and optionally personal_brackets. Use the existing normalized phase config with current session day, USD balances, exact symbol and instrument limits. Do not supply run_id, account aliases, role credentials, phase or exit policy. The supervisor pins those values. Use real UTC calendar validity, never a placeholder to bypass the news gate. Strategies currently supported for entry are immediate and spike. See [adding a strategy](ADD-STRATEGY.md).

### Recovery and evidence

The root journal reserves both catalogue IDs. A mixed pair uses the broker ledger for its chain, pair reservation and durable result. Its internal cash and order stay in profile-local. Only the matching owner can mutate that account. A missing internal receipt means no atomic local fill. An unknown external result stays reserved. Existing 5–30 second reconciliation checks, partial compensation, independent normal exits and emergency policy remain authoritative. Known failed pairs require closed history or committed internal cash receipts, verified empty exposure, matching balances and an unchanged halt generation. No failed pair earns phase credit. Unverifiable histories remain held. Core records the exact partial transport evidence separately and preserves the original response.

Root checks the Core outbox, commits the verified phase event, acknowledges the result digest, then releases the root fence. Core and internal SQLite commits are separate. A crash between acknowledgments replays the matching receipt, never entry. Retry finish for a finalizing journal. No unattended startup or automatic clock attestation was added.

### Security and operational follow-up

| Current behavior | Future hardening |
|---|---|
| Selected external accounts of any MT5 mode may be used | Review the authorized identity inventory and remove unused historical entries. The legacy policy key authorized_demo_identities still stores approved identities for compatibility. |
| Root profile permission lasts until revocation or reboot | Add optional timed expiry and an immutable owner grant audit. |
| A transient session receives the encrypted credentials for its external roles | Review per-role process isolation and host key storage before production use. |
| Dashboard requires local authentication and a one-use launch revision | Keep loopback-only exposure. Review sessions and credential rotation on the target host. |
| Internal exits depend on current authenticated quotes | Verify outage handling, clock attestation and recovery on the actual VPS before relying on automation. |

Offline evidence from benchmarks/mixed_ownership.py uses 5,000 warm dual-ledger checks with two Core holds and one cash owner. P50/P95/P99/max 0.0202/0.0472/0.1424/0.5666 ms, 38,548 checks/s, CPU 0.130 s, peak RSS 12,672 KiB. No broker latency, real order or VPS acceptance is claimed.

## Earlier milestones and command reference

The current contract above supersedes earlier single-route and demo-only limitations. The following notes describe earlier milestones.


This is an isolated **local cash-account** execution implementation, not broker order activation. The existing stable RC9.1 root profiles still require dry_run=true, and policy requires order_execution_authorized=false. The original broker execution policy, Time Manager, risk policy, credentials, and stable installer remain unchanged; a10 extends broker account ownership checks. Current launcher explicitly rejects external and mixed slots; it does not switch accounts or attempt to place any broker order.

## Ownership and execution

- One explicit owner foreground runtime session globally. Both slots must be locked in the active phase, with an attached prepared chain and two distinct registered internal USD accounts. A root-only durable ticket captures plan/chain/account IDs, phase, market-source identity, exact existing Chain configuration, risk percentage and a generated run ID. Root validates catalogue ownership under its configuration lock and never imports user-writable runtime code. The child runs as linux-mt5; the same trusted runtime-user boundary as the existing authenticated observer is assumed. The runtime package and OS account must not be tampered with.
- The fixed owner-only supervisor command is not in the catalogue sudo allowlist. It keeps a root supervisory lock across runtime and publication, while normal catalogue queries remain available. A held ticket (even after crash or bounded run) excludes profile movement/archive and the captured slots. The child takes a separate runtime file lock; no concurrent local writers. A persisted configuration digest and Chain fingerprint reject changed inputs on resume. The root journal records full tickets, final status and settlements; the runtime DB records per-leg receipts and actual cash.
- The runtime obtains verified XAUUSD candles and executable bid/ask/contract/grid from the existing warm account observer, one fixed read-only market RPC per iteration. No credential values or caller-supplied prices travel through the launcher. Market identity is pinned; stale, inconsistent, wrong-source or regressing quotes fail closed. Existing independent UTC and advancing offset validation remain mandatory for new entries. The market RPC may collect read-only offset samples if evidence is missing, never attests the host clock. Missing candles or entry-clock evidence do not prohibit an otherwise fresh, verified quote-backed local protective close.
- Chain, phase_policy, legacy Immediate/Spike and Coordinator are reused; the local port explicitly has routing local/local. No subprocess per entry. Cash bracket, instrument volume grid, existing configured risk percentage on both cash accounts and spread are checked; existing chain policy applies daily/session/news/target/multi-pair and equity gates. No new parameter defaults are introduced; the owner supplies existing phase configuration and calendar. Both sides have independent transactionally recorded entries and closures. Local fills use observed executable bid/ask, contract size, and closed cash P&L rounded to cents. Native broker orders, leverage/margin, commissions/swaps, off-feed market execution and guaranteed native brackets are **not implemented for local accounts**. Local brackets are evaluated when the engine observes a fresh quote; gap slippage and runtime/market downtime can prevent timely exits. No fabricated quote or broker receipt.
- Cash, order receipt and account open-pointer commit atomically in the isolated runtime state/profile-local/simulator.sqlite (shared Store filename, not the legacy account or broker ledger). Local pair reservation commits before either leg. An interrupted or uncertain pair never resends; local atomic absence of an entry receipt is provable rejection, and the same peer-rejection compensation is reused. Explicit owner resolve verifies both receipts, current empty local exposure and realized cash, then ends an incomplete/rejected pair without marking a pass. Existing broker recovery is unchanged.
- For a verified complete local phase, the runtime independently rereads both closed receipts, chain/pair settlement, exact pinned identities, actual empty local exposure and closed balances, and rechecks phase_policy.assess. The supervisor persists a finalizing record before calling the private root publisher. Publication and fence release are restart-idempotent. A pass advances one phase, or completes phase 3; no implicit next-phase execution. Manual transfer is available after the fence is released. Explicit finish after any completed pairs ends the run without a pass. Starting another executed run for the same chain/phase is refused (including transfer to another profile at that same phase); it cannot reset the original target using a changed balance. A different phase or genuinely new chain requires explicit owner action. The public catalogue cannot submit a settlement proof.

## Owner commands (development candidate only)

The foreground or transient background session is explicitly started by root. No boot autostart or automatic restart is installed; a9 allows root-armed local dashboard launch only. **Do not use these commands on existing stable deployments**. Inspect and validate the exact candidate first, then use the coordinated maintenance workflow. Root reads a JSON specification using the existing Chain input contract minus phase, run_id, account aliases and exit policy (all pinned by the supervisor), plus the existing configured risk_percent as a decimal string. The config must contain the actual current ledger balances, explicit volumes/grids and ISO trading day; calendar validity and armed_at must be valid Unix UTC seconds. See phase_policy.normalize, Chain and tests/test_profile_run.py; the test fixture is not a production config.

```bash
mt5-account --machine engine status
# After owner review of configuration, ledger, source and time evidence:
mt5-account --machine engine start blue --market-role prop --cycles 1 < owner-config.json
# Explicitly resume the same pinned ticket, not a new order replay:
mt5-account --machine engine resume --profile blue
# From a separate root shell, latch no fresh entry and drain a pending pair:
mt5-account --machine engine pause --profile blue
# Request no fresh entry and close a confirmed pending pair at fresh local quotes:
mt5-account --machine engine close --profile blue
# For a completely resolved rejected pair only:
mt5-account --machine engine resolve --profile blue
# Release an empty paused/finished ticket, or recover an interrupted publication:
mt5-account --machine engine finish --profile blue
```

a5 allows two foreground local runs with disjoint locked accounts. The global supervisor lock is shared during runtime and exclusive during maintenance; per-profile locks and root journal writes are serialized independently. --profile may be omitted only when exactly one run is held. A legacy single-run journal is read and written in its original shape; concurrent journals use schema 2. The account catalogue includes each held run and active-phase routing/host binding/ciphertext presence (not connectivity or trade permission).

With a positive --cycles, the session returns after that number of iterations; a pending pair holds the fence. Without it, the foreground runtime continues until terminal phase state or interruption. A paused/ended session never restarts automatically. A feed failure or interruption may leave exposure unresolved; inspect and explicitly resume/close/resolve, do not edit the database or root journal. If the owner account or runtime loses integrity, the root proof is not an independent security attestation. Foreground supervision is supported; a8 adds explicitly requested transient services, not automatic availability.

### a7 — safe foreground pause

A separate root shell can request pause for exactly one held profile, without taking its running supervisor lock. The request is idempotent and only changes a root-owned, read-only-to-runtime control marker in /run. The exact run ID and per-session token prevent stale or wrong-profile controls from authorizing entries. Missing, invalid or replaced marker, signal or unavailable/exited supervisor pidfd latches no new entry. Pending exposure continues reconciliation/protective exits at verified quotes; an already-dispatching pair may need the existing compensation path. Pause is a request, not proof of empty exposure; the dashboard displays intent, not confirmed session liveness. Only explicit owner resume creates a new token. No per-cycle process is spawned. A dead parent cannot authorize new entry through its pidfd, but the child may be killed by the OS or fail to reconcile; the execution fence remains durable and the owner must review it. No daemon or automatic restart is installed. Linux pidfd support is required for new entries; failure is fail-closed.

Offline gate benchmark: 5,000 warm marker checks plus pidfd polling, real temporary files and fixture ownership, on the development host. P50 0.022 ms, P95 0.071 ms, P99 0.496 ms, Max 3.201 ms; CPU 0.2085 s, wall 0.2085 s, peak process RSS 23,616 KiB. Saturated microbenchmark, not end-to-end entry latency, idle CPU, or connected VPS evidence. Tests cover two-profile scope, stale tokens, missing markers, supervisor exit, and pause with pending exposure.

### a8 — owner transient background supervision

Root can explicitly queue a fixed systemd transient unit per profile, independently of the SSH session. No new installed unit, enablement, automatic restart or order permission is added. Commands are for the coordinated a8 candidate only; the same pinned JSON input and time gates apply:

```bash
mt5-account --machine engine background-start blue --market-role prop < owner-config.json
mt5-account --machine engine background-resume --profile blue
mt5-account --machine engine status
mt5 monitor services --json
mt5 profile readiness --json
mt5-account --machine engine pause --profile blue
```

Submission receipt means requested, not running or verified. The fixed units are linux-mt5-profile-run-blue.service and linux-mt5-profile-run-yellow.service. Root holds the ticket before submission; one queued token is claimed under the supervisor/configuration locks before launch. A stale/restarted unit cannot claim the token again. A timeout/failure revokes that token but preserves the ticket; unresolved exposure retains the existing review fence. A pause before claim cannot permit fresh entries. Do not use systemctl stop/restart or reboot as a pause: the OS may terminate a pending reconciliation. The owner must explicitly review and resume or resolve after interruption; do not edit the journal.

The opt-in authenticated account-management dashboard can request pause using the profile, run ID and hashed session revision (compare-and-swap); it cannot launch/resume, close positions, publish settlements or authorize orders. Read-only mode still has no mutation route. Service inventory includes the two fixed units, and shared profile readiness adds verified observer snapshot and terminal ownership evidence for mapped external accounts, distinct from broker permission and exposure; no extra hot-path RPC. Missing/mismatched observer stays unverified.

Offline benchmark: 500 fresh marker creation/claim/removal cycles, real atomic temporary writes with file/directory fsync (fixture owner), P50 0.250 ms, P95 1.389 ms, P99 2.436 ms, Max 3.058 ms; CPU 0.211 s, wall 0.212 s, RSS 22,472 KiB. Control-plane only; no systemd launch, broker or VPS timing. Tests mock systemd submission and exercise durable ticket, duplicate claim, stale browser CAS, failed submission, pause and existing settlement. Actual systemd service lifecycle still requires owner VPS evidence.

### a9 — owner-armed dashboard Start / Resume and external preflight

Root can prepare an exact, pinned **local-only** ticket for the opt-in authenticated account-management dashboard without starting the engine:

```bash
mt5-account --machine engine arm-web blue --market-role prop < owner-config.json
mt5-account --machine engine status
mt5 profile preflight blue --json
```

The existing owner config is required, not browser input. Start consumes a durable launch revision before submission. Resume is offered only after a normal exposure-empty result with a new revision. Unknown submission, pending exposure, interrupted run, stale revision, or external route does not authorize web launch; root must explicitly review/reconcile. Background launch and pause use the existing fixed transient unit and supervisor/maintenance locks. No general subprocess permission, boot start, arbitrary web command, credential or order authorization is granted. The root catalogue entrypoint special-cases only engine-launch with strict schema; ordinary configuration requests keep their existing lock. Root launch also consumes any previous web revision.

On-demand external preflight verifies the selected catalogue record, host role, root encrypted credential binding and terminal path; the existing persistent role observers are queried in parallel for a fresh read-only exposure response with exact identity, ownership, protected mode and nonnegative position/order counts. Both external observations must still be fresh at publication. Local exposure is not probed, so mixed-route output is explicitly external-only. No account switch, lease, broker order, settlement or proof of trading authorization is created; current policy still blocks all external/mixed dispatch. Snapshot readiness and preflight are not a substitute for dispatch-time identity, risk or UTC gates.

Offline benchmark: 500 paired preflight projections with fixture responses and real thread scheduling, P50 0.377 ms, P95 0.927 ms, P99 1.760 ms, Max 28.182 ms; CPU 0.232 s, wall 0.256 s, RSS 11,264 KiB. No socket, Wine, broker or VPS timing. Tests cover stale/mismatched ownership, nonempty exposure, unbound credentials, one-shot dashboard grant, stale replay and failed submission. Real systemd and broker evidence still require owner acceptance.

## Deployment and next gate

The coordinated deployment gate rejects a held execution ticket, unresolved local ledger or concurrent profile supervisor. The new ledger is included in backup. Before any local runtime initializes its ledger, compatible older rollback can remove the additive helper files without touching account data. After local initialization, rollback to a version lacking the ledger contract is blocked; do not delete the ledger. Stable main/tag and installer entrypoint remain intact.

Still open: external and mixed operational lane identity binding to credential-backed terminals (read-only host mapping implemented), global external account ownership between pairs, owner-authorized broker execution/publisher wiring (management/phase_progress.py already verifies broker receipts), cross-backend local/broker risk and price contracts, actual transient systemd acceptance and external/mixed execution controls, all connected latency/partial/recovery tests and release approval. No real order or VPS modification was performed by A2.

## Evidence (offline)

150 independent local paired runs, each temporary SQLite DB with fixture market and actual Chain/Coordinator reservations, close receipts and verified proof. No RPC, Wine, MT5, or broker latency included. Nearest-rank percentiles, ms:

| Operation | P50 | P95 | P99 | Max |
|---|---:|---:|---:|---:|
| Entry including reservation | 3.315 | 6.141 | 8.486 | 25.543 |
| Settlement and proof | 1.753 | 4.187 | 6.646 | 10.517 |
| Local dispatch skew | 0.457 | 1.533 | 2.614 | 2.784 |

Wall 1.367s, process CPU 1.363s (~99.76% of one core under saturated fixture benchmark), peak RSS 27556 KiB, throughput 109.74 fixture runs/s including setup and cleanup. Not a connected or idle-resource measurement. Adapter tests exercise root execution fence, rejected external path, genuine local end-to-end pass and interrupted publisher replay; core tests cover independent exit, restart, stale/time gates, finite receipt and rejected-pair resolution. Existing broker fixtures run as regression. See exact commit CI separately.

### a10 — durable broker-only ownership and settlement port

Private `management/broker_profile_run.py` consumes a pinned broker/broker ticket with distinct catalogue IDs and aliases, exact configured login/server/terminal, existing configured risk percentage and explicit non-dry-run status. Requires a trusted entry gate and authenticated owned fresh exposure reader; no default allow. The existing root launcher still rejects external/mixed tickets and its credential-backed observer is read-only. This is not a new order API or changed permission.

The existing broker Store atomically pins the run and both account holds before entry. Holds persist between pairs, across process restart, and after phase settlement until private durable publication acknowledgment. Direct transport entry requires the exact reserved executor job; legacy account assignment/removal/mode or credential-reference edits, other entries, and coordinated deployment/rollback cannot proceed while held. Existing locks and reservation checks remain. No additional workers or processes per entry. Gate checked before new pair and immediately before dispatch; an already dispatching pair is not cancelled by pause. Pending pair reconciliation continues when authorization is withdrawn. A reserved but not dispatched uncertain pair stays held for review, never auto-replayed.

Final proof re-reads both closed broker jobs and exact transport acknowledgments, chain accounting, authenticated owned empty fresh exposure and matching actual balances and equity. It uses existing phase_progress verifier. Only a trusted, idempotent private publisher may acknowledge that exact settlement ID and release both holds atomically. Missing/mismatched acknowledgment leaves ownership intact. The root publisher/credential runner handshake, rejected/failed run release, recovery of partial acknowledgment, mixed backend, and connected acceptance are not wired; do not activate the port. No actual broker request was sent during development tests.

Offline benchmark: `PYTHONPATH=src python3 benchmarks/profile_broker_hold.py`, 5,000 warm SQLite checks per mode on one temporary ledger, with and without hold (same new code). P50/P95/P99/max 0.011/0.027/0.290/2.273 ms without hold; 0.016/0.041/0.368/2.350 ms with hold. CPU 0.116/0.152 s; peak RSS 12,544/12,672 KiB; saturated ~100% one core, throughput 43,105/32,992 checks/s. Not legacy baseline or order/worker/network latency or VPS idle consumption.

## Broker Runtime Integration — Mission 01, 2.2.0a10 development

Supersedes the a10 port-only description above. **No installed broker launch authorization.** The current root policy denies orders, profiles.validate and match_bridge enforce dry-run, and permitted rejects an enabled order policy. Changing a flag cannot activate this path. A separate owner-approved authorization and credential/observer contract is required before connected use. Never edit these files to bypass the gate.

The supervisor resolves two locked external IDs against selected host roles, encrypted role files, master profiles and credential bindings. Mixed slots fail closed. The fixed unprivileged systemd child receives two LoadCredentialEncrypted references. The existing read-only observer sockets supply parallel authenticated DEMO exposure. Each execution lane retains its own existing TerminalWorker implementation for the session, with managed attachment on each call. The observer never accepts order operations. No process launch per pair, new strategy, time override or risk change.

- Root start/resume or a one-use owner arm uses the same profile supervisor as local execution. Pause and supervisor loss suppress entry. Pending work still reconciles. A bounded session can return review with both holds intact.
- Root engine stop latches a no-entry drain for a running broker session. It does not force a position close. For a held session, engine recover reconciles without new entries. Unknown acknowledgments, rejected pairs and inconsistent records retain ownership for review. No automatic resubmission. Stop or recover after an interrupted request requires the same profile. No automatic restart.
- Final settlement verifies exact closed jobs, receipts, phase policy and empty owned accounts. Core persists the final state and result together, blocking further steps. Root records finalizing, rereads the matching Core result and advances only a verified pass. A root-owned acknowledgment of the entire result lets Core release both account holds atomically. Replaying finish after an interrupted acknowledgment is idempotent. Local balances are never populated from broker results. Phase selection advances automatically, but the next phase needs its own locked binding and owner authorization.
- Deployment and rollback remain coordinated owner operations. Keep stable v2.1.0 installed. Check engine status, current phase and both exposure reports before maintenance. Never remove a hold, replace the broker ledger or roll back over pending publication.

Offline measurements on Linux Python 3.12.16. Warm SQLite ownership checks (5,000 per mode) p50/p95/p99/max in ms without hold 0.0105/0.0154/0.0928/0.8299 and with hold 0.0157/0.0237/0.1163/0.5006. Throughput 73,297/52,205 per second, CPU 0.068/0.096 s, peak RSS 12,544/12,672 KiB. Warm pair simulator (500 samples after 10 warmups) entry 2.714/6.791/8.794/16.355 ms and lane skew 0.082/0.409/0.982/2.915 ms. Wall 2.852 s, CPU 2.773 s, 175 pairs/s, peak RSS 23,176 KiB. No connected latency or service acceptance inferred.
