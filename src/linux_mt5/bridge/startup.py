"""Per-terminal startup coordination, boot identity and read-only readiness."""
from contextlib import ExitStack, contextmanager
import math
import os
from pathlib import Path
import time
from uuid import UUID
from ..contracts import TradeError, require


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


@contextmanager
def coordinated_lock(bridge, path, wait=0):
    deadline = time.monotonic() + wait
    delay = .02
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
            delay = min(.25, delay * 2)
        else:
            break
    # The operation itself is deliberately outside the retry handler.
    with stack:
        yield


def lifecycle_status(record, processes, runtime, boot, uid, managed):
    phase, action = record.get('phase'), record.get('action')
    if len(processes) > 1:
        return 'ambiguous'
    if phase == 'stopped' and action == 'stop':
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
    delay = .05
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
            # Until a current-boot creation/adoption receipt exists, do not call MT5.
            if (phase == 'running' and record.get('runtime') == terminals.runtime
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
        delay = min(.5, delay * 2)


def diagnose_terminal(terminals, terminal_id):
    path = terminals.path(terminal_id)
    try:
        with coordinated_lock(terminals.bridge, path):
            return terminals.inspect(terminal_id, path)
    except TradeError as exc:
        return dict(terminal_id=terminal_id, path=path, status='unknown', managed=False,
                    lifecycle_status='transport_busy' if exc.code == 'TERMINAL_BUSY' else 'unknown',
                    error=exc.code, processes=None, broker_connection_checked=False)
