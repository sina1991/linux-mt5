#!/usr/bin/env bash
# Owner-run, fixed diagnostic only. stdout is a complete sanitized report.
set -euo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
export LC_ALL=C
cd /
root=/root/linux-mt5-reports
checker=/root/mt5-vps-check-7e209920.py
sha=7e209920f0b77caa6111ae9bf2f8e53982e8b658bdfe735694bb003645c9bf35
ref=6d0ac5e3773bc3a03a9d1b90e154dcccc21bec3d
fail() { printf '%s\n' "$1" >&2; exit 1; }
[[ $EUID == 0 ]] || fail ROOT_REQUIRED
[[ ! -L "$root" ]] || fail REPORT_DIRECTORY_UNTRUSTED
mkdir -p -m 700 -- "$root"
[[ $(stat -c '%u:%a' "$root") == 0:700 ]] || fail REPORT_DIRECTORY_UNTRUSTED
exec 8>"$root/.lock"
flock -n 8 || fail REPORT_BUSY
tmp=$(mktemp "$root/.report.XXXXXXXX")
trap 'rm -f -- "$tmp"' EXIT
last="$root/last.txt"
if [[ $# == 1 && $1 == last ]]; then
    [[ -f "$last" && ! -L "$last" && $(stat -c '%u:%a' "$last") == 0:600 ]] || fail NO_TRUSTED_REPORT
    printf '%s\n' 'REPLAY: previous report only, no live probe' >&2
    { printf '%s\n' 'REPLAY=YES HISTORICAL_ONLY'; cat "$last"; } >"$tmp"
else
    case "${1:-}" in
        1|2.1|2.2|2.3|2.4|2.5|3.1|3.2|4|5.1|5.2|5.3|6.1|6.2|6.3|7.1|7.2|7|8|9|10) ;;
        *) fail INVALID_STEP ;;
    esac
    if [[ $# != 1 ]]; then
        if [[ $# == 2 && ( $1 == 2.3 || $1 == 3.1 ) && $2 == --evidence ]]; then :
        elif [[ $# == 3 && ( $1 == 9 || $1 == 10 ) && $2 == --before && $3 =~ ^[0-9a-f]{16}$ ]]; then :
        else fail INVALID_ARGUMENTS
        fi
    fi
    if [[ ! -e "$checker" && ! -L "$checker" ]]; then
        curl -q -fsSL --max-time 40 --proto '=https' --proto-redir '=https' \
          "https://raw.githubusercontent.com/sina1991/linux-mt5/$ref/scripts/vps_check.py" >"$tmp"
        printf '%s  %s\n' "$sha" "$tmp" | sha256sum --check --status || fail CHECKER_HASH_MISMATCH
        ln -T "$tmp" "$checker"
        rm -- "$tmp"
        tmp=$(mktemp "$root/.report.XXXXXXXX")
    fi
    [[ -f "$checker" && ! -L "$checker" && $(stat -c '%u:%a' "$checker") == 0:600 ]] || fail CHECKER_UNTRUSTED
    printf '%s  %s\n' "$sha" "$checker" | sha256sum --check --status || fail CHECKER_HASH_MISMATCH
    rc=0
    /usr/bin/python3 -I -B "$checker" "$@" >"$tmp" 2>/dev/null || rc=$?
    case "$rc" in 0) result=PASS ;; 2) result=BLOCKED ;; 3) result=REVIEW ;; *) fail CHECKER_INTERRUPTED ;; esac
    [[ $(tail -n1 "$tmp") == "RESULT=$result authorization=NONE" ]] || fail INCOMPLETE_REPORT
    grep -Eq '^UTC=.* step=[0-9.]+ target=[a-f0-9]{40}$' "$tmp" || fail MISSING_HEADER
    [[ $(stat -c %s "$tmp") -le 16384 ]] || fail REPORT_TOO_LARGE
    if grep -q '[^ -~]' "$tmp"; then fail NON_PRINTABLE_REPORT; fi
    history=$(mktemp "$root/$(date -u +%Y%m%dT%H%M%SZ)-$1-XXXXXXXX")
    cat "$tmp" >"$history"
    mv -Tf "$tmp" "$last"
    tmp=$(mktemp "$root/.report.XXXXXXXX")
    cat "$last" >"$tmp"
fi
cat "$tmp"
if [[ -t 1 ]]; then
    printf '\033]52;c;%s\a' "$(base64 -w0 "$tmp")"
    printf '\nClipboard request sent. Check UTC and step before pasting.\n' >&2
fi
# Transport succeeded. The report's RESULT line carries the diagnostic outcome.
