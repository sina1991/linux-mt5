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
    deadline = clock() + 15
    valid_active_states = {
        "active", "activating", "deactivating", "inactive",
        "failed", "reloading", "maintenance",
    }
    while (remaining := deadline - clock()) > 0:
        try:
            result = run(["systemctl", "--system", "show",
                      "--property=ActiveState,MainPID", unit],
                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                     stderr=subprocess.DEVNULL, text=True, timeout=min(remaining, 10), check=False)
        except subprocess.TimeoutExpired:
            return False
        if result.returncode != 0 or clock() >= deadline:
            return False

        properties = {}
        for line in result.stdout.splitlines():
            key, separator, value = line.partition("=")
            if not separator or not key:
                return False
            if key in ("ActiveState", "MainPID"):
                if key in properties:
                    return False
                properties[key] = value

        if set(properties) != {"ActiveState", "MainPID"}:
            return False
        active = properties["ActiveState"]
        main_pid = properties["MainPID"]
        if active not in valid_active_states or not main_pid.isascii() or not main_pid.isdigit():
            return False
        main_pid = int(main_pid)

        # ExitType=cgroup keeps ActiveState=active after the notify helper exits;
        # MainPID=0 proves the child, not the helper, owns the remaining cgroup.
        if active == "active" and main_pid == 0:
            return True
        if active not in ("activating", "active"):
            return False
        sleep(0.2)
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
