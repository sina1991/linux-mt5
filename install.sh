#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# A downloaded script has no checkout next to it. Keep the existing local CLI
# install/update/rollback interface for development and coordinated upgrades.
if [[ "${1:-}" == --fresh || "${1:-}" == --resume-accounts || "${1:-}" == --repair-boot || ! -f "$root/scripts/deploy.py" ]]; then
  [[ ${EUID} -eq 0 ]] || { echo "Run the fresh installer with sudo." >&2; exit 2; }
  mode="${1:---fresh}"
  [[ $# -le 2 && ( "$mode" == --fresh || "$mode" == --resume-accounts || "$mode" == --repair-boot ) ]] || exit 2
  if [[ "$mode" == --resume-accounts || "$mode" == --repair-boot ]]; then
    [[ $# -eq 1 && -f /var/lib/linux-mt5-fresh/sha &&
       "$(cat /var/lib/linux-mt5-fresh/sha)" == b559490160ed3063bc0f1b51e31e80774b8c4204 &&
       -x /usr/local/sbin/mt5-account ]] || {
      echo "Resume requires the known interrupted A2-0023 installation." >&2; exit 2;
    }
  fi
  # Stable installs use the published immutable release tag. The legacy repair
  # paths retain their original reviewed candidate pin.
  if [[ "$mode" == --resume-accounts || "$mode" == --repair-boot ]]; then
    ref=307f41b444d21fe5f189ccdb297b4179bd75e906
  else
    ref="${2:-v2.2.0}"
  fi
  [[ "$ref" =~ ^([a-f0-9]{40}|v[0-9]+\.[0-9]+\.[0-9]+)$ ]] || { echo "Expected a release tag or exact commit SHA." >&2; exit 2; }
  . /etc/os-release
  [[ "$ID" == ubuntu && "$VERSION_ID" == 24.04 && "$(uname -m)" == x86_64 ]] || { echo "Expected Ubuntu 24.04 amd64" >&2; exit 2; }
  export DEBIAN_FRONTEND=noninteractive
  umask 022
  log="$(mktemp /var/log/linux-mt5-install.XXXXXXXX.log)"
  export LINUX_MT5_INSTALL_LOG="$log"
  printf "[  0%%] Preparing installer...\n" | tee -a "$log"
  public_step() { "$@" 2>&1 | tee -a "$log"; }
  trap 'printf "Installer bootstrap failed. Log: %s\n" "$log" >&2' ERR
  if ! command -v git >/dev/null || ! command -v python3 >/dev/null || ! command -v nano >/dev/null || ! command -v sudo >/dev/null; then
    public_step apt-get update
    public_step apt-get -o Dpkg::Use-Pty=0 install -y --no-install-recommends git ca-certificates curl python3 nano sudo
  fi
  install -d -m 0755 /opt/linux-mt5
  work="$(mktemp -d /opt/linux-mt5/.checkout.XXXXXXXX)"
  trap 'rm -rf -- "$work"' EXIT
  git -C "$work" init -q
  git -C "$work" remote add origin https://github.com/sina1991/linux-mt5.git
  public_step git -C "$work" fetch --depth 1 --progress origin "$ref"
  git -C "$work" checkout -q --detach FETCH_HEAD
  sha="$(git -C "$work" rev-parse HEAD)"
  [[ ! "$ref" =~ ^[a-f0-9]{40}$ || "$sha" == "$ref" ]] || exit 2
  target="/opt/linux-mt5/$sha"
  if [[ -e "$target" ]]; then
    [[ ! -L "$target" && "$(git -C "$target" rev-parse HEAD)" == "$sha" && -z "$(git -C "$target" status --porcelain)" ]] || exit 2
  else
    chmod 0755 "$work"
    mv "$work" "$target"
  fi
  if [[ "$mode" == --resume-accounts ]]; then
    # Use the verified candidate control plane only; do not reinstall or change
    # running helper payloads, the installed release pointer, or the host marker.
    python3 -I "$target/deploy/accounts/manager.py" book resume-initial
    exit
  fi
  if [[ "$mode" == --repair-boot ]]; then
    bash "$target/scripts/repair_boot.sh"
    exit
  fi
  bash "$target/scripts/fresh_install.sh"
  exit
fi
case "${1:-install}" in
  --ubuntu)
    shift
    if [[ $EUID -eq 0 ]]; then echo "Use a regular deployment user with sudo." >&2; exit 2; fi
    . /etc/os-release
    [[ "$ID" == ubuntu && "$VERSION_ID" == 24.04 && "$(uname -m)" == x86_64 ]] || { echo "Expected Ubuntu 24.04 amd64" >&2; exit 2; }
    # The amd64 Python installer uses a 32-bit bootstrapper under Wine 9.
    sudo dpkg --add-architecture i386
    sudo apt-get update
    sudo apt-get install -y python3 python3-venv xvfb xauth x11-utils ca-certificates dbus-user-session
    [[ "$(wine --version)" == wine-11.0 ]] || { echo "WineHQ 11.0 required; use --fresh for automated dependencies." >&2; exit 2; }
    python3 "$root/scripts/deploy.py" install
    "$HOME/.local/bin/mt5-admin" units
    if [[ " $* " != *" --interactive "* ]]; then
      "$HOME/.local/bin/mt5-admin" service display start
      eval "$("$HOME/.local/bin/mt5-admin" env)"
    fi
    "$HOME/.local/bin/mt5-admin" provision "$@"
    ;;
  *) exec python3 "$root/scripts/deploy.py" "$@" ;;
esac
