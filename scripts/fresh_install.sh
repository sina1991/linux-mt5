#!/usr/bin/env bash
# Whole-host installer only for a new Ubuntu 24.04 amd64 deployment.
set -Eeuo pipefail
umask 022
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
sha="$(git -C "$root" rev-parse HEAD)"
user=linux-mt5
home=/home/linux-mt5
stage=preflight
export DEBIAN_FRONTEND=noninteractive
log="${LINUX_MT5_INSTALL_LOG:-$(mktemp /var/log/linux-mt5-install.XXXXXXXX.log)}"
[[ "$log" == /var/log/linux-mt5-install.*.log && -f "$log" && ! -L "$log" && "$(stat -c '%u:%a' "$log")" == 0:600 ]]
exec 3>&1 4>&2
progress() { printf '[%3d%%] %s\n' "$1" "$2" >&3; }
fail() { printf '\nINSTALL FAILED at %s (line %s, exit %s). Log: %s. No trading authorization granted.\n' "$stage" "$1" "$2" "$log" >&4; }
trap 'fail "$LINENO" "$?"' ERR
[[ $EUID -eq 0 && -t 0 ]] || { echo "Root and interactive SSH terminal required." >&2; exit 2; }
. /etc/os-release
[[ "$ID" == ubuntu && "$VERSION_ID" == 24.04 && "$(uname -m)" == x86_64 ]]
[[ -d /run/systemd/system ]]
exec 9>/run/linux-mt5-fresh.lock
flock -n 9
# Refuse to overwrite any existing installation other than an interrupted run
# of this exact fresh installer. An already provisioned active host uses the
# coordinated deployment path, not this script.
install -d -m 0700 /var/lib/linux-mt5-fresh
state=/var/lib/linux-mt5-fresh/sha
complete=/var/lib/linux-mt5-fresh/complete
if [[ -e "$complete" || -e /etc/linux-mt5/account-book || -e /var/lib/linux-mt5-deployment ]]; then
  echo "Provisioned host: use coordinated review." >&2
  exit 2
fi
repair=false
if [[ -f "$state" ]]; then
  old_sha="$(cat "$state")"
  if [[ "$old_sha" != "$sha" ]]; then
    # Only the reported pre-account failure is eligible for this revision.
    [[ ( "$old_sha" == a69964d73dd84e57884775b1b6b1694a8464535c ||
         "$old_sha" == 824f666e75a35d40d639c33755c9c741c1443b09 ) &&
       ! -e /etc/linux-mt5 &&
       ! -e "$home/.config/linux-mt5/bridge.json" &&
       ! -e "$home/.local/state/linux-mt5" ]] || {
      echo "Different revision or existing account/runtime state: use coordinated review." >&2; exit 2;
    }
    repair=true
  fi
else
  [[ ! -e /etc/linux-mt5 && ! -e "$home/.config/linux-mt5/bridge.json" && ! -e "$home/.local/opt/linux-mt5/current" ]] || {
    echo "Existing deployment: use coordinated upgrade, not fresh installation." >&2; exit 2;
  }
  printf '%s\n' "$sha" > "$state"
