"""Install the optional root-managed observers from a trusted checkout."""
import argparse
import grp
import json
import stat
import os
from pathlib import Path
import pwd
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
LIB = Path('/usr/local/libexec/linux-mt5-accounts')
BASE = Path('/etc/linux-mt5')
UNITS = Path('/etc/systemd/system')
POLKIT = Path('/etc/polkit-1/rules.d')
ROLES = ('personal', 'prop')


def render(user, group, uid, home, display):
    if (uid <= 0 or not all(re.fullmatch('[a-z_][a-z0-9_-]*', s) for s in (user, group))
            or not re.fullmatch('/[a-zA-Z0-9_/-]+', home) or home == '/'
            or not re.fullmatch(':[0-9]+', display)):
        raise ValueError('Unsafe runtime parameters')
    paths = [HERE / (name + '.py') for name in (
        'audit_adapter', 'bridge_admin', 'credential_run', 'live_validate',
        'manager', 'account_book', 'catalogue_v2', 'profile_plan', 'profile_engine', 'profile_runtime', 'model_book', 'watchdog_systemd', 'switches', 'persistent_service', 'profiles', 'rpc_client', 'check_systemd_credentials', 'start_preflight')]
    paths.append(HERE.parents[1] / 'scripts/rc9_preflight.py')
    paths.extend(HERE/name for name in ('linux-mt5-terminal-start-PROP.service', 'linux-mt5-terminal-start-PERSONAL.service', 'linux-mt5-terminal-stop-PROP.service', 'linux-mt5-terminal-stop-PERSONAL.service', 'linux-mt5-terminal.rules'))
    for path in paths + [HERE / 'mt5-account'] + list(HERE.glob('linux-mt5-account-*.service')):
        dest = LIB / path.name
        if path.suffix == '.service':
            dest = UNITS / path.name
        elif path.suffix == '.rules':
            dest = POLKIT / '50-linux-mt5-terminal.rules'
        elif path.name == 'mt5-account':
            dest = Path('/usr/local/sbin/mt5-account')
        data = path.read_text().replace('/home/linux-mt5', home).replace('@UID@', str(uid))
        data = data.replace(':97', display).replace('User=linux-mt5', 'User='+user)
        if path.suffix == '.rules':
            data = data.replace('subject.user == "linux-mt5"', 'subject.user == "'+user+'"')
        data = data.replace('Group=linux-mt5', 'Group='+group)
        data = data.replace("'-u','linux-mt5'", "'-u','"+user+"'")
        data = data.replace("getpwnam('linux-mt5')", f"getpwnam('{user}')")
        data = data.replace('getgrnam("linux-mt5")', f'getgrnam("{group}")')
        if path.suffix == '.py':
            compile(data, path.name, 'exec')
        yield dest, data


def compare_files(files):
    """Compare only rendered application files. Never follow a destination symlink."""
    result = {}
    for path, data in files.items():
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode):
                state = 'unexpected_type'
            elif info.st_uid != 0 or info.st_mode & 0o022:
                state = 'unsafe_permissions'
            elif path.name == 'mt5-account' and not info.st_mode & 0o100:
                state = 'not_executable'
            elif info.st_size != len(data.encode()):
                state = 'different'
            else:
                fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                with os.fdopen(fd, 'rb') as stream:
                    opened = os.fstat(fd)
                    if not os.path.samestat(info,opened):
                        state = 'changed_during_check'
                    else:
                        state = 'matched' if stream.read(info.st_size+1) == data.encode() else 'different'
        except FileNotFoundError:
            state = 'missing'
        except OSError:
            state = 'unreadable'
        result[str(path)] = state
    return result


def ensure_library_directory(path=LIB):
    """Create the root-owned helper payload directory on a fresh host."""
    if path.is_symlink():
        raise SystemExit('Untrusted destination: '+str(path))
    parent = path.parent
    if not parent.exists():
        parent.mkdir(mode=0o755, parents=True)
        parent.chmod(0o755)  # mkdir obeys the installer's private umask
    if parent.is_symlink() or (parent.stat().st_mode & 0o022):
        raise SystemExit('Untrusted helper parent: '+str(parent))
    if parent.stat().st_mode & 0o055 != 0o055:
        # Only repair the known root-owned directory created by the old installer.
        if parent == Path('/usr/local/libexec') and parent.stat().st_uid == 0 and stat.S_IMODE(parent.stat().st_mode) == 0o700:
            parent.chmod(0o755)
        else:
            raise SystemExit('Helper parent is not traversable: '+str(parent))
    path.mkdir(mode=0o755, exist_ok=True)
    path.chmod(0o755)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['install', 'uninstall', 'check'])
    parser.add_argument('--user', default='linux-mt5')
    parser.add_argument('--display', default=':97')
    args = parser.parse_args()
    user = pwd.getpwnam(args.user)
    group = grp.getgrgid(user.pw_gid)
    if not user.pw_gid:
        raise SystemExit('Dedicated group required')
    files = dict(render(args.user, group.gr_name, user.pw_uid, user.pw_dir, args.display))
    if args.action == 'check':
        states = compare_files(files)
        print(json.dumps(dict(files=states,all_matched=all(s=='matched' for s in states.values()),
                              changed=False),indent=2))
        return
    if os.geteuid():
        raise SystemExit('Root required')
    os.umask(0o077)
    if args.action != 'check' and (not POLKIT.is_dir() or POLKIT.is_symlink()):
        raise SystemExit('Polkit rules directory unavailable')
    for role in ROLES:
        unit = f'linux-mt5-account-{role}.service'
        state = subprocess.check_output(['systemctl','show','-p','ActiveState','--value',unit],text=True).strip()
        if state != 'inactive':
            raise SystemExit('Stop observer first: '+unit)
    for path in (*files, LIB, BASE, BASE/'accounts', BASE/'credentials', BASE/'policy.json', POLKIT):
        if path.is_symlink() or (path.exists() and (path.stat().st_uid or path.stat().st_mode & 0o022)):
            raise SystemExit('Untrusted destination: '+str(path))
    if args.action == 'uninstall':
        for path, data in files.items():
            if path.exists() and path.read_text() != data:
                raise SystemExit('Changed file: '+str(path))
        for path in files:
            if path.exists() and path.parent == UNITS and path.name.startswith('linux-mt5-account-'):
                subprocess.run(['systemctl','disable',path.name],check=True)
            path.unlink(missing_ok=True)
    else:
        ensure_library_directory(LIB)
        subprocess.run(['systemd-creds','setup'],check=True)
        for directory in (BASE, BASE/'accounts', BASE/'credentials'):
            directory.mkdir(exist_ok=True)
            os.chown(directory,0,user.pw_gid)
            directory.chmod(0o700 if directory.name=='credentials' else 0o750)
        policy = BASE/'policy.json'
        if not policy.exists():
            policy.write_text('{"order_execution_authorized":false,"authorized_demo_identities":{}}\n')
            os.chown(policy,0,user.pw_gid)
            policy.chmod(0o640)
        LIB.chmod(0o755)
        for path, data in files.items():
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,mode='w') as stream:
                stream.write(data)
                os.fchmod(stream.fileno(),0o755 if path.name=='mt5-account' else 0o644)
            os.replace(stream.name,path)
    subprocess.run(['systemctl','daemon-reload'],check=True)


if __name__ == '__main__':
    main()
