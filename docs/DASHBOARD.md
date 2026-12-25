# Dashboard — 2.2.0a2 / Missions 01–02

The stable release and one-command installer remain v2.1.0. This development preview is not a stable v2.2 release. Read-only mode remains the default; explicit account-management mode changes configuration only, not trading state.

## Mission 01 — stages 1–4 (V39 integration)

Design reference: owner-provided `overview39(1).html` and 58-point Overview mission; later owner changes override the prototype. The original source wrapper included synthetic market/clock/chain/financial state and independent iframe contexts. The packaged dashboard reuses the V39 CSS and three-column shell, original left navigation, profile/phase selectors, resizable columns and collapsible panels; **does not execute or ship the prototype runtime**. Its static HTML, CSS and JavaScript are separate package assets. No added runtime dependency.

- PERSONAL left, center market/session/planned-trade panels, PROP right; compact header, lock layout and bottom status bar. Settings submenu remains in the left sidebar; History & Reports combined; Models and Risk Manager under Strategies; positions/orders under Accounts.
- Exactly two view profiles: `profile Yellow` and `profile Blue`. Three exclusive phase views per profile, independently remembered in the browser page. Full Automatic selected; other modes disabled. All execution actions are unavailable in this read-only delivery. Profile/phase selection is **not** persistent activation or an account assignment. The real host currently exposes global PROP/PERSONAL bindings; each balance/ownership panel explicitly labels this distinction. Unassigned slots display no fictitious balance or account. Missing market/session/chain/history data stays unavailable.
- The existing local server and shared management module remain authoritative: status snapshots, services, clock evidence, protected account/model catalogue and strategy capability; an on-demand configured risk-policy read uses the existing service. No broker live polling, new worker, order route, role reassignment or credential interface. Existing API compatibility maintained; catalogue table omits permanent-role fields pending independent account migration. Browser status polling is single-flight, visibility-aware; HTTP timing is not execution latency.
- Next mission (5–9): independent account catalogue (no account-level role), add/edit/remove/create internal account under server `mt5-linux`, account selection/lock in each phase slot, safe migration of existing global bindings, distinct credentials and conflict prevention. No mutation implemented in Mission 01. Later stages: one active phase per profile, manual phase selection and safe automatic advancement after validated target; owner-directed cross-profile continuation with history and no conflicting exposure. Full Automatic only; preserve existing strategy/risk rules and owner-controlled execution authorization. Account type is not an execution mode. Do not silently relax the current stable runtime's protected gates.

## Mission 02 — stages 5–9 (account catalogue and planning slots)

- The new root-owned catalogue contract has no account Role field. Existing external records, numbers, login/server bindings and ciphertext are reused, with no reset or re-encryption during migration. The old text-file Role setup hint remains for compatibility/rollback only (new external records use Reserve as a compatibility placeholder); host binding is separate read-only information, not profile allocation. Existing stable profiles are checked for matching identity, never auto-assigned to Blue/Yellow.
- Account Catalogue has Add, Edit and Remove. Identity is immutable: register a new account for a different login/server. Active, historical, model- or slot-referenced records cannot be retired; protected records permit name edits only. Retired IDs/credentials are retained. The API never accepts role, trade permission, or raw execution commands.
- Create Account creates a durable internal account number and opening balance (USD/EUR/GBP, decimal cents). Then Add Account → server type mt5-linux → choose that number. This is a local account, not a broker login; no MT5 credential or fabricated broker verification. Its independent ID is local:<login>; opening balance is not live equity or a trade ledger. Internal records remain separately stored to allow stable rollback without breaking the legacy account book. No internal order execution yet.
- Overview has a draggable account palette and selectable PROP/PERSONAL slots per profile/phase. Assign, clear, lock and unlock persist in root-only /etc/linux-mt5/account-book/dashboard-v2.json, with atomic write, shared admin lock and slot revision compare-and-swap. One ID cannot be assigned to more than one of the twelve slots; moving to another phase/profile requires explicit unlock and clear. This conservative policy is until Mission 03 introduces active-phase/chain transitions. No broker roles switched, no observers restarted, no execution permission granted. A locked slot is a configuration lock, not proof of broker exposure or connection. The legacy selector/retirement guard respects existing new slot references. Legacy CLI retains existing semantics; new mt5 account catalogue --json reads role-free configuration including local IDs through the same helper.
- Only authenticated matching warm observer snapshots can supply broker balances. Unselected external accounts remain explicitly unverified; no automatic terminal/login switching. Real operational phase activation, broker slot reconciliation, internal execution ledger and connected exposure checks at execution transition belong to later missions.

### Enable account management (owner only)

The default source preview still works with the stable installed helper, read-only. For mutations, first deploy the reviewed exact a2 SHA via [coordinated deployment](COORDINATED-DEPLOYMENT.md), including preflight, fresh verified empty exposure, quiesce/backup and post-start checks. Do not copy individual root scripts from a runtime-user writable checkout. With the new root-owned installed adapter present, an administrator may explicitly authorize **only** the exact fixed helper command with visudo (no wildcards, no shell, no general passwordless sudo):

```sudoers
linux-mt5 ALL=(root) NOPASSWD: /usr/local/sbin/mt5-account --machine catalogue-v2
```

Use a dedicated /etc/sudoers.d/linux-mt5-catalogue file edited using visudo -f; validate with visudo -c. This grants the dedicated runtime UID catalogue configuration access, not broker/terminal selection commands. Other processes running as that UID share this permission; use the existing private runtime account/SSH tunnel. Remove the rule before rollback or if disabling catalogue administration. No installer automatically installs this optional permission. Credentials submitted in the private authenticated browser session reach the root adapter over stdin and are host-encrypted; no password in argv, logs, responses, local/session storage or metadata file. Only use the loopback SSH tunnel. Do not expose the port publicly. The token grants access to configuration when enabled; protect it like a credential.

