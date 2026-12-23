"""Pure desired-state policy, independent of process ownership and broker I/O."""
from ..contracts import require

SWITCHES = ('enabled', 'autostart', 'watchdog_recovery')


def defaults():
    return dict(schema_version=1, enabled=True, desired_running=False, autostart=False,
                watchdog_recovery=True, hold_boot=None, hold_reason=None)


def validate_policy(value):
    require(isinstance(value, dict) and set(value) == set(defaults())
            and type(value['schema_version']) is int and value['schema_version'] == 1
            and all(type(value[k]) is bool for k in (*SWITCHES, 'desired_running')),
            'TERMINAL_POLICY_INVALID', 'Invalid desired-state record.')
    require((value['hold_boot'] is None and value['hold_reason'] is None)
            or (isinstance(value['hold_boot'], str) and bool(value['hold_boot'])
                and value['hold_reason'] in ('temporary', 'shutdown', 'restart')),
            'TERMINAL_POLICY_INVALID', 'Invalid boot-scoped hold.')
    return dict(value)


def view(saved, legacy, boot):
    value = defaults() if saved is None else validate_policy(saved)
    source = ('legacy_stop' if legacy.get('phase') == 'stopped' and legacy.get('action') == 'stop'
              else 'unconfigured') if saved is None else 'persisted'
    held = value['hold_boot'] is not None and (not boot or value['hold_boot'] == boot)
    return dict(value, source=source, hold_active=held)


def denied(state, boot, purpose):
    require(purpose in ('explicit', 'autostart', 'recovery', 'attachment'),
            'TERMINAL_POLICY_INVALID', 'Unknown lifecycle purpose.')
    if not state['enabled']:
        return 'TERMINAL_DISABLED'
    if purpose == 'explicit':
        return None if boot else 'BOOT_ID_UNAVAILABLE'
    if not boot:
        return 'BOOT_ID_UNAVAILABLE'
    if state['source'] == 'unconfigured':
        return 'TERMINAL_NOT_READY'
    if not state['desired_running'] or state['hold_active']:
        return 'TERMINAL_STOPPED'
    if purpose == 'autostart' and not state['autostart']:
        return 'TERMINAL_AUTOSTART_DISABLED'
    if purpose == 'recovery' and not state['watchdog_recovery']:
        return 'TERMINAL_RECOVERY_DISABLED'
    return None


def transition(state, action, boot, switch=None, value=None):
    current = {key: state[key] for key in defaults()}
    if action == 'resume':
        require(current['enabled'] and boot, 'TERMINAL_DISABLED' if not current['enabled'] else 'BOOT_ID_UNAVAILABLE',
                'Enable the terminal and verify boot identity before resuming.')
        current.update(desired_running=True, hold_boot=None, hold_reason=None)
    elif action == 'persistent':
        current.update(desired_running=False, hold_boot=None, hold_reason=None)
    elif action in ('temporary', 'shutdown', 'restart'):
        require(boot, 'BOOT_ID_UNAVAILABLE', 'A boot-scoped hold requires boot identity.')
        current.update(hold_boot=boot, hold_reason=action)
    elif action == 'configure':
        require(switch in SWITCHES and type(value) is bool,
                'TERMINAL_POLICY_INVALID', 'Invalid desired-state switch.')
        current[switch] = value
    else:
        require(False, 'TERMINAL_POLICY_INVALID', 'Unknown desired-state transition.')
    return validate_policy(current)
