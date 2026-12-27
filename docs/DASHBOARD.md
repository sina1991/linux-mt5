# Dashboard — 2.2.0

**2.3.0a1 · develop/v2.3** — [30nA shared login](SHARED-LOGIN.md) adds optional owner-only read access via a systemd socket. Local access remains independent. VPS acceptance pending. Release information below applies to 2.2.0.

[v2.2.0 software distribution](RELEASE-2.2.md) · VPS acceptance pending. Public main remains on v2.1.0. Use the tagged installer for this version.

[Mission 03 · owner VPS acceptance](VPS-ACCEPTANCE.md) — Pending host evidence. Candidate installer accepts verified registered MT5 modes 0–2. The audit adapter routes M1 and clock reads to the worker. Dashboard Positions & Orders uses authenticated host snapshots on demand. Coordinated deployment checks packaged web assets.

Start ~/.local/bin/mt5-dashboard as linux-mt5. Default mode is read-only. Management mode is privileged. See PROFILE-EXECUTION.md for the current launch and pause controls.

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
- Overview has a draggable account palette and selectable PROP/PERSONAL slots per profile/phase. Assign, clear, lock and unlock persist in root-only /etc/linux-mt5/account-book/dashboard-v2.json, with atomic write, shared admin lock and slot revision compare-and-swap. One ID cannot be assigned to more than one of the twelve slots; moving to another phase/profile requires explicit unlock and clear after the old planning chain detaches from its captured pair. Mission 03 adds guarded chain transitions without auto-switching broker accounts. No broker roles switched, no observers restarted, no execution permission granted. A locked slot is a configuration lock, not proof of broker exposure or connection. The legacy selector/retirement guard respects existing new slot references. Legacy CLI retains existing semantics; new mt5 account catalogue --json reads role-free configuration including local IDs through the same helper.
- Only authenticated matching warm observer snapshots can supply broker balances. Unselected external accounts remain explicitly unverified; no automatic terminal/login switching. Real operational phase activation, broker slot reconciliation, internal execution ledger and connected exposure checks at execution transition belong to later missions.

### Enable account management (owner only)

The default source preview still works with the stable installed helper, read-only. For mutations, first deploy the reviewed exact a3 SHA via [coordinated deployment](COORDINATED-DEPLOYMENT.md), including preflight, fresh verified empty exposure, quiesce/backup and post-start checks. Do not copy individual root scripts from a runtime-user writable checkout. With the new root-owned installed adapter present, an administrator may explicitly authorize **only** the exact fixed helper command with visudo (no wildcards, no shell, no general passwordless sudo):

```sudoers
linux-mt5 ALL=(root) NOPASSWD: /usr/local/sbin/mt5-account --machine catalogue-v2
```

Use a dedicated /etc/sudoers.d/linux-mt5-catalogue file edited using visudo -f; validate with visudo -c. This grants the dedicated runtime UID catalogue configuration access, not broker/terminal selection commands. Other processes running as that UID share this permission; use the existing private runtime account/SSH tunnel. Remove the rule before rollback or if disabling catalogue administration. No installer automatically installs this optional permission. Credentials submitted in the private authenticated browser session reach the root adapter over stdin and are host-encrypted; no password in argv, logs, responses, local/session storage or metadata file. Only use the loopback SSH tunnel. Do not expose the port publicly. The token grants access to configuration when enabled; protect it like a credential.

```bash
PYTHONPATH=src python3 -m linux_mt5.dashboard --port 8765 --manage-accounts
```

The account-management mode adds GET/POST /api/accounts. POST requires a matching Origin, bearer token, bounded JSON and an explicit allowlisted action. Unknown routes, account identity changes, ambiguous IDs and stale slot revisions fail closed. No management writes occur in default mode. Existing read-only routes remain compatible.

### Release a registered terminal

In the local dashboard launched with `mt5-dashboard --manage-accounts`, open **Accounts → Account Catalogue → Terminal lifecycle**. Select **Release terminal** for PROP or PERSONAL to stop the managed process, or **Start terminal** to start it. Use the existing maintenance workflow to pause writers, observers and the watchdog first. The credential-backed stop checks broker exposure and pending local work. Wait for confirmed stop before assuming the executable is free.

