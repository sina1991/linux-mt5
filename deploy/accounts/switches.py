"""Per-role monitor switches. No authority over trading, credentials or terminals."""
import subprocess

from profiles import ROLES, require, permitted


def inspect_service(role, env):
    require(role in ROLES, 'UNKNOWN_ROLE')
    result = subprocess.run(['systemctl','show','linux-mt5-account-'+role+'.service',
                             '--property=LoadState,ActiveState,UnitFileState'],
                            capture_output=True,text=True,env=env,timeout=10)
    fields = dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)
    require(result.returncode == 0 and fields.get('LoadState') == 'loaded'
            and fields.get('ActiveState') in ('active','inactive','failed','activating','deactivating','reloading')
            and fields.get('UnitFileState') in ('enabled','disabled','enabled-runtime'),
            'MONITOR_STATE_UNAVAILABLE')
    return dict(runtime=fields['ActiveState'],boot=fields['UnitFileState'])


def control(role, target, mode, admin):
    """Runtime and persistent enablement are deliberately separate."""
    require(role in ROLES and target in ('monitor','autostart') and mode in ('show','on','off'),
            'INVALID_SWITCH')
    def inspect():
        return inspect_service(role, admin.SAFE_ENV)

    with admin.config_lock():
        before = inspect()
        running = target == 'monitor'
        field = 'runtime' if running else 'boot'
        desired = (('active' if running else 'enabled') if mode == 'on'
                   else ('inactive' if running else 'disabled'))
        result = dict(role=role,target=target,changed=False,trading_authorized=False,
                      broker_connection_checked=False,**before)
        if mode == 'show':
            return result
        if mode == 'on':
            p = admin.profile(role)
            permitted(p)
            require(p['enabled'] and p['dry_run'] is True,'ACCOUNT_DISABLED')
            admin.local('check-one',role)
            if before[field] != desired:
                verified = admin.credential_operation(role,'status')
                require(verified.get('ok') is True and verified.get('master_permission_observed') is True
                        and verified.get('trading_authorized') is False,'MASTER_ACCESS_UNVERIFIED')
                result['broker_connection_checked'] = True
        if before[field] == desired:
            return result
        if running and mode == 'on':
            admin.systemctl('reset-failed',role)
        action = ('start' if running else 'enable') if mode == 'on' else ('stop' if running else 'disable')
        admin.systemctl(action,role)
        after = inspect()
        require(after[field] == desired or (running and mode=='off' and after[field]=='failed'),
                'MONITOR_CHANGE_UNCONFIRMED')
        return dict(result,changed=True,**after)
