#!/usr/bin/env bash
# Whole-host installer only for a new Ubuntu 24.04 amd64 deployment.
set -Eeuo pipefail
umask 022
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
sha="$(git -C "$root" rev-parse HEAD)"
user=linux-mt5
if [[ -f /etc/30na-mt5-linux ]]; then user=mt5-linux; fi
home=/home/$user
stage=preflight
export DEBIAN_FRONTEND=noninteractive
log="${LINUX_MT5_INSTALL_LOG:-$(mktemp /var/log/linux-mt5-install.XXXXXXXX.log)}"
[[ "$log" == /var/log/linux-mt5-install.*.log && -f "$log" && ! -L "$log" && "$(stat -c '%u:%a' "$log")" == 0:600 ]]
exec 3>&1 4>&2
# Only known non-secret package/download output is streamed. Account/worker
# commands remain private; never tee the full installer or enable shell tracing.
progress() { printf '[%3d%%] %s\n' "$1" "$2" | tee -a "$log" >&3; }
public_step() { "$@" 2>&1 | tee -a "$log" >&3; }
fail() { printf '\nINSTALL FAILED at %s (line %s, exit %s). Log: %s. No trading authorization granted.\n' "$stage" "$1" "$2" "$log" | tee -a "$log" >&4; }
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
[[ ! -L /var/lib/linux-mt5-fresh ]]
install -d -m 0700 /var/lib/linux-mt5-fresh
[[ "$(stat -c '%u:%a' /var/lib/linux-mt5-fresh)" == 0:700 ]]
state=/var/lib/linux-mt5-fresh/sha
complete=/var/lib/linux-mt5-fresh/complete
prepared=/var/lib/linux-mt5-fresh/prepared
runtime_ready=/var/lib/linux-mt5-fresh/runtime-ready
accounts_ready=/var/lib/linux-mt5-fresh/accounts-ready
if [[ -e "$complete" || -L "$complete" || -e /var/lib/linux-mt5-deployment ]]; then
  echo "Provisioned host: use coordinated review." >&2
  exit 2
fi
repair=false
resume_late=false
checkpoint_matches() {
  [[ -f "$1" && ! -L "$1" && "$(stat -c '%u:%a' "$1")" == 0:600 && "$(cat "$1")" == "$sha" ]]
}
checkpoint() {
  local temp
  temp="$(mktemp "$1.XXXXXXXX")"
  printf '%s\n' "$sha" > "$temp"
  mv -fT -- "$temp" "$1"
}
[[ ! -L "$state" && ( ! -e "$state" || -f "$state" ) ]]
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
    [[ ! -e "$prepared" && ! -e "$runtime_ready" && ! -e "$accounts_ready" ]]
    repair=true
  fi
else
  [[ ! -e "$prepared" && ! -e "$runtime_ready" && ! -e "$accounts_ready" ]]
  [[ ! -e /etc/linux-mt5 && ! -e "$home/.config/linux-mt5/bridge.json" && ! -e "$home/.local/opt/linux-mt5/current" ]] || {
    echo "Existing deployment: use coordinated upgrade, not fresh installation." >&2; exit 2;
  }
  printf '%s\n' "$sha" > "$state"
fi
if [[ -e "$runtime_ready" || -L "$runtime_ready" ]]; then
  checkpoint_matches "$runtime_ready"
  resume_late=true
fi
if [[ -e "$accounts_ready" || -L "$accounts_ready" ]]; then
  [[ "$resume_late" == true ]] && checkpoint_matches "$accounts_ready"
fi
if [[ -e /etc/linux-mt5/account-book && "$resume_late" != true ]]; then
  echo "Existing account book without a matching installer checkpoint: use coordinated review." >&2
  exit 2
