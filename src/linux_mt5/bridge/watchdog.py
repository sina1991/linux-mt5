"""One bounded process check. No account login, orders, adoption or forced stops."""
import time
import math
from .startup import coordinated_lock, startup_wait
from .settings import terminal_key
from .terminal_policy import denied


def check_terminal(terminals, terminal_id, *, recover=False):
    path = terminals.path(terminal_id)
    bridge = terminals.bridge
    store = terminals.store
    key = 'watchdog:' + terminal_key(path)
    with coordinated_lock(bridge, path, startup_wait()):
        status = terminals.inspect(terminal_id, path)
        record = terminals.record(path)
        history = store.state(key, {})
        now = time.monotonic()
        # Persist a boot-scoped monotonic budget. On migration/reboot, carry
        # the previous count conservatively for a new full window rather than
        # allowing a wall-clock jump to reset recovery attempts.
        legacy = history.get('attempts', [])
        recorded = history.get('monotonic_attempts', legacy)
        migrated = history.get('boot_id') != terminals.boot or 'monotonic_attempts' not in history
        if migrated:
            attempts = [now]*min(len(recorded),3)
        else:
            attempts = [t for t in recorded if type(t) in (float,int) and math.isfinite(t) and t > now-300]
        if len(attempts) != len(recorded) and not migrated and any(
                type(t) not in (float,int) or not math.isfinite(t) for t in recorded):
            attempts = [now]*3
            migrated = True
        result = dict(terminal_id=terminal_id, observed=status['status'],
                      managed=status['managed'], phase=record.get('phase'),
                      broker_connection_checked=False, attempts=len(attempts))

        def report(reason):
            return dict(result, status=reason)

        if record.get('runtime') != terminals.runtime:
            return report('unmanaged')
        desired = terminals.desired(path)
        if record.get('phase') != 'running':
            if record.get('phase') == 'stopped':
                return report('manual_stop' if not desired['desired_running'] else 'policy_blocked') | {
                    'desired': desired, 'stop_reason': 'TERMINAL_STOPPED'}
            return report('review')
        if not terminals.boot or record.get('boot_id') != terminals.boot or record.get('runtime_uid') != terminals.uid:
            return report('review')
        if status['status'] == 'running':
            return report('healthy' if status['managed'] else 'review')
        identity = record.get('identity') or {}
        if (status['status'] != 'stopped' or record.get('action') not in ('start','adopt')
                or type(identity.get('pid')) is not int or identity['pid'] <= 0
                or not isinstance(identity.get('created'),str) or not identity['created'].isdigit()
                or terminal_key(identity.get('path')) != terminal_key(path)):
            return report('review')
        if not recover:
            return report('missing')
        reason = denied(desired, terminals.boot, 'recovery')
        if reason:
            return report('manual_stop' if reason == 'TERMINAL_STOPPED' else 'policy_blocked') | {'stop_reason': reason}

        if migrated and attempts:
            with store.transaction():
                store.set_state(key,dict(attempts=[time.time()]*len(attempts),boot_id=terminals.boot,
                                         monotonic_attempts=attempts))
        if len(attempts) >= 3 or (attempts and now-max(attempts) < 30):
            return report('rate_limited')
        # Consume the attempt before crossing the process boundary, even on timeout.
        with store.transaction():
            wall = time.time()
            store.set_state(key, dict(attempts=[wall]*len(attempts)+[wall], boot_id=terminals.boot,
                                     monotonic_attempts=attempts+[now]))
            store.event('terminal.recovery_attempt', dict(terminal_id=terminal_id))
        result['attempts'] += 1
        after = terminals.start_locked(terminal_id, path, purpose='recovery')
        result.update(observed=after['status'], managed=after['managed'], phase=after['last_operation'])
        if after['status'] != 'running' or not after['managed'] or after.get('already_running'):
            return report('review')
        terminals.event('recovered',terminal_id)
        return report('recovered')