```bash
PYTHONPATH=src python3 -m linux_mt5.dashboard --port 8765 --manage-accounts
```

The account-management mode adds GET/POST /api/accounts. POST requires a matching Origin, bearer token, bounded JSON and an explicit allowlisted action. Unknown routes, account identity changes, ambiguous IDs and stale slot revisions fail closed. No management writes occur in default mode. Existing read-only routes remain compatible.

## Run (development checkout only)

As the existing linux-mt5 runtime user, in a readable develop/v2.2 checkout:

```bash
PYTHONPATH=src python3 -m linux_mt5.dashboard --port 8765
```

From your workstation, use an existing authorized SSH account and local forwarding:

```bash
ssh -N -L 8765:127.0.0.1:8765 user@your-vps
```

Open the URL printed by the dashboard (including the private fragment token) in the workstation browser. Do not copy the token into public logs. Ctrl+C stops the preview. Each process generates a new token. The browser removes the fragment from its address bar and keeps the token in tab session storage; reload remains authenticated until a server restart. No firewall opening, reverse proxy, VNC or root execution required. Do not expose the port publicly. Browser and forwarded port must match.

## Default read-only API

- GET /api/status: cached observer account snapshots, balance/equity, freshness, terminal ownership, observer/watchdog states and clock evidence.
- GET /api/catalogue: account catalogue (no login/server/credential fields), model metadata and strategy capability. Existing helper permissions are unchanged; unavailable catalogues are explicitly labelled, not treated as empty.
- GET /api/risk: configured host risk percent and evaluation flag only, from the existing CLI service; no entry evaluation or permission.
- All JSON routes require the ephemeral Bearer token; static assets do not expose data. Responses use schema 2.2, no-store, same-origin CSP, strict host/origin checks. No mutating route in default mode. No credentials or live broker requests in default mode.
- Browser status polling every five seconds when visible, one outstanding request; shared server cache throttles repeated queries. Catalogue loaded manually. Cached snapshots can be stale; no unknown state becomes a verified state. No background query when dashboard is unused.

## Remaining

Mission 01 visual/source preview accepted by owner. Mission 02 adds durable account configuration, not operational profile activation, market/history integration or execution. The new account controls need exact-SHA VPS acceptance; no real browser layout check was possible in the local executor. Tests cover packaged HTML constraints, real HTTP projections and Node-based interaction contract (not a browser rendering).

Remaining settings/configuration design, complete error/refresh acceptance and performance measurements on VPS, full integration and owner acceptance before v2.2.0. Token access is a local preview mechanism, not a public multi-user authentication system. Existing SSH authentication handles remote transport. No real trading authorization.

## Local test and measurement

Initial preview: 532 core tests (531 pass, one real-systemd skip), 86 adapter tests pass. Focused HTTP/projection tests verify token/host/origin, no mutation routes, cached reads, stale evidence, redaction and generic failures.

Synthetic loopback HTTP microbenchmark, 500 sequential authenticated requests to cached fixture through a real local HTTP server: P50 0.461 ms, P95 0.667 ms, P99 0.831 ms, max 1.354 ms, throughput 2065/s. Client + server in one Python process, wall 0.242 s, CPU 0.269 s (111% of one core under saturated artificial load), peak RSS 22272 KiB. This isolates HTTP/presentation overhead only; it is not connected MT5, real order latency, normal polling CPU or a before/after hot-path benchmark. Owner VPS measurements and real browser acceptance remain pending.

Mission 01 local verification: 535 core tests (534 passed, one real-systemd skip); 86 account-adapter tests passed. Seven dashboard tests include dependency-free Node DOM interaction checks, HTML structural/CSP compatibility and HTTP authentication/error/projection checks. Wheel built without network/build isolation and contains all three V39 assets. No browser binary was available in the executor; this is not visual acceptance. Owner VPS acceptance and exact-SHA CI are separate.

Repeat of the earlier 500-request authenticated cached-fixture loopback microbenchmark (client and server in one process): P50 0.420 ms, P95 0.688 ms, P99 0.852 ms, Max 1.701 ms; wall 0.222 s, CPU 0.243 s (109% under saturated artificial load), peak RSS 22912 KiB, throughput 2247/s. These are HTTP fixture costs, not connected account, browser or trading latency. No trading path changes in this mission.

### Mission 02 local evidence

537 core tests (536 passed, one real-systemd skip); 92 account-adapter tests passed. V39 DOM harness and HTTP authentication/allowlist tests passed; role-free projection, ciphertext-only registration, internal two-step lifetime, preserved legacy binding, locked-slot conflicts, stale revision, retirement and additive rollback fixtures passed. Mission 01 exact-SHA CI also completed successfully (runs 51809841612 and 51809841632). Mission 02 CI and VPS evidence must be verified separately; no connected order or terminal-switch test was performed.

Direct catalogue fixture microbenchmark (temporary filesystem, existing book fixture; no subprocess, network, sudo, encryption or broker I/O; mock admin with atomic replacement and file/directory fsync for writes): 500 lists P50 0.126 ms, P95 0.361, P99 0.565, Max 1.298; 100 lock/unlock updates P50 0.259 ms, P95 0.561, P99 0.767, Max 1.654. Saturated single-process CPU approximately 99.8%, peak RSS 22920 KiB. These are isolated management costs, not VPS or trading latency. No new I/O in trading hot paths.
