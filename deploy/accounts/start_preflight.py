"""Fail closed unless the role's START cgroup is ready for a new lifecycle."""
import subprocess
import sys
import time


def unit_for(role):
    role = role.lower()
    if role not in ("prop", "personal"):
        return None
    return "linux-mt5-terminal-start-" + role.upper() + ".service"


def check_inactive(role, run=subprocess.run):
    unit = unit_for(role)
    if unit is None:
        return False
    result = run(["systemctl", "--system", "is-active", "--quiet", unit],
                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                 stderr=subprocess.DEVNULL, timeout=10, check=False)
    # systemctl is-active returns 3 only for a known inactive unit.
    return result.returncode == 3


def check_owned(role, run=subprocess.run, sleep=time.sleep, clock=time.monotonic):
    unit = unit_for(role)
    if unit is None:
        return False
    deadline = clock() + 5
    while clock() < deadline:
        result = run(["systemctl", "--system", "show",
                      "--property=ActiveState,MainPID", "--value", unit],
                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                     stderr=subprocess.DEVNULL, text=True, timeout=10, check=False)
        if result.returncode != 0:
            return False
        values = result.stdout.splitlines()
        if len(values) != 2:
            return False
        active, main_pid = values
        # ExitType=cgroup keeps ActiveState=active after the notify helper exits;
        # MainPID=0 proves the child, not the helper, owns the remaining cgroup.
        if active == "active" and main_pid == "0":
            return True
        if active not in ("activating", "active"):
            return False
        sleep(0.05)
    return False


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) == 1:
        return 0 if check_inactive(argv[0]) else 1
    if len(argv) == 2 and argv[0] == "--owned":
        return 0 if check_owned(argv[1]) else 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
