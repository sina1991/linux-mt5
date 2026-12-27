# Full Automatic · PROP and PERSONAL

## Current contract

One Full Automatic chain uses the two registered slots. MT5 trade_mode is metadata. The user selects the account. There is no separate execution path based on account type. All four combinations use the same entry policy, pair supervisor and phase rules.

| PROP | PERSONAL | Receipts |
|---|---|---|
| External | External | Two credential-backed MT5 lanes |
| External | mt5-linux | MT5 PROP and durable internal PERSONAL |
| mt5-linux | External | Durable internal PROP and MT5 PERSONAL |
| mt5-linux | mt5-linux | Two independent internal cash records |

Internal accounts use their own persisted cash and sampled authenticated quotes. No external position or native bracket exists for an internal leg. External positions can involve real money. Internal stops cannot execute during a feed/runtime outage. USD, XAUUSD, hedging, master permission, configured risk, validated tick offsets and role-specific managed terminals remain required where applicable. A disconnected account or stale receipt cannot prove closure.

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


[Earlier command examples and offline evidence](https://github.com/sina1991/linux-mt5/blob/24b225f9266eb5ebcc5dd96fa481b36756956b89/docs/PROFILE-EXECUTION.md#earlier-milestones-and-command-reference)
