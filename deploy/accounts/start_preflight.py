"""Fail closed when a prior system-manager START cgroup is still active."""
import subprocess
import sys


def check_inactive(role, run=subprocess.run):
    role = role.lower()
    if role not in ("prop", "personal"):
        return False
    unit = "linux-mt5-terminal-start-" + role.upper() + ".service"
    result = run(["systemctl", "--system", "is-active", "--quiet", unit],
                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                 stderr=subprocess.DEVNULL, timeout=10, check=False)
    # systemctl is-active returns 3 only for a known inactive unit.
    return result.returncode == 3


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    return 0 if len(argv) == 1 and check_inactive(argv[0]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
