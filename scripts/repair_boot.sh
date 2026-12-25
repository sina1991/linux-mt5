#!/usr/bin/env bash
# Narrow repair for the observed interrupted A2-0023/24 fresh test host.
# Never modify an active terminal, reset ownership, or reinstall Wine/CLI.
set -Eeuo pipefail
umask 077
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
home=/home/linux-mt5
old_sha=b559490160ed3063bc0f1b51e31e80774b8c4204
old="/opt/linux-mt5/$old_sha"
[[ $EUID -eq 0 && "$(cat /var/lib/linux-mt5-fresh/sha)" == "$old_sha" ]]
[[ -d "$old" && ! -L "$old" && "$(git -C "$old" rev-parse HEAD)" == "$old_sha" && -z "$(git -C "$old" status --porcelain)" ]]
exec 9>/run/linux-mt5-fresh.lock
flock -n 9
uid="$(id -u linux-mt5)"
as_user() {
  runuser -u linux-mt5 -- env -i HOME="$home" USER=linux-mt5 LOGNAME=linux-mt5 LANG=C.UTF-8 PATH="$home/.local/bin:/usr/local/bin:/usr/bin:/bin" XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" DISPLAY=:97 XAUTHORITY="$home/.config/linux-mt5/Xauthority" WINEPREFIX="$home/.local/share/linux-mt5/wine" LINUX_MT5_BRIDGE_CONFIG="$home/.config/linux-mt5/bridge.json" LINUX_MT5_HOME="$home/.local/state/linux-mt5" WINEDLLOVERRIDES='mscoree,mshtml=' /bin/bash -c 'cd "$HOME" && exec "$@"' linux-mt5 "$@"
}
check_absent() {
  # Require both current-boot receipts, known empty inventory, and persisted intent.
  for role in PROP PERSONAL; do
    local state
    state="$(systemctl show -p ActiveState --value "linux-mt5-terminal-start-$role.service")"
    [[ "$state" == failed || "$state" == inactive ]]
    as_user trade --backend mt5 mt5 terminal status "$role" | python3 -c '
import json,sys
d=json.load(sys.stdin); s=d.get("data",{}); p=s.get("desired",{})
assert d.get("ok") is True and s.get("status")=="stopped" and s.get("lifecycle_status")=="missing"
assert s.get("managed") is False and s.get("processes")==[] and s.get("runtime_matches") is True
assert s.get("boot_id") and s["boot_id"]==s.get("record_boot_id") and s.get("last_operation")=="running"
assert p.get("desired_running") is True and p.get("autostart") is True and p.get("watchdog_recovery") is True and not p.get("hold_active")'
  done
}
echo "[1/4] Checking interrupted boot, installed adapter and saved accounts"
python3 -I "$old/deploy/accounts/install.py" check --user linux-mt5 | python3 -c 'import json,sys; assert json.load(sys.stdin)["all_matched"]'
mt5-account list | python3 -c 'import json,sys; a=json.load(sys.stdin)["accounts"]; assert len(a)==2 and {p["role"] for p in a}=={"prop","personal"} and all(p["dry_run"] is True and p["trading_authorized"] is False and p["credential_present"] is True and p["enabled"] is True for p in a)'
for writer in monitor paper pair-watch; do
  [[ "$(as_user systemctl --user show -p ActiveState --value "linux-mt5-$writer.service")" == inactive ]]
  [[ "$(as_user systemctl --user show -p UnitFileState --value "linux-mt5-$writer.service")" == disabled ]]
done
check_absent
# Stop scheduling new checks and read-only observers only. Never stop a running terminal.
echo "[2/4] Pausing observers and watchdog checks"
as_user systemctl --user stop linux-mt5-watchdog@PROP.timer linux-mt5-watchdog@PERSONAL.timer
systemctl stop linux-mt5-account-prop.service linux-mt5-account-personal.service
for role in prop personal; do
  systemctl reset-failed "linux-mt5-account-$role.service" 2>/dev/null || true
done
# No in-flight watchdog activation may cross the adapter replacement.
for role in PROP PERSONAL; do
  for attempt in 1 2 3 4 5; do
    state="$(as_user systemctl --user show -p ActiveState --value "linux-mt5-watchdog@$role.service")"
    [[ "$state" == inactive || "$state" == failed ]] && break
    sleep 1
  done
  [[ "$state" == inactive || "$state" == failed ]]
done
check_absent
echo "[3/4] Installing corrected adapter only"
# The root-owned old checkout is verified above and retained for review.
python3 -I "$root/deploy/accounts/install.py" install --user linux-mt5 --display :97
python3 -I "$root/deploy/accounts/install.py" check --user linux-mt5 | python3 -c 'import json,sys; assert json.load(sys.stdin)["all_matched"]'
echo "[4/4] Recovering each role through its normal bounded START helper"
for role in PROP PERSONAL; do
  as_user systemctl --user start "linux-mt5-terminal@$role.service"
  as_user trade --backend mt5 mt5 terminal status "$role"
  # Wait for the authenticated read via the new adapter without rotating credentials.
  python3 -I -c 'import sys; sys.path.insert(0,"/usr/local/libexec/linux-mt5-accounts"); import manager,account_book; print(account_book.verified_status(manager,sys.argv[1])["balance"])' "${role,,}"
  mt5-account start "${role,,}"
  mt5-account status "${role,,}"
  as_user systemctl --user start "linux-mt5-watchdog@$role.timer"
done
echo "Boot repair completed; reboot verification still required. Installed CLI and original fresh marker unchanged."
