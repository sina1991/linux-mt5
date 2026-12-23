"""Persisted monotonic reconciliation schedule. Never infer a fill from elapsed time."""
from pathlib import Path
import time


def boot_id():
    try:
        return Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    except OSError:
        return None


BOOT = boot_id()


def start(state):
    state['recovery'] = dict(boot=BOOT, origin=time.monotonic(), wall=state['started_at'], checks=[])


def elapsed(state):
    clock = state.get('recovery', {})
    if BOOT and clock.get('boot') == BOOT and clock.get('wall') == state['started_at']:
        return max(0, time.monotonic() - clock['origin'])
    # Old ledgers and reboot cannot reuse a monotonic origin.
    age = time.time() - state['started_at']
    return age if age >= 0 else 30


def record(state, began, statuses):
    """Charge a check to its start window, not to the time a slow read returned."""
    clock = state.setdefault('recovery', {'checks': []})
    ended = max(began, elapsed(state))
    for due in range(5 + 5*len(clock['checks']), 31, 5):
        if ended < due:
            break
        if began < due and ended < due + 5:
            break
        hit = due <= began < due + 5
        clock['checks'].append(dict(due=due, started=round(began,3), ended=round(ended,3),
                                    outcome='observed' if hit else 'missed',
                                    statuses=statuses if hit else []))
    return ended


def delay(state, interval):
    if state['status'] not in ('review', 'opening'):
        return interval
    due = 5 + 5*len(state.get('recovery', {}).get('checks', []))
    return min(interval, max(0, due-elapsed(state))) if due <= 30 else interval
