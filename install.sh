#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
case "${1:-install}" in
  --ubuntu)
    shift
    if [[ $EUID -eq 0 ]]; then echo "Use a regular deployment user with sudo." >&2; exit 2; fi
    . /etc/os-release
    [[ "$ID" == ubuntu && "$VERSION_ID" == 24.04 && "$(uname -m)" == x86_64 ]] || { echo "Expected Ubuntu 24.04 amd64" >&2; exit 2; }
    # The amd64 Python installer uses a 32-bit bootstrapper under Wine 9.
    sudo dpkg --add-architecture i386
    sudo apt-get update
    sudo apt-get install -y python3 python3-venv wine wine64 wine32:i386 xvfb xauth x11-utils ca-certificates dbus-user-session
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