fi
as_user() {
  # runuser does not change cwd by default. Never start Wine in /root or
  # inherit root's Wine/Python settings; reproduce the owner's user session.
  runuser -u "$user" -- env -i HOME="$home" USER="$user" LOGNAME="$user" LANG=C.UTF-8 PATH="$home/.local/bin:/usr/local/bin:/usr/bin:/bin" XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" DISPLAY=:97 XAUTHORITY="$home/.config/linux-mt5/Xauthority" WINEPREFIX="$home/.local/share/linux-mt5/wine" LINUX_MT5_BRIDGE_CONFIG="$home/.config/linux-mt5/bridge.json" LINUX_MT5_HOME="$home/.local/state/linux-mt5" WINEDLLOVERRIDES='mscoree,mshtml=' /bin/bash -c 'cd "$HOME" && exec "$@"' linux-mt5 "$@"
}
install_wine11() {
  apt-get install -y --install-recommends winehq-stable=11.0.0.0~noble-1 wine-stable=11.0.0.0~noble-1 wine-stable-amd64=11.0.0.0~noble-1 wine-stable-i386:i386=11.0.0.0~noble-1
  [[ "$(wine --version)" == wine-11.0 ]]
}
install_wine9() {
  # Use the Ubuntu loader only for the isolated vendor installer.
  # Explicitly remove the conflicting WineHQ loader on pre-account repair.
  apt-get install -y --install-recommends wine=9.0~repack-4build3 wine64=9.0~repack-4build3 wine32:i386=9.0~repack-4build3 winehq-stable- wine-stable- wine-stable-amd64- wine-stable-i386:i386-
  [[ "$(wine --version)" == wine-9.0* ]]
}
validate_source() {
  as_user python3 "$root/scripts/validate_mt5_source.py" "$source"
}
extract_mt5_source() {
  local vendor_exit=0
  # The vendor wizard can return 1 after successfully creating all binaries.
  # Reuse an independently validated interrupted extraction, without rerunning it.
  stage=mt5-source-reuse
  if ! validate_source >/dev/null 2>&1; then
    stage=mt5-wineboot
    as_user mkdir -p "$setup"
    as_user env WINEPREFIX="$setup" WINEARCH=win64 timeout 300 wineboot -u
    stage=mt5-windows-ready
    as_user env WINEPREFIX="$setup" timeout 90 wine cmd /c echo WINDOWS_OK
    stage=mt5-vendor-setup
    as_user env WINEPREFIX="$setup" timeout 600 wine "$home/installers/mt5setup.exe" /auto || vendor_exit=$?
    printf 'MT5 vendor installer exit: %s\n' "$vendor_exit"
    # Exit 1 is only acceptable if all complete Windows executables exist.
    [[ "$vendor_exit" == 0 || "$vendor_exit" == 1 ]]
    stage=mt5-source-validation
    for attempt in 1 2 3 4 5 6; do
      if validate_source >/dev/null 2>&1; then break; fi
      sleep 5
    done
    validate_source
  fi
  stage=mt5-source-quiesce
  as_user env WINEPREFIX="$setup" wineserver -k || true
  as_user env WINEPREFIX="$setup" timeout 60 wineserver -w
  stage=mt5-source-validation
  validate_source
  as_user touch "$setup/.source-complete"
}

stage=runtime-user
progress 2 "Set Linux password"
if ! id "$user" >/dev/null 2>&1; then
  useradd -m -U -s /bin/bash "$user" >>"$log" 2>&1
  usermod -aG sudo "$user" >>"$log" 2>&1
fi
if [[ "$(passwd -S "$user" | awk '{print $2}')" == L || "$(passwd -S "$user" | awk '{print $2}')" == NP ]]; then
  passwd "$user" </dev/tty >/dev/tty 2>&1
fi
[[ "$(getent passwd "$user" | cut -d: -f6)" == "$home" && "$(id -u "$user")" -ne 0 && "$(id -gn "$user")" == "$user" ]]
stage=initial-account-input
progress 5 "Enter PROP and PERSONAL accounts"
inputs="$(mktemp -d /run/linux-mt5-input.XXXXXXXX)"
trap 'rm -rf -- "$inputs"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP
systemd-creds setup >>"$log" 2>&1
python3 -I "$root/deploy/accounts/manager.py" book prepare-initial "$inputs" </dev/tty
progress 10 "Account information collected and encrypted"
# No more interactive commands; write detailed output only to the private log.
exec >>"$log" 2>&1 </dev/null
stage=dependencies
progress 10 "Installing system dependencies..."
dpkg --add-architecture i386
apt-get update
apt-get install -y --no-install-recommends python3 python3-venv sudo dbus-user-session polkitd xvfb xauth x11-utils ca-certificates curl git util-linux
install -d -m 0755 /etc/apt/keyrings
curl -fsSL --retry 4 https://dl.winehq.org/wine-builds/winehq.key -o /etc/apt/keyrings/linux-mt5-winehq.key
chmod 0644 /etc/apt/keyrings/linux-mt5-winehq.key
cat > /etc/apt/sources.list.d/linux-mt5-winehq.sources <<'SOURCES'
Types: deb
URIs: https://dl.winehq.org/wine-builds/ubuntu
Suites: noble
Components: main
Architectures: amd64 i386
Signed-By: /etc/apt/keyrings/linux-mt5-winehq.key
SOURCES
apt-get update
progress 30 "System dependencies installed"
uid="$(id -u "$user")"
loginctl enable-linger "$user"
systemctl start "user@$uid.service"
as_user systemctl --user show-environment >/dev/null
# Preserve existing SSH keys. A fresh runtime user can use the owner's root key.
if [[ ! -e "$home/.ssh/authorized_keys" && -s /root/.ssh/authorized_keys ]]; then
  install -d -m 0700 -o "$user" -g "$user" "$home/.ssh"
  install -m 0600 -o "$user" -g "$user" /root/.ssh/authorized_keys "$home/.ssh/authorized_keys"