The command-line equivalent is `mt5 terminal release --role personal --confirm-quiesced` as the runtime user. Release keeps the registered account and role binding. Use the existing guarded `mt5 account select <ref> personal` workflow to replace a broker binding while its current terminal can verify exposure. Use the dashboard's account catalogue to add a new record or retire an eligible unused record. Referenced or active records remain protected.

The Shared Login dashboard remains a read-only viewer for users with project access. Lifecycle controls are available on the authenticated loopback dashboard.

## Mission 03 — stages 10–15 (profiles, phases and chain planning)

- Exactly `profile Blue` and `profile Yellow`. Both have phases 1–3 and exactly one saved active phase (initially 1). A phase/tab view changes only presentation; **Activate Phase** is an explicit confirmed configuration change. Full Automatic is the only mode in the saved contract; the other three mode buttons remain disabled. No mode or activation grants trading permission.
- Each phase has its own existing locked account slots, policy defaults read directly from the unchanged Core phase policy (8/5/6% target defaults), and scoped configuration history. These are policy defaults, not fabricated balances or actual executed trades. Independent strategy execution and financial reports remain for later missions.
- **Prepare Chain** binds two locked, unique account IDs in the active phase and creates a durable chain ID. It does not start trading. The captured slot pair cannot be unlocked, cleared or reassigned while attached. **Activate Phase** or **Continue in Blue/Yellow** retains that chain ID and records the explicit manual transition, never records a verified pass. A transfer requires a free destination profile, to the same or immediately following phase; the source remains with exactly one selected active phase but no attached chain. The destination may be awaiting accounts; after moving, the old slots can be unlocked/cleared and reused. **Bind Locked Accounts** captures the new pair; **Archive Plan** preserves history. No concurrent duplicate chain or account allocation.
- The root-only file /etc/linux-mt5/account-book/profile-plans-v1.json is separate from the Mission 02 catalogue (no schema rewrite or credential change). One atomic fsynced commit per transition stores state and ordered events together. Shared admin configuration lock plus both catalogue and profile revision checks reject stale operations; active captured bindings must match slots on every read. No record is removed from the history; at 10,000 events explicit archival/storage migration is required instead of truncation. Wall timestamps are audit metadata, not trusted trading time.
- The private publisher `profile_plan.advance_verified` implements actual automatic phase selection: after independently validated TARGET_REACHED it advances 1→2→3, and after phase 3 retains phase 3 active, archives the completed chain and detaches it. A missing next-phase pair yields awaiting_accounts, not an execution start. Settlement IDs reject conflicting replay and preserve prior verified-pass history. Manual activation is never a financial pass. The private Core adapter `management.phase_progress.verified_receipt` matches pinned config/fingerprint, committed broker chain and pair settlement, closed legs, fresh authenticated empty exposure and balances, and re-evaluates existing phase policy. It accepts no browser-reported balances/targets. The publisher is not exposed over HTTP or CLI. **Stage 4 must wire the operational engine run IDs, settlement fence and trusted transport to this publisher; no existing live order path invokes it in a3.** Internal account execution/settlement verifier also belongs to Stage 4. No terminal binding or trade permission changes.
- The existing fixed catalogue-v2 helper and narrow sudo rule remain unchanged. The GET /api/accounts response includes profile_plan and phase_policy; POST /api/accounts allows only five profile configuration actions, not verification or settlement submission. UI shows active vs viewed phase, configuration chain ID, lock protection, transfer and scoped events under History & Reports. The original Start Chain/Next Trade/Reset/Exit trading controls remain disabled.
- CLI consumes the same helper. Example (after authorized adapter deployment and scope permission):

```bash
mt5 profile list --json
mt5 profile activate blue 2 --confirm
mt5 profile prepare blue --confirm
mt5 profile transfer blue yellow 3 --confirm
mt5 profile bind yellow --confirm
mt5 profile archive yellow --confirm
```

