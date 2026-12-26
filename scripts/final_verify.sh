#!/usr/bin/env bash
# Shared final verification; never starts/stops services or changes account settings.
as_user() {
  # runuser does not change cwd by default. Never start Wine in /root or
  # inherit root's Wine/Python settings; reproduce the owner's user session.
  runuser -u "$user" -- env -i HOME="$home" USER="$user" LOGNAME="$user" LANG=C.UTF-8 PATH="$home/.local/bin:/usr/local/bin:/usr/bin:/bin" XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" DISPLAY=:97 XAUTHORITY="$home/.config/linux-mt5/Xauthority" WINEPREFIX="$home/.local/share/linux-mt5/wine" LINUX_MT5_BRIDGE_CONFIG="$home/.config/linux-mt5/bridge.json" LINUX_MT5_HOME="$home/.local/state/linux-mt5" WINEDLLOVERRIDES='mscoree,mshtml=' /bin/bash -c 'cd "$HOME" && exec "$@"' linux-mt5 "$@"
}


retry_read() {
  local output rc attempt
  for attempt in 1 2 3 4 5 6 7 8; do
    rc=0
    output="$("$@")" || rc=$?
    # Some account RPC errors are returned as JSON with exit 0.
    # Retry only the explicit transient lock collision; all other responses
    # retain their original status and go through the caller's strict checks.
    if printf '%s\n' "$output" | python3 -c '
import json,sys
try:
    d=json.load(sys.stdin)
    e=d.get("error") if isinstance(d,dict) and d.get("ok") is False else None
    code=e.get("code") if isinstance(e,dict) else e
except (ValueError,TypeError):
    code=None
sys.exit(code!="TERMINAL_BUSY")
'; then
      if [[ $attempt -lt 8 ]]; then
        printf 'Read-only terminal busy; retry %s/7\n' "$attempt" >&2
        sleep "$attempt"
        continue
      fi
      printf '%s\n' "$output"
      return 2
    fi
    printf '%s\n' "$output"
    return "$rc"
  done
}

