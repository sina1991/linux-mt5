"""Per-terminal startup coordination, boot identity and read-only readiness."""
from contextlib import ExitStack, contextmanager
import math
import os
from pathlib import Path
import time
from uuid import UUID
from ..contracts import TradeError, require
from .terminal_policy import denied


def boot_identity():
    try:
        return str(UUID(Path('/proc/sys/kernel/random/boot_id').read_text().strip()))
    except (OSError, ValueError):
        return None


def startup_wait(default=0):
    try:
        value = float(os.environ.get('LINUX_MT5_STARTUP_WAIT', default))
    except ValueError:
        raise TradeError('STARTUP_WAIT_INVALID', 'Invalid startup wait.') from None
    require(math.isfinite(value) and 0 <= value <= 60, 'STARTUP_WAIT_INVALID', 'Startup wait must be 0..60 seconds.')
    return value


def backoff_bounds():
    try:
        initial = float(os.environ.get('LINUX_MT5_LOCK_BACKOFF_INITIAL_MS', 20))
        maximum = float(os.environ.get('LINUX_MT5_LOCK_BACKOFF_MAX_MS', 250))
    except ValueError:
        raise TradeError('STARTUP_WAIT_INVALID', 'Invalid startup backoff.') from None
    require(math.isfinite(initial) and math.isfinite(maximum) and 1 <= initial <= maximum <= 1000,
            'STARTUP_WAIT_INVALID', 'Backoff must satisfy 1 <= initial <= maximum <= 1000 ms.')
    return initial / 1000, maximum / 1000


@contextmanager
def coordinated_lock(bridge, path, wait=0):
    deadline = time.monotonic() + wait
    delay, maximum = backoff_bounds()
    while True:
        stack = ExitStack()
        try:
            stack.enter_context(bridge.terminal_lock('executor:' + path))
            stack.enter_context(bridge.terminal_lock(path))
        except BaseException as exc:
            stack.close()
            remaining = deadline - time.monotonic()
            if not isinstance(exc, TradeError) or exc.code != 'TERMINAL_BUSY' or remaining <= 0:
                raise
            time.sleep(min(delay, remaining))
            if time.monotonic() >= deadline:
                raise
            delay = min(maximum, delay * 2)
        else:
            break
    # The operation itself is deliberately outside the retry handler.
    with stack:
        yield


def lifecycle_status(record, processes, runtime, boot, uid, managed):
    phase, action = record.get('phase'), record.get('action')
    if len(processes) > 1:
        return 'ambiguous'
    if phase == 'stopped' and action == 'stop' and not processes:
        return 'manually_stopped'
    if phase in ('starting', 'unknown', 'stopping', 'stop_pending'):
        return 'unknown'
    if managed:
        return 'running_managed'
    if record.get('identity') and (record.get('runtime') != runtime or not boot
                                   or record.get('boot_id') != boot or record.get('runtime_uid') != uid or processes):
        return 'stale_identity'
    return 'running_unmanaged' if processes else 'missing'


@contextmanager
def ready_terminal(terminals, terminal_id, timeout):
    path = terminals.path(terminal_id)
    deadline = time.monotonic() + timeout
    delay, maximum = backoff_bounds()
    reason = 'TERMINAL_NOT_READY'
    while True:
        stack = ExitStack()
        ready = None
        try:
            stack.enter_context(coordinated_lock(terminals.bridge, path))
            record = terminals.record(path)
            phase = record.get('phase')
            require(phase not in ('stopping', 'stop_pending') and not (phase == 'stopped' and record.get('action') == 'stop'),
                    'TERMINAL_STOPPED', 'Explicit lifecycle stop blocks attachment.')
            require(phase not in ('starting', 'unknown'),
                    'TERMINAL_START_UNCONFIRMED', 'Lifecycle requires operator review.')
            policy_reason = denied(terminals.desired(path), terminals.boot, 'attachment')
            require(policy_reason in (None, 'TERMINAL_NOT_READY'), policy_reason or 'TERMINAL_POLICY_INVALID',
                    'Desired state blocks attachment.')
            # Until a current-boot creation/adoption receipt exists, do not call MT5.
            if (policy_reason is None and phase == 'running' and record.get('runtime') == terminals.runtime
                    and terminals.boot and record.get('boot_id') == terminals.boot
                    and record.get('runtime_uid') == terminals.uid):
                observed = terminals.inspect(terminal_id, path)
                if observed['status'] == 'running' and observed['managed']:
                    ready = observed['processes'][0]
                elif observed['status'] in ('running', 'ambiguous', 'unknown'):
                    raise TradeError('TERMINAL_IDENTITY_UNVERIFIED', 'Process identity requires operator review.')
            reason = 'TERMINAL_NOT_READY'
        except BaseException as exc:
            stack.close()
            if not isinstance(exc, TradeError) or exc.code != 'TERMINAL_BUSY':
                raise
            reason = exc.code
        if ready is not None:
            # Hold the same two locks across attachment; never retry the body.
            with stack:
                yield ready
            return
        stack.close()
        remaining = deadline - time.monotonic()
        require(remaining > 0, reason, 'Terminal readiness deadline expired.')
        time.sleep(min(delay, remaining))
        require(time.monotonic() < deadline, reason, 'Terminal readiness deadline expired.')
        delay = min(maximum, delay * 2)


@contextmanager
def managed_attachment(bridge, entry, timeout=0):
    # Local imports keep the orchestration out of the lower-level lock module.
    from .terminals import Terminals
    from .settings import terminal_key
    path = entry.get('terminal')
    require(path is not None, 'TERMINAL_NOT_ASSIGNED', 'Assign a Terminal first.')
    matches = [name for name, value in bridge.config.get('terminals', {}).items()
               if terminal_key(value['path']) == terminal_key(path)]
    require(len(matches) == 1, 'TERMINAL_NOT_REGISTERED', 'Register the unique Terminal path first.')
    # The same Bridge owns both locks and all Worker calls. Its RLock/held-key
    # guard reuses an existing file-lock lease without a second flock.
    with ready_terminal(Terminals(bridge), matches[0], timeout) as expected:
        yield expected


def diagnose_terminal(terminals, terminal_id):
    path = terminals.path(terminal_id)
    try:
        with coordinated_lock(terminals.bridge, path):
            return terminals.inspect(terminal_id, path)
    except TradeError as exc:
        return dict(terminal_id=terminal_id, path=path, status='unknown', managed=False,
                    lifecycle_status='transport_busy' if exc.code == 'TERMINAL_BUSY' else 'unknown',
                    error=exc.code, processes=None, broker_connection_checked=False)