fi
source "$root/scripts/final_verify.sh"
install_wine11() {
  public_step apt-get -o Dpkg::Use-Pty=0 install -y --install-recommends winehq-stable=11.0.0.0~noble-1 wine-stable=11.0.0.0~noble-1 wine-stable-amd64=11.0.0.0~noble-1 wine-stable-i386:i386=11.0.0.0~noble-1
  [[ "$(wine --version)" == wine-11.0 ]]
}
install_wine9() {
  # Use the Ubuntu loader only for the isolated vendor installer.
  # Explicitly remove the conflicting WineHQ loader on pre-account repair.
  public_step apt-get -o Dpkg::Use-Pty=0 install -y --install-recommends wine=9.0~repack-4build3 wine64=9.0~repack-4build3 wine32:i386=9.0~repack-4build3 winehq-stable- wine-stable- wine-stable-amd64- wine-stable-i386:i386-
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
    progress 47 "Initializing isolated Wine 9 prefix..."
    as_user mkdir -p "$setup"
    as_user env WINEPREFIX="$setup" WINEARCH=win64 timeout 300 wineboot -u
    stage=mt5-windows-ready
    as_user env WINEPREFIX="$setup" timeout 90 wine cmd /c echo WINDOWS_OK
    stage=mt5-vendor-setup
    progress 49 "Installing vendor MT5 binaries (private diagnostic log)..."
    as_user env WINEPREFIX="$setup" timeout 600 wine "$home/installers/mt5setup.exe" /auto || vendor_exit=$?
    printf 'MT5 vendor installer exit: %s\n' "$vendor_exit"
    # Exit 1 is only acceptable if all complete Windows executables exist.
    [[ "$vendor_exit" == 0 || "$vendor_exit" == 1 ]]
    stage=mt5-source-validation
    progress 52 "Validating extracted MT5 binaries..."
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
if [[ "$resume_late" == false ]]; then
progress 2 "Set Linux password"
if ! id "$user" >/dev/null 2>&1; then
  useradd -m -U -s /bin/bash "$user" >>"$log" 2>&1
  usermod -aG sudo "$user" >>"$log" 2>&1
fi
if [[ "$(passwd -S "$user" | awk '{print $2}')" == L || "$(passwd -S "$user" | awk '{print $2}')" == NP ]]; then
  passwd "$user" </dev/tty >/dev/tty 2>&1
fi
else
  progress 2 "Checking retained runtime user"
fi
[[ "$(getent passwd "$user" | cut -d: -f6)" == "$home" && "$(id -u "$user")" -ne 0 && "$(id -gn "$user")" == "$user" ]]
stage=initial-account-input
inputs="$(mktemp -d /run/linux-mt5-input.XXXXXXXX)"
staging=
trap 'rm -rf -- "$inputs"; if [[ -n "$staging" ]]; then rm -rf -- "$staging"; fi' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP
if [[ ! -e "$prepared" && ! -L "$prepared" ]]; then
  [[ "$resume_late" == false ]]
  progress 5 "Enter PROP and PERSONAL accounts"
  systemd-creds setup >>"$log" 2>&1
  python3 -I "$root/deploy/accounts/manager.py" book prepare-initial "$inputs" </dev/tty
  # Persist only ciphertext and the validated metadata, never the Nano forms.
  staging="$(mktemp -d /var/lib/linux-mt5-fresh/.prepared.XXXXXXXX)"
  for file in initial.json 1.cred 2.cred; do
    [[ -f "$inputs/$file" && ! -L "$inputs/$file" && "$(stat -c '%u:%a' "$inputs/$file")" == 0:600 ]]
    install -m 0600 -o root -g root "$inputs/$file" "$staging/$file"
  done
  mv -T -- "$staging" "$prepared"
  staging=
else
  [[ -d "$prepared" && ! -L "$prepared" && "$(stat -c '%u:%a' "$prepared")" == 0:700 ]]
  for file in initial.json 1.cred 2.cred; do
    [[ -f "$prepared/$file" && ! -L "$prepared/$file" && "$(stat -c '%u:%a' "$prepared/$file")" == 0:600 ]]
    install -m 0600 -o root -g root "$prepared/$file" "$inputs/$file"
  done
  progress 5 "Reusing encrypted initial account input"
fi
progress 10 "Account information collected and encrypted"
# No more interactive commands; private log is the default output sink.
exec >>"$log" 2>&1 </dev/null
if [[ "$resume_late" == false ]]; then
stage=dependencies
progress 12 "Installing system dependencies..."
dpkg --add-architecture i386
public_step apt-get update
public_step apt-get -o Dpkg::Use-Pty=0 install -y --no-install-recommends python3 python3-venv sudo dbus-user-session polkitd xvfb xauth x11-utils ca-certificates curl git util-linux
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
public_step apt-get update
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
[[ "$(as_user trade --version)" == 2.3.0rc1 ]]
[[ "$(as_user mt5 --version)" == 2.3.0rc1 ]]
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
    public_step curl --fail --show-error --location --progress-bar --retry 4 --connect-timeout 15 --max-time 300 "$url" -o "$downloads/$name.part"
    printf '%s  %s\n' "$digest" "$downloads/$name.part" | public_step sha256sum -c -
    mv "$downloads/$name.part" "$downloads/$name"
  fi
  printf '%s  %s\n' "$digest" "$downloads/$name" | public_step sha256sum -c -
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
  progress 65 "Existing runtime verified; skipping provisioning"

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
else
  stage=resume-runtime-verification
  progress 75 "Checking retained runtime and adapter; skipping system installation..."
  uid="$(id -u "$user")"
  current="$home/.local/opt/linux-mt5/current"
  diff -qr --exclude=__pycache__ "$root/src/linux_mt5" "$current/src/linux_mt5"
  for command in trade mt5 mt5-admin mt5-dashboard; do
    cmp -s "$root/$command" "$current/$command"
  done
  [[ "$(wine --version)" == wine-11.0 ]]
  [[ "$(as_user trade --version)" == 2.3.0rc1 && "$(as_user mt5 --version)" == 2.3.0rc1 ]]
  python3 -I "$root/deploy/accounts/install.py" check --user "$user" | python3 -c 'import json,sys; sys.exit(not json.load(sys.stdin)["all_matched"])'
  as_user systemctl --user is-active --quiet linux-mt5-xvfb.service
  as_user systemctl --user is-active --quiet linux-mt5-wine-runtime.service
  as_user mt5-admin doctor
fi
stage=accounts
progress 85 "Connecting and verifying both registered accounts..."
for writer in monitor paper pair-watch; do
  [[ "$(as_user systemctl --user show -p ActiveState --value "linux-mt5-$writer.service")" == inactive ]]
  [[ "$(as_user systemctl --user show -p UnitFileState --value "linux-mt5-$writer.service")" == disabled ]]
done
if [[ "$resume_late" == false ]]; then
  checkpoint "$runtime_ready"
fi
if [[ -e "$accounts_ready" ]]; then
  checkpoint_matches "$accounts_ready"
  mt5-account --machine book verify-initial "$inputs"
  progress 90 "Recorded account setup completed; verifying live state..."
elif [[ -e /etc/linux-mt5/accounts/prop.json || -e /etc/linux-mt5/accounts/personal.json ]]; then
  # Only resume original saved bindings; no credential prompt or identity change.
  [[ "$resume_late" == true ]]
  mt5-account --machine book resume-initial "$inputs"
  checkpoint "$accounts_ready"
else
  # A crash while importing the encrypted catalogue can repeat that import only
  # when no role has been assigned and neither account observer is running.
  for role in prop personal; do
    [[ "$(systemctl show -p ActiveState --value "linux-mt5-account-$role.service")" == inactive ]]
  done
  mt5-account book install-initial "$inputs"
  checkpoint "$accounts_ready"
fi
progress 92 "Both account setup operations returned successfully; checking final readiness..."
rm -rf -- "$inputs"
stage=final-verification
progress 95 "Verifying installation and startup services..."
echo "Linux-MT5 v2.3.0rc1 | SHA $sha"
final_verify
checkpoint "$complete"
rm -rf -- "$prepared"
progress 100 "Installation verified"
printf 'Linux-MT5 v2.3.0rc1 | Installation: PASS\nWine: %s\n' "$(wine --version)" >&3
printf '%s\n' "${summary[@]}" >&3
printf 'Terminal, observer and Watchdog: active and enabled\nTrading authorization: OFF\nLog: %s\nReboot verification still required.\n' "$log" >&3
