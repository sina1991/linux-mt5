#!/usr/bin/env bash
# Owner-run, non-mutating acceptance observations. Never print raw account output.
set -euo pipefail
[[ $EUID == 0 ]] || exit 2
date -u +%FT%TZ
. /etc/os-release
printf 'OS=%s %s arch=%s init=%s boot_hash=' "$ID" "$VERSION_ID" "$(uname -m)" "$(cat /proc/1/comm)"
sha256sum /proc/sys/kernel/random/boot_id | cut -c1-16
timedatectl show -p NTP -p NTPSynchronized
for path in /etc/linux-mt5 /etc/linux-mt5/credentials /var/lib/linux-mt5-deployment /var/lib/linux-mt5-fresh; do
  if [[ -d $path ]]; then stat -c '%n %U:%G %a' "$path"; fi
done
user=linux-mt5
if [[ -f /etc/30na-mt5-linux ]]; then user=mt5-linux; fi
uid=$(id -u "$user")
home=/home/$user
app=$home/.local/opt/linux-mt5/current
cd "$home"
runtime=(runuser -u "$user" -- env HOME="$home" XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$app/src")
"${runtime[@]}" "$home/.local/bin/mt5" --version
systemctl show linux-mt5-account-{prop,personal}.service -p Id -p ActiveState -p UnitFileState -p NRestarts -p MemoryCurrent -p CPUUsageNSec
"${runtime[@]}" systemctl --user list-units --all 'linux-mt5*' --no-pager --plain --no-legend | awk '{print $1,$2,$3,$4}'
for role in prop personal; do
  systemctl is-active --quiet "linux-mt5-account-$role.service" || exit 3
done
"${runtime[@]}" python3 -B - <<'PY'
from linux_mt5.dashboard.api import exposure
from linux_mt5.management.accounts import observe
from linux_mt5.management.errors import ManagementError
import time
identities=set()
ok=True
for role in ('prop','personal'):
    try:
        row=observe(role)
    except ManagementError as error:
        print(role,'unverified',error.code)
        ok=False
        continue
    valid=(row.get('terminal_ownership_verified') is True
           and row.get('source')=='persistent_worker_live'
           and 0<=time.time()-row['observed_unix']<=5
           and bool(row.get('login') and row.get('server')))
    print(role,'verified_live_managed',valid)
    if valid:
        identities.add((str(row['login']),row['server']))
for role,sections in exposure()['roles'].items():
    for key in ('positions','orders'):
        section=sections[key]
        count=len(section['items']) if section['available'] else None
        print(role,key,count)
        ok &= count==0
print('distinct_verified_accounts',len(identities)==2)
raise SystemExit(0 if ok and len(identities)==2 else 4)
PY