fi
stage=cli
progress 35 "Preparing CLI and headless display..."
if [[ "$repair" == true || ! -e "$home/.local/opt/linux-mt5/current" ]]; then
  as_user python3 "$root/scripts/deploy.py" install
fi
[[ "$(as_user trade --version)" == 2.3.0a1 ]]
[[ "$(as_user mt5 --version)" == 2.3.0a1 ]]
if [[ "$repair" == true ]]; then
  printf '%s\n' "$sha" > "$state.next"
  mv "$state.next" "$state"
fi
as_user mt5-admin units
as_user systemctl --user start linux-mt5-xvfb.service
stage=installers
# Vendor downloads, pinned to the binaries observed in the successful fresh
# install. If a vendor rotates its bootstrapper, fail before running it.
downloads=/var/lib/linux-mt5-fresh/downloads
install -d -m 0755 "$downloads"
download() {
  local name="$1" url="$2" digest="$3"
  if [[ ! -f "$downloads/$name" ]]; then
    curl -fsSL --retry 4 --connect-timeout 15 --max-time 300 "$url" -o "$downloads/$name.part"
    printf '%s  %s\n' "$digest" "$downloads/$name.part" | sha256sum -c -
    mv "$downloads/$name.part" "$downloads/$name"
  fi
  printf '%s  %s\n' "$digest" "$downloads/$name" | sha256sum -c -
  chmod 0644 "$downloads/$name"
}
# downloads directory must be traversable by the runtime user without exposing
# installer state; copy validated public installers to a user-owned directory.
stage=provision-check
if ! as_user mt5-admin doctor >/dev/null; then
  stage=installer-download
  progress 40 "Downloading verified MT5 and Python installers..."
  download python-amd64.exe https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe 5ee42c4eee1e6b4464bb23722f90b45303f79442df63083f05322f1785f5fdde
  download mt5setup.exe https://download.mql5.com/cdn/web/metaquotes.software.corp/mt5/mt5setup.exe a879492dd9d7b168d0538edd1c0dc5604ca43dc0951825b3501818e8b18f4c93
  install -d -m 0700 -o "$user" -g "$user" "$home/installers"
  for file in python-amd64.exe mt5setup.exe; do
    install -m 0600 -o "$user" -g "$user" "$downloads/$file" "$home/installers/$file"
  done
  # Separate prefix: do not reopen the prior Wine11 setup prefix with Wine9.
  setup="$home/.local/share/linux-mt5/setup-wine9"
  source="$setup/drive_c/Program Files/MetaTrader 5"
  stage=mt5-source
  if [[ ! -f "$setup/.source-complete" ]] || ! validate_source >/dev/null 2>&1; then
    [[ ! -e /etc/linux-mt5 && ! -e "$home/.config/linux-mt5/bridge.json" ]] || {
      echo "Refusing to replace Wine on an account-configured host." >&2; exit 2;
    }
    stage=prior-setup-cleanup
    # Only this installer's unconfigured prior setup/runtime prefixes.
    if command -v wineserver >/dev/null; then
      for prefix in "$home/.local/share/linux-mt5/setup-test" "$setup" "$home/.local/share/linux-mt5/wine"; do
        if [[ -d "$prefix" ]]; then
          as_user env WINEPREFIX="$prefix" wineserver -k || true
          as_user env WINEPREFIX="$prefix" timeout 60 wineserver -w
        fi
      done
    fi
    stage=wine9-installer-runtime
    progress 45 "Preparing isolated MT5 installer..."
    install_wine9
    extract_mt5_source
  fi
  stage=mt5-source-validation
  validate_source
  stage=wine11-production-runtime
  progress 55 "MT5 source validated; installing Wine 11..."
  install_wine11
  stage=managed-python-and-slots
  progress 65 "Installing Windows Python and two terminals..."
  as_user mt5-admin provision --python-installer "$home/installers/python-amd64.exe" --python-sha256 5ee42c4eee1e6b4464bb23722f90b45303f79442df63083f05322f1785f5fdde --terminal-source "$source"