final_verify() {
  summary=()
  expected_version="$(python3 -c 'import sys,tomllib; print(tomllib.load(open(sys.argv[1],"rb"))["project"]["version"])' "$root/pyproject.toml")"
  [[ "$(as_user trade --version)" == "$expected_version" && "$(as_user mt5 --version)" == "$expected_version" ]]
  for writer in monitor paper pair-watch; do
    [[ "$(as_user systemctl --user show -p ActiveState --value "linux-mt5-$writer.service")" == inactive ]]
    [[ "$(as_user systemctl --user show -p UnitFileState --value "linux-mt5-$writer.service")" == disabled ]]
  done
  wine --version
  as_user trade --version
  as_user mt5-admin doctor
  python3 -I "$root/deploy/accounts/install.py" check --user "$user" | python3 -c 'import json,sys; d=json.load(sys.stdin); print("Adapter files:", "PASS" if d["all_matched"] else "FAIL"); sys.exit(not d["all_matched"])'
  for role in PROP PERSONAL; do
    if declare -F progress >/dev/null; then
      if [[ "$role" == PROP ]]; then progress 96 "Verifying PROP connection and balance..."; else progress 98 "Verifying PERSONAL connection and balance..."; fi
    fi
    systemctl is-active --quiet "linux-mt5-account-${role,,}.service"
    retry_read as_user trade --backend mt5 mt5 terminal status "$role" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(json.dumps(d)); sys.exit(not(d["ok"] and d["data"].get("lifecycle_status")=="running_managed"))'
    retry_read mt5-account exposure "${role,,}" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(json.dumps(d)); sys.exit(not (d.get("ok") and d.get("terminal_ownership_verified") is True and d.get("stale") is False and d.get("trading_authorized") is False and type(d.get("exposure",{}).get("positions")) is int and type(d.get("exposure",{}).get("orders")) is int))'
    account="$(retry_read mt5-account status "${role,,}")"
    account_line="$(printf '%s\n' "$account" | python3 -c 'import json,sys; import math; d=json.load(sys.stdin); o=d.get("observed",{}); sys.exit(1) if not(d.get("ok") and o.get("verified") and o.get("connected") and type(o.get("balance")) in (int,float,str) and math.isfinite(float(o["balance"])) and o.get("currency") and type(o.get("trade_mode")) is int and o["trade_mode"] in (0,1,2) and o.get("dry_run") is True and d.get("stale") is False and d.get("terminal_ownership_verified") is True and d.get("trading_authorized") is False) else None; print("Connected | Login: {} | Balance: {} {}".format(o["login"],o["balance"],o["currency"]))')"
    summary+=("$role: $account_line")
    as_user systemctl --user is-enabled "linux-mt5-terminal@$role.service"
    as_user systemctl --user is-active "linux-mt5-terminal@$role.service"
    as_user systemctl --user is-enabled "linux-mt5-watchdog@$role.timer"
    as_user systemctl --user is-active "linux-mt5-watchdog@$role.timer"
    as_user /usr/bin/python3 /usr/local/libexec/linux-mt5-accounts/start_preflight.py --owned "$role"
    systemctl is-active "linux-mt5-account-${role,,}.service"
    systemctl is-enabled "linux-mt5-account-${role,,}.service"
    timing="$(retry_read as_user trade --backend mt5 time show "$role")"
    printf '%s\n' "$timing"
    time_line="$(printf '%s\n' "$timing" | python3 -c 'import json,sys; d=json.load(sys.stdin); o=d.get("data",{}); print("Clock: {} | Entry gate: {}".format(o.get("clock_health","unknown"),o.get("entry_blocking_reason") or "none"))')"
    summary+=("$role time: $time_line")
  done
  if declare -F progress >/dev/null; then progress 99 "Verifying account catalogue and clock..."; fi
  mt5-account list | python3 -c 'import json,sys; a=json.load(sys.stdin)["accounts"]; assert len(a)==2 and {p["role"] for p in a}=={"prop","personal"} and all(p["dry_run"] is True and p["trading_authorized"] is False and p["credential_present"] is True and p["enabled"] is True for p in a)'
  timedatectl status
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  set -Eeuo pipefail
  umask 077
  # Only exact owner-observed interrupted 2.3.0a1 installs are eligible.
  [[ $# -eq 1 && "$1" == --recover && $EUID -eq 0 ]]
  user=linux-mt5
  if [[ -f /etc/30na-mt5-linux ]]; then user=mt5-linux; fi
  home=/home/$user
  uid="$(id -u "$user")"
  state=/var/lib/linux-mt5-fresh/sha
  complete=/var/lib/linux-mt5-fresh/complete
  exec 9>/run/linux-mt5-fresh.lock
  flock -n 9
  sha="$(cat "$state")"
  case "$sha" in
    82dd67362cc56fb79a9b0434dc3600b06a441a77|146e49858f90c0a1f90ff5e36f2036c3a6748c83) ;;
    *) echo "Unsupported interrupted installation SHA." >&2; exit 2 ;;
  esac
  root="/opt/linux-mt5/$sha"
  [[ "$(cat "$state")" == "$sha" && ! -e "$complete" && ! -L "$complete" && ! -e /var/lib/linux-mt5-deployment ]]
  [[ -d "$root" && ! -L "$root" && "$(stat -c %u "$root")" == 0 && "$(git -C "$root" rev-parse HEAD)" == "$sha" && -z "$(git -C "$root" status --porcelain)" ]]
  # Check the retained installed source and commands against that exact SHA.
  current="$home/.local/opt/linux-mt5/current"
  diff -qr --exclude=__pycache__ "$root/src/linux_mt5" "$current/src/linux_mt5"
  for command in trade mt5 mt5-admin mt5-dashboard; do
    cmp -s "$root/$command" "$current/$command"
  done
  log="$(mktemp /var/log/linux-mt5-final-verification.XXXXXXXX.log)"
  echo "Verifying interrupted installation. Private log: $log"
  final_verify >>"$log" 2>&1
  printf '%s\n' "$sha" > "$complete"
  printf 'Final verification: PASS | %s\n' "$sha"
  printf '%s\n' "${summary[@]}"
  echo "Trading authorization: OFF; reboot verification still required."
fi
