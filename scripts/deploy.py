"""Versioned, offline, user-scoped CLI deployment. No access to trading state."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid
import fcntl

ROOT = Path(__file__).resolve().parents[1]
PREFIX = Path(os.environ.get('LINUX_MT5_INSTALL_DIR',Path.home()/'.local/opt/linux-mt5')).expanduser().absolute()
BIN = Path.home()/'.local/bin'
CURRENT = PREFIX/'current'
PREVIOUS = PREFIX/'previous'


def switch(link,target):
    temp = link.with_name('.'+uuid.uuid4().hex)
    temp.symlink_to(target)
    os.replace(temp,link)


def owned(link):
    if not link.is_symlink():
        raise ValueError('No managed release at '+str(link))
    dest=link.resolve(strict=True)
    if dest.parent != (PREFIX/'releases').resolve() or not (dest/'.managed').is_file():
        raise ValueError('Unexpected release target')
    return dest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['install','update','rollback','uninstall'],nargs='?',default='install')
    args=parser.parse_args()
    if sys.version_info < (3,11):
        raise SystemExit('Python 3.11+ required')
    os.umask(0o077)
    PREFIX.mkdir(parents=True,exist_ok=True)
    BIN.mkdir(parents=True,exist_ok=True)
    lock=(PREFIX/'.install.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    links = {BIN/name:CURRENT/name for name in ('trade','mt5-admin','mt5','mt5-dashboard')}
    for link,target in links.items():
        if link.is_symlink() and link.readlink() in (target,PREFIX/'venv/bin'/link.name):
            continue
        if link.is_symlink() or link.exists():
            raise SystemExit('Unmanaged executable: '+str(link))
    old=owned(CURRENT) if CURRENT.is_symlink() or CURRENT.exists() else None
    if args.action=='uninstall':
        if not old:
            raise SystemExit('No managed release')
        for link,target in links.items():
            if link.is_symlink() and link.readlink()==target:
                link.unlink()
        CURRENT.unlink()
        print('CLI deactivated. Retained releases, services, Wine, settings and ledgers.')
        return
    if args.action=='rollback':
        if not old:
            raise SystemExit('No active release')
        dest=owned(PREVIOUS)
    else:
        releases=PREFIX/'releases'
        releases.mkdir(exist_ok=True)
        dest=Path(tempfile.mkdtemp(dir=releases,prefix='build-'))
        shutil.copytree(ROOT/'src/linux_mt5',dest/'src/linux_mt5',
                        ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        shutil.copytree(ROOT/'systemd',dest/'systemd')
        for name in ('trade','mt5-admin','mt5','mt5-dashboard'):
            shutil.copyfile(ROOT/name,dest/name)
            (dest/name).chmod(0o700)
        (dest/'.managed').touch()
    with tempfile.TemporaryDirectory() as test:
        subprocess.run([dest/'trade','--home',test,'mt5','health'],check=True)
        subprocess.run([dest/'mt5-admin','--help'],check=True,stdout=subprocess.DEVNULL)
        if (dest/'mt5').is_file():
            subprocess.run([dest/'mt5','--help'],check=True,stdout=subprocess.DEVNULL)
        if (dest/'mt5-dashboard').is_file():
            subprocess.run([dest/'mt5-dashboard','--help'],check=True,stdout=subprocess.DEVNULL)
        version=subprocess.check_output([dest/'trade','--version'],text=True).strip()
    if old:
        switch(PREVIOUS,old)
    switch(CURRENT,dest)
    for link,target in links.items():
        if (dest/link.name).is_file():
            switch(link,target)
        elif link.is_symlink() and link.readlink()==target:
            link.unlink()
    print('CLI ready:',version,dest)


if __name__=='__main__':
    main()
