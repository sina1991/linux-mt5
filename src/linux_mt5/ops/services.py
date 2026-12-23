"""User services, never auto-enable order submission."""
import os
from pathlib import Path
import secrets
import subprocess

UNITS={'display':'xvfb','prop':'terminal@PROP','personal':'terminal@PERSONAL',
       'monitor':'monitor','paper':'paper','recovery':'pair-watch'}
ACTIONS=('start','stop','restart','status','enable','disable','is-active')


def control(action,module):
    if action not in ACTIONS or module not in UNITS:
        raise ValueError('Unknown service action')
    return subprocess.run(['systemctl','--user',action,'linux-mt5-'+UNITS[module]+'.service']).returncode


def install_units(root,home):
    folder=home/'.config/systemd/user'
    folder.mkdir(parents=True,exist_ok=True)
    names=[]
    files = (root/'systemd').glob('linux-mt5-*')
    for src in sorted(p for p in files if p.suffix in ('.service','.timer')):
        dest=folder/src.name
        if dest.is_symlink() or (dest.exists() and not dest.read_text().startswith('# Managed by linux-mt5')):
            raise ValueError('Unmanaged service file: '+dest.name)
        temp=folder/('.'+secrets.token_hex(12))
        temp.write_bytes(src.read_bytes())
        temp.replace(dest)
        names.append(src.name)
    subprocess.run(['systemctl','--user','daemon-reload'],check=True)
    return dict(installed=names,enabled=False)


def display():
    auth=Path(os.environ['XAUTHORITY'])
    auth.parent.mkdir(mode=0o700,exist_ok=True,parents=True)
    if auth.is_symlink():
        raise ValueError('Unsafe X authority path')
    auth.touch(mode=0o600)
    name=os.environ['DISPLAY']
    if name!=':97' or Path('/tmp/.X97-lock').exists():
        raise ValueError('Dedicated display :97 unavailable')
    subprocess.run(['xauth','-f',str(auth)],input='add :97 . '+secrets.token_hex(16)+'\n',
                   text=True,check=True)
    os.execlp('Xvfb','Xvfb',name,'-screen','0','1440x900x24','-nolisten','tcp','-auth',str(auth),'-noreset')