else
  stage=wine11-production-runtime
  [[ "$(wine --version)" == wine-11.0 ]]

fi
# Only before any account activation; never kill another running role.
if [[ ! -e /etc/linux-mt5/accounts/prop.json && ! -e /etc/linux-mt5/accounts/personal.json ]] && ! as_user systemctl --user is-active --quiet linux-mt5-wine-runtime.service; then
  as_user wineserver -k || true
  as_user timeout 60 wineserver -w
fi
stage=adapter
progress 75 "Installing account adapter and services..."
if ! python3 -I "$root/deploy/accounts/install.py" check --user "$user" | python3 -c 'import json,sys; sys.exit(not json.load(sys.stdin)["all_matched"])'; then
  python3 -I "$root/deploy/accounts/install.py" install --user "$user" --display :97
fi
as_user systemctl --user enable --now linux-mt5-xvfb.service linux-mt5-wine-runtime.service
stage=accounts
progress 85 "Connecting and verifying both registered accounts..."
for writer in monitor paper pair-watch; do
  [[ "$(as_user systemctl --user show -p ActiveState --value "linux-mt5-$writer.service")" == inactive ]]
  [[ "$(as_user systemctl --user show -p UnitFileState --value "linux-mt5-$writer.service")" == disabled ]]
done
mt5-account book install-initial "$inputs"
rm -rf -- "$inputs"
stage=final-verification
progress 95 "Verifying installation and startup services..."
echo "Linux-MT5 v2.3.0a1 | SHA $sha"
summary=()
wine --version
as_user trade --version
as_user mt5-admin doctor
python3 -I "$root/deploy/accounts/install.py" check --user "$user" | python3 -c 'import json,sys; d=json.load(sys.stdin); print("Adapter files:", "PASS" if d["all_matched"] else "FAIL"); sys.exit(not d["all_matched"])'
for role in PROP PERSONAL; do
  as_user trade --backend mt5 mt5 terminal status "$role" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(json.dumps(d)); sys.exit(not(d["ok"] and d["data"].get("lifecycle_status")=="running_managed"))'
  mt5-account exposure "${role,,}" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(json.dumps(d)); sys.exit(not d.get("ok"))'
  account="$(mt5-account status "${role,,}")"
  account_line="$(printf '%s\n' "$account" | python3 -c 'import json,sys; d=json.load(sys.stdin); o=d.get("observed",{}); sys.exit(1) if not(d.get("ok") and o.get("verified") and o.get("connected") and type(o.get("trade_mode")) is int and o["trade_mode"] in (0,1,2) and o.get("dry_run") is True and d.get("stale") is False and d.get("trading_authorized") is False) else None; print("Connected | Login: {} | Balance: {} {}".format(o["login"],o["balance"],o["currency"]))')"
  summary+=("$role: $account_line")
  as_user systemctl --user is-enabled "linux-mt5-terminal@$role.service"
  as_user systemctl --user is-active "linux-mt5-terminal@$role.service"
  as_user systemctl --user is-enabled "linux-mt5-watchdog@$role.timer"
  as_user systemctl --user is-active "linux-mt5-watchdog@$role.timer"
  as_user /usr/bin/python3 /usr/local/libexec/linux-mt5-accounts/start_preflight.py --owned "$role"
  systemctl is-active "linux-mt5-account-${role,,}.service"
  systemctl is-enabled "linux-mt5-account-${role,,}.service"
  timing="$(as_user trade --backend mt5 time show "$role")"
  printf '%s\n' "$timing"
  time_line="$(printf '%s\n' "$timing" | python3 -c 'import json,sys; d=json.load(sys.stdin); o=d.get("data",{}); print("Clock: {} | Entry gate: {}".format(o.get("clock_health","unknown"),o.get("entry_blocking_reason") or "none"))')"
  summary+=("$role time: $time_line")
done
mt5-account list >/dev/null
timedatectl status
printf '%s\n' "$sha" > "$complete"
progress 100 "Installation verified"
clear >&3 || true
printf 'Linux-MT5 v2.3.0a1 | Installation: PASS\nWine: %s\n' "$(wine --version)" >&3
printf '%s\n' "${summary[@]}" >&3
printf 'Terminal, observer and Watchdog: active and enabled\nTrading authorization: OFF\nLog: %s\nReboot verification still required.\n' "$log" >&3
