"""Provision a dedicated Wine prefix with separate portable MT5 slots."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from ..bridge.settings import Settings, initialize, terminal_key

PYTHON = r'C:\LinuxMT5Python\python.exe'
SLOTS = ('PROP','PERSONAL')


def checked(path, expected):
    path=Path(path).resolve(strict=True)
    with path.open('rb') as stream:
        if not expected or hashlib.file_digest(stream,'sha256').hexdigest()!=expected.lower():
            raise ValueError('Installer SHA256 mismatch')
    return path


def slot_path(name):
    return 'C:\\LinuxMT5\\'+name+'\\terminal64.exe'


def copy_slots(source, prefix):
    source = Path(source).resolve(strict=True)
    if not (source/'terminal64.exe').is_file() or source.is_relative_to(prefix/'drive_c/LinuxMT5'):
        raise ValueError('Use a clean MT5 source directory outside managed slots')
    slots=prefix/'drive_c/LinuxMT5'
    slots.mkdir(parents=True,exist_ok=True)
    if slots.is_relative_to(source):
        raise ValueError('Source contains destination')
    for name in SLOTS:
        dest=slots/name
        if dest.exists():
            if not (dest/'.linux-mt5-slot').is_file() or not (dest/'terminal64.exe').is_file():
                raise ValueError('Unmanaged or incomplete slot: '+name)
            continue
        with tempfile.TemporaryDirectory(dir=slots) as tmp:
            stage=Path(tmp)/'slot'
            stage.mkdir()
            # Copy program files only. Do not copy saved logins, profiles or EAs.
            for f in source.iterdir():
                if f.is_file() and not f.is_symlink() and f.suffix.lower() in ('.exe','.dll'):
                    shutil.copyfile(f,stage/f.name)
            if not (stage/'terminal64.exe').is_file():
                raise ValueError('Terminal executable missing')
            (stage/'.linux-mt5-slot').touch()
            stage.rename(dest)


def register(config):
    if not config.exists():
        initialize(config,['wine',PYTHON])
    settings=Settings(config)
    try:
        if settings.data['command']!=['wine',PYTHON]:
            raise ValueError('Existing Bridge command differs. Use a separate config directory.')
        with settings.edit() as data:
            terminals=data.setdefault('terminals',{})
            for name in SLOTS:
                slot=terminals.setdefault(name,{'path':slot_path(name)})
                if terminal_key(slot['path'])!=terminal_key(slot_path(name)):
                    raise ValueError('Existing terminal assignment differs: '+name)
    finally:
        settings.close()


def provision(args,prefix,config):
    if os.geteuid()==0:
        raise ValueError('Wine must run under a regular deployment user')
    if not os.environ.get('DISPLAY'):
        raise ValueError('Start the Xvfb service and load its environment, or supply an interactive display')
    python=checked(args.python_installer,args.python_sha256)
    setup=checked(args.mt5_installer,args.mt5_sha256) if args.mt5_installer else None
    if setup and not args.interactive:
        raise ValueError('Use --interactive with an accessible desktop for the MT5 wizard')
    if prefix.exists() and not (prefix/'.linux-mt5-prefix').is_file():
        raise ValueError('Refusing to modify an unmanaged Wine prefix')
    prefix.mkdir(mode=0o700,parents=True,exist_ok=True)
    (prefix/'.linux-mt5-prefix').touch()
    env=dict(os.environ,WINEPREFIX=str(prefix),WINEARCH='win64',WINEDLLOVERRIDES='mscoree,mshtml=')
    def run(*cmd, timeout=1200):
        print('Provision:', ' '.join(cmd), flush=True)
        subprocess.run(cmd,check=True,env=env,timeout=timeout)
    run('wineboot','-u',timeout=300)
    run('wine','cmd','/c','echo','WINDOWS_OK',timeout=90)
    if not (prefix/'drive_c/LinuxMT5Python/python.exe').is_file():
        run('wine',str(python),'/quiet','InstallAllUsers=0','TargetDir=C:\\LinuxMT5Python',
            'Include_pip=1','Include_test=0','Include_launcher=0','Shortcuts=0')
    # NumPy 2 Windows wheels call crealf, absent from Ubuntu Wine 9's UCRT.
    run('wine',PYTHON,'-m','pip','install','--only-binary=:all:','numpy==1.26.4','MetaTrader5==5.0.6231')
    run('wine',PYTHON,'-c','import MetaTrader5 as mt; print(mt.__version__)')
    if setup:
        run('wine',str(setup))
        source=prefix/'drive_c/Program Files/MetaTrader 5'
    else:
        source=Path(args.terminal_source)
    copy_slots(source,prefix)
    register(config)
    return dict(prefix=str(prefix),bridge=str(config),slots=SLOTS,services_enabled=False)


def health(prefix,config):
    report={'commands':{name:bool(shutil.which(name)) for name in
                        ('wine','wineboot','Xvfb','xauth','xdpyinfo','systemctl')},
            'python':(prefix/'drive_c/LinuxMT5Python/python.exe').is_file(),
            'slots':{s:(prefix/'drive_c/LinuxMT5'/s/'terminal64.exe').is_file() for s in SLOTS},
            'bridge':False,'display':False}
    if config.is_file():
        data=json.loads(config.read_text())
        from ..bridge.settings import validate
        validate(data)
        report['bridge']=data['command']==['wine',PYTHON] and all(
            data.get('terminals',{}).get(n,{}).get('path')==slot_path(n) for n in SLOTS)
        report['accounts']=list(data['accounts'])
        report['risk_policy']='risk_percent' in data
    if os.environ.get('DISPLAY') and report['commands']['xdpyinfo']:
        report['display']=subprocess.run(['xdpyinfo'],capture_output=True,timeout=5).returncode==0
    report['runtime_ready']=all(report['commands'].values()) and all(report['slots'].values()) and all(
        report[k] for k in ('display','python','bridge'))
    report['broker_verified']=False
    return report