These are configuration operations; prepare/bind require both account slots locked. No execution rights are granted. A direct profile status read is safe; never infer broker connection from planning status. Refresh the dashboard to see saved phase changes; no new background broker or helper polling.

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

Mission 01 visual/source preview accepted by owner. Mission 02 adds durable account configuration; Mission 03 adds persistent active configuration and planning-chain transitions, not connected execution or financial history. The new controls need exact-SHA VPS acceptance; no real browser layout check was possible in the local executor. Tests cover packaged HTML constraints, real HTTP projections and Node-based interaction contract (not a browser rendering).

Remaining settings/configuration design, complete error/refresh acceptance and performance measurements on VPS, full integration and owner acceptance before v2.2.0. Token access is a local preview mechanism, not a public multi-user authentication system. Existing SSH authentication handles remote transport. No real trading authorization.

## Local test and measurement

Initial preview: 532 core tests (531 pass, one real-systemd skip), 86 adapter tests pass. Focused HTTP/projection tests verify token/host/origin, no mutation routes, cached reads, stale evidence, redaction and generic failures.

Synthetic loopback HTTP microbenchmark, 500 sequential authenticated requests to cached fixture through a real local HTTP server: P50 0.461 ms, P95 0.667 ms, P99 0.831 ms, max 1.354 ms, throughput 2065/s. Client + server in one Python process, wall 0.242 s, CPU 0.269 s (111% of one core under saturated artificial load), peak RSS 22272 KiB. This isolates HTTP/presentation overhead only; it is not connected MT5, real order latency, normal polling CPU or a before/after hot-path benchmark. Owner VPS measurements and real browser acceptance remain pending.

Mission 01 local verification: 535 core tests (534 passed, one real-systemd skip); 86 account-adapter tests passed. Seven dashboard tests include dependency-free Node DOM interaction checks, HTML structural/CSP compatibility and HTTP authentication/error/projection checks. Wheel built without network/build isolation and contains all three V39 assets. No browser binary was available in the executor; this is not visual acceptance. Owner VPS acceptance and exact-SHA CI are separate.

Repeat of the earlier 500-request authenticated cached-fixture loopback microbenchmark (client and server in one process): P50 0.420 ms, P95 0.688 ms, P99 0.852 ms, Max 1.701 ms; wall 0.222 s, CPU 0.243 s (109% under saturated artificial load), peak RSS 22912 KiB, throughput 2247/s. These are HTTP fixture costs, not connected account, browser or trading latency. No trading path changes in this mission.

### Mission 02 local evidence

537 core tests (536 passed, one real-systemd skip); 92 account-adapter tests passed. V39 DOM harness and HTTP authentication/allowlist tests passed; role-free projection, ciphertext-only registration, internal two-step lifetime, preserved legacy binding, locked-slot conflicts, stale revision, retirement and additive rollback fixtures passed. Mission 01 exact-SHA CI also completed successfully (runs 51809841612 and 51809841632). Mission 02 CI and VPS evidence must be verified separately; no connected order or terminal-switch test was performed.

Direct catalogue fixture microbenchmark (temporary filesystem, existing book fixture; no subprocess, network, sudo, encryption or broker I/O; mock admin with atomic replacement and file/directory fsync for writes): 500 lists P50 0.126 ms, P95 0.361, P99 0.565, Max 1.298; 100 lock/unlock updates P50 0.259 ms, P95 0.561, P99 0.767, Max 1.654. Saturated single-process CPU approximately 99.8%, peak RSS 22920 KiB. These are isolated management costs, not VPS or trading latency. No new I/O in trading hot paths.

### Mission 03 local microbenchmark

Direct management fixture, temporary filesystem and atomic fsynced profile writes, no sudo/subprocess/broker: 500 lists P50 0.086 ms, P95 0.230, P99 0.415, Max 1.742; 100 manual activations P50 1.139 ms, P95 2.923, P99 3.509, Max 3.606. Saturated single-process CPU ~99.7%, peak RSS 23732 KiB. No new trading-path IO; these are planning costs, not VPS/execution latency.

