#!/usr/bin/env bash
set -euo pipefail
# No sudo, no Wine mutation, no activation of trading services.
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
prefix="${LINUX_MT5_INSTALL_DIR:-$HOME/.local/opt/linux-mt5}"
python3 -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ required"'
mkdir -p "$prefix" "$HOME/.local/bin"
python3 -m venv "$prefix/venv"
"$prefix/venv/bin/python" -m pip install "$root"
link="$HOME/.local/bin/trade"
if [[ -e "$link" || -L "$link" ]]; then
    [[ "$(readlink "$link" || true)" == "$prefix/venv/bin/trade" ]] || { echo "Existing trade at $link; leaving it untouched"; exit 1; }
else
    ln -s "$prefix/venv/bin/trade" "$link"
fi
"$prefix/venv/bin/trade" --version
scratch="$(mktemp -d)"
trap 'rm -rf -- "$scratch"' EXIT
"$prefix/venv/bin/trade" --home "$scratch" mt5 health
echo "Installed. No trading service enabled."
