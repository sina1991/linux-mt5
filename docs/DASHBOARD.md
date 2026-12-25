# Dashboard preview — 2.2.0a1

The stable release and one-command installer remain v2.1.0. This source preview is not a stable v2.2 release, is not installed as a service, and does not change account or trading state.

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
- Both JSON routes require the ephemeral Bearer token; static assets do not expose data. Responses use schema 2.2, no-store, same-origin CSP, strict host/origin checks. No mutating route. No credentials or broker requests from the dashboard itself.
- Browser status polling every five seconds when visible, one outstanding request; shared server cache throttles repeated queries. Catalogue loaded manually. Cached snapshots can be stale; no unknown state becomes a verified state. No background query when dashboard is unused.

## Remaining

Authenticated settings/configuration mutation design, complete error/refresh acceptance and performance measurements on VPS, full integration and owner acceptance before v2.2.0. Token access is a local preview mechanism, not a public multi-user authentication system. Existing SSH authentication handles remote transport. No real trading authorization.

## Local test and measurement

Initial preview: 532 core tests (531 pass, one real-systemd skip), 86 adapter tests pass. Focused HTTP/projection tests verify token/host/origin, no mutation routes, cached reads, stale evidence, redaction and generic failures.

Synthetic loopback HTTP microbenchmark, 500 sequential authenticated requests to cached fixture through a real local HTTP server: P50 0.461 ms, P95 0.667 ms, P99 0.831 ms, max 1.354 ms, throughput 2065/s. Client + server in one Python process, wall 0.242 s, CPU 0.269 s (111% of one core under saturated artificial load), peak RSS 22272 KiB. This isolates HTTP/presentation overhead only; it is not connected MT5, real order latency, normal polling CPU or a before/after hot-path benchmark. Owner VPS measurements and real browser acceptance remain pending.
