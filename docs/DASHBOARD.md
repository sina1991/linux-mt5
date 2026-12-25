# Dashboard — 2.2.0a1 / Mission 01

The stable release and one-command installer remain v2.1.0. This source preview is not a stable v2.2 release, is not installed as a service, and does not change account or trading state.

## Mission 01 — stages 1–4 (V39 integration)

Design reference: owner-provided `overview39(1).html` and 58-point Overview mission; later owner changes override the prototype. The original source wrapper included synthetic market/clock/chain/financial state and independent iframe contexts. The packaged dashboard reuses the V39 CSS and three-column shell, original left navigation, profile/phase selectors, resizable columns and collapsible panels; **does not execute or ship the prototype runtime**. Its static HTML, CSS and JavaScript are separate package assets. No added runtime dependency.

- PERSONAL left, center market/session/planned-trade panels, PROP right; compact header, lock layout and bottom status bar. Settings submenu remains in the left sidebar; History & Reports combined; Models and Risk Manager under Strategies; positions/orders under Accounts.
- Exactly two view profiles: `profile Yellow` and `profile Blue`. Three exclusive phase views per profile, independently remembered in the browser page. Full Automatic selected; other modes disabled. All execution actions are unavailable in this read-only delivery. Profile/phase selection is **not** persistent activation or an account assignment. The real host currently exposes global PROP/PERSONAL bindings; each balance/ownership panel explicitly labels this distinction. Unassigned slots display no fictitious balance or account. Missing market/session/chain/history data stays unavailable.
- The existing local server and shared management module remain authoritative: status snapshots, services, clock evidence, protected account/model catalogue and strategy capability; an on-demand configured risk-policy read uses the existing service. No broker live polling, new worker, order route, role reassignment or credential interface. Existing API compatibility maintained; catalogue table omits permanent-role fields pending independent account migration. Browser status polling is single-flight, visibility-aware; HTTP timing is not execution latency.
- Next mission (5–9): independent account catalogue (no account-level role), add/edit/remove/create internal account under server `mt5-linux`, account selection/lock in each phase slot, safe migration of existing global bindings, distinct credentials and conflict prevention. No mutation implemented in Mission 01. Later stages: one active phase per profile, manual phase selection and safe automatic advancement after validated target; owner-directed cross-profile continuation with history and no conflicting exposure. Full Automatic only; preserve existing strategy/risk rules and owner-controlled execution authorization. Account type is not an execution mode. Do not silently relax the current stable runtime's protected gates.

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

## Read-only API

- GET /api/status: cached observer account snapshots, balance/equity, freshness, terminal ownership, observer/watchdog states and clock evidence.
- GET /api/catalogue: account catalogue (no login/server/credential fields), model metadata and strategy capability. Existing helper permissions are unchanged; unavailable catalogues are explicitly labelled, not treated as empty.
- GET /api/risk: configured host risk percent and evaluation flag only, from the existing CLI service; no entry evaluation or permission.
- All JSON routes require the ephemeral Bearer token; static assets do not expose data. Responses use schema 2.2, no-store, same-origin CSP, strict host/origin checks. No mutating route. No credentials or broker requests from the dashboard itself.
- Browser status polling every five seconds when visible, one outstanding request; shared server cache throttles repeated queries. Catalogue loaded manually. Cached snapshots can be stale; no unknown state becomes a verified state. No background query when dashboard is unused.

## Remaining

Mission 01 does not establish operational profile state, market/history connection, account creation or execution. The user must review the visual result on the actual VPS; no real browser layout check was possible in the local executor. Tests cover packaged HTML constraints, real HTTP projections and Node-based interaction contract (not a browser rendering).

Authenticated settings/configuration mutation design, complete error/refresh acceptance and performance measurements on VPS, full integration and owner acceptance before v2.2.0. Token access is a local preview mechanism, not a public multi-user authentication system. Existing SSH authentication handles remote transport. No real trading authorization.

## Local test and measurement

Initial preview: 532 core tests (531 pass, one real-systemd skip), 86 adapter tests pass. Focused HTTP/projection tests verify token/host/origin, no mutation routes, cached reads, stale evidence, redaction and generic failures.

Synthetic loopback HTTP microbenchmark, 500 sequential authenticated requests to cached fixture through a real local HTTP server: P50 0.461 ms, P95 0.667 ms, P99 0.831 ms, max 1.354 ms, throughput 2065/s. Client + server in one Python process, wall 0.242 s, CPU 0.269 s (111% of one core under saturated artificial load), peak RSS 22272 KiB. This isolates HTTP/presentation overhead only; it is not connected MT5, real order latency, normal polling CPU or a before/after hot-path benchmark. Owner VPS measurements and real browser acceptance remain pending.

Mission 01 local verification: 535 core tests (534 passed, one real-systemd skip); 86 account-adapter tests passed. Seven dashboard tests include dependency-free Node DOM interaction checks, HTML structural/CSP compatibility and HTTP authentication/error/projection checks. Wheel built without network/build isolation and contains all three V39 assets. No browser binary was available in the executor; this is not visual acceptance. Owner VPS acceptance and exact-SHA CI are separate.

Repeat of the earlier 500-request authenticated cached-fixture loopback microbenchmark (client and server in one process): P50 0.420 ms, P95 0.688 ms, P99 0.852 ms, Max 1.701 ms; wall 0.222 s, CPU 0.243 s (109% under saturated artificial load), peak RSS 22912 KiB, throughput 2247/s. These are HTTP fixture costs, not connected account, browser or trading latency. No trading path changes in this mission.
