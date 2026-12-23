#!/usr/bin/env bash
# Update the managed user CLI. Never start, stop or arm trading.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
branch=feat/rc9-2-project-standard
mode=${1:-update}
case "$mode" in check|update|rollback) ;; *) echo 'Usage: bash update.sh [check|update|rollback]' >&2; exit 2;; esac
die() { echo "$*" >&2; exit 1; }
[[ $EUID != 0 ]] || die 'Run as the runtime user'
[[ $(git branch --show-current) == "$branch" ]] || die "Expected $branch"
changes=$(git status --porcelain --untracked-files=all)
[[ -z $changes ]] || die 'Local changes present'
for cmd in python3 flock; do command -v "$cmd" >/dev/null || die "Missing $cmd"; done
python3 -c 'import sys; sys.exit(sys.version_info < (3,11))'
exec 9>"$(git rev-parse --git-path linux-mt5-update.lock)"
flock -n 9 || die 'Another update is running'
old=$(git rev-parse HEAD)
prefix=$HOME/.local/opt/linux-mt5
cli=$HOME/.local/bin/trade
echo "Current $old"
if command -v systemctl >/dev/null; then
  systemctl --user list-units 'linux-mt5-*' --all --no-pager || echo 'User services unverified'
  systemctl list-units 'linux-mt5-account-*' --all --no-pager || echo 'Account services unverified'
fi
health() { "$cli" --version && "$cli" --home "$tmp/health" mt5 health; }
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
if [[ $mode == rollback ]]; then
  bash install.sh rollback
  health
  exit
fi
if [[ $mode == update ]]; then
  case "$(git remote get-url origin)" in
    https://github.com/sina1991/linux-mt5|https://github.com/sina1991/linux-mt5.git|git@github.com:sina1991/linux-mt5.git) ;;
    *) die 'Unexpected origin';;
  esac
  git fetch --no-tags origin "refs/heads/$branch"
  target=$(git rev-parse FETCH_HEAD)
  git merge-base --is-ancestor "$old" "$target" || die 'Non-fast-forward'
  git diff --stat "$old" "$target"
  git merge --ff-only "$target"
  [[ $(git rev-parse HEAD) == "$target" ]] || die "Unexpected HEAD"
  old=$target
fi
python3 scripts/update_handbook.py --check
python3 scripts/file_index.py --check
if ! HOME="$tmp" PYTHONPATH=src python3 -m unittest discover -s tests -v >"$tmp/tests" 2>&1; then
  tail -40 "$tmp/tests"; exit 1
fi
tail -4 "$tmp/tests"
version=$(PYTHONPATH=src python3 -c 'import linux_mt5; print(linux_mt5.__version__)')
changes=$(git status --porcelain --untracked-files=all)
[[ -z $changes && $(git rev-parse HEAD) == "$old" ]] || die "Checkout changed during verification"
echo "Verified source $old version $version"
[[ $mode == check ]] && exit 0
[[ -L $prefix/current && -f $prefix/current/.managed ]] || die 'Install first with bash install.sh'
if [[ -f $prefix/current/.commit && $(cat "$prefix/current/.commit") == "$old" ]]; then
  health
  exit
fi
before=$(readlink -f "$prefix/current")
echo "Previous release $before"
bash install.sh update
if ! health || [[ $("$cli" --version) != "$version" ]]; then
  bash install.sh rollback
  die 'New CLI health failed; restored previous CLI'
fi
printf '%s\n' "$old" > "$prefix/current/.commit"
echo "Installed $old. No database migration or service restart performed."