Mission 03 local verification: 543 core tests (542 passed, one real-systemd skip); 98 account-adapter tests passed. Profile tests cover restart/reload, one active phase per profile, manual/automatic distinction, duplicate occupancy and protected slot rejection, stale revisions, cross-profile chain identity, waiting/binding/archiving, verified pass sequence/replay and rollback-preserved profile data. Core receipt tests reject stale/open/dry/unmatched exposure, pending/partial settlement and a false passed marker; HTTP rejects public settlement submission. V39 DOM harness confirms view-only selection separate from active phase; not a visual browser test. No actual broker execution or VPS profile changes by developer. Exact a3 CI and owner acceptance remain separate.

## Mission 04 a4 — local execution foundation

See [Profile execution](PROFILE-EXECUTION.md) for executable owner-only runtime contract, limitations and evidence. Dashboard remains independent: execution fence shown in active profile, management transitions disabled for the held chain, local balances distinguish opening/held/last closed. No dashboard order/start route or external/mixed execution permission.

## Mission 05 a6

See [Monitoring](MONITORING.md). History & Reports and the existing four settings screens now expose shared read-only management telemetry. Owner lifecycle and staged recovery use CLI, with no new web mutation route.

### a8 execution control
The opt-in authenticated account management mode permits only revision-bound Pause Entries for a held run; the server verifies the exact session revision. No launch, resume, order, close or settlement mutation. Fixed background service status is available under Services; route readiness shows authenticated observer/ownership blockers separately from broker authorization.

### a9 execution control
Start/Resume is enabled only for an explicitly root-armed local ticket, with a durable one-shot launch revision. No arbitrary configuration, external account execution, close or settlement mutation. Unknown submission or pending exposure requires root review.

## Frontend اتصال به API نسخهٔ نصب‌شده

شاخهٔ `develop/dashboard` روی قرارداد JSON نسخهٔ ۲٫۲ نامزد نصب‌شدهٔ `7344ce4` کار می‌کند. Overview وضعیت هر دو نقش را مستقل نشان می‌دهد. Accounts، Strategy Catalogue و Models هنگام باز شدن کاتالوگ را بارگیری می‌کنند. Risk Manager، Positions & Orders و صفحات پایش از مسیرهای خواندنی موجود استفاده می‌کنند. Services هم وضعیت واحدها و هم metadata مجاز رویدادها را می‌خواند. در Shared Login خواندنی، کاتالوگ از `/api/catalogue` می‌آید. `/api/accounts` فقط هنگامی فراخوانی می‌شود که سرور قابلیت مدیریت مالک را اعلام کند. تنظیمات حساب و مدیریت محلی همچنان پشت گزینهٔ مجاز موجود هستند.

نمودار `GET /api/chart` آخرین کندل‌های بستهٔ XAUUSD M1 را از مسیر خواندنی `bars_m1` در همان Workerهای PROP و PERSONAL می‌گیرد. فیلتر تازگی تیکِ `engine_market` برای نمایش کندل بسته به کار نمی‌رود. در تعطیلی بازار زمان آخرین کندل دیده می‌شود. داده‌ها از Worker، جدا برای هر نقش و بدون اطلاعات حساب به مرورگر می‌رسند. آزمون قیمت تازه تا بازگشایی بازار به تعویق می‌افتد. برای نمایش بازه‌های session و آمادگی ورود همچنان قرارداد خواندنی زمان و وضعیت اعتبارسنجی هر نقش لازم است. کنترل‌های عملیاتی مالک از [Shared Login مدیریتی](SHARED-LOGIN.md#مدیریت-مالک-در-shared-login) استفاده می‌کنند.

آزمون متمرکز HTTP و DOM با پاسخ آزمایشی برای PERSONAL و PROP، هر دو شیوهٔ ورود، بارگیری خودکار کاتالوگ و نمایش جداگانهٔ inventory ناموجود و خالی اجرا شد. نسخهٔ نصب‌شده پیش‌تر با Dry Run روشن و Trading Authorization خاموش روی VPS پذیرفته شده بود. اتصال مرورگری همین تغییرات Frontend به حساب‌های واقعی پس از نصب بستهٔ دارایی‌ها هنوز آزموده نشده است.
