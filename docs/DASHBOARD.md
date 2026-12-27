# داشبورد Linux-MT5

[قراردادها و پذیرش](DASHBOARD-27-13.md) · [ورود مشترک](SHARED-LOGIN.md) · [اجرای پروفایل](PROFILE-EXECUTION.md)

## Run (development checkout only)

As the existing linux-mt5 runtime user, in a readable develop/dashboard checkout:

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
