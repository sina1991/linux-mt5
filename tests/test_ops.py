import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from linux_mt5.ops import runtime, services, snapshot
from linux_mt5.units.data import Store

ROOT=Path(__file__).resolve().parents[1]


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.env=dict(os.environ,HOME=str(self.home),LINUX_MT5_INSTALL_DIR=str(self.home/'install'))
        self.env.pop('PYTHONPATH',None)

    def deploy(self,action='install',success=True):
        result=subprocess.run(['bash',ROOT/'install.sh',action],env=self.env,capture_output=True,text=True)
        self.assertEqual(result.returncode==0,success,result.stderr)
        return result

    def test_install_upgrade_rollback_uninstall_keeps_state(self):
        self.deploy()
        link=self.home/'.local/bin/trade'
        first=link.resolve()
        self.assertTrue((self.home/'.local/bin/mt5').is_file())
        marker=self.home/'.local/state/linux-mt5/marker'
        marker.parent.mkdir(parents=True)
        marker.write_text('keep')
        self.deploy('update')
        self.assertNotEqual(first,link.resolve())
        self.deploy('rollback')
        self.assertEqual(first,link.resolve())
        self.deploy('uninstall')
        self.assertFalse(link.is_symlink())
        self.assertFalse((self.home/'.local/bin/mt5').is_symlink())
        self.assertEqual(marker.read_text(),'keep')

    def test_foreign_binary_protected(self):
        binary=self.home/'.local/bin/trade'
        binary.parent.mkdir(parents=True)
        binary.write_text('keep')
        self.deploy(success=False)
        self.assertEqual(binary.read_text(),'keep')

    def test_snapshot_consistent_wal_restore_and_tamper(self):
        state=self.home/'state'
        config=self.home/'config'
        config.mkdir()
        (config/'bridge.json').write_text('{}')
        (config/'runtime.env').write_text('private')
        db=Store(state/'broker')
        self.addCleanup(db.close)
        db.set_state('pair:sample',dict(status='review'))
        backup=self.home/'backup'
        snapshot.bundle(state,config,backup)
        self.assertFalse((backup/'config/runtime.env').exists())
        db.set_state('pair:sample',dict(status='completed'))
        dest=self.home/'restored'
        snapshot.bundle(state,config,dest,backup)
        restored=Store(dest/'state/broker')
        self.addCleanup(restored.close)
        self.assertEqual(restored.state('pair:sample')['status'],'review')
        with self.assertRaises(ValueError):
            snapshot.bundle(state,config,dest,backup)
        (backup/'config/bridge.json').write_text('{"tampered":true}')
        with self.assertRaises(ValueError):
            snapshot.bundle(state,config,self.home/'bad',backup)

    def test_clean_slots_no_login_copy_and_repeat(self):
        source=self.home/'source'
        source.mkdir()
        (source/'terminal64.exe').write_bytes(b'test')
        (source/'accounts.dat').write_bytes(b'private')
        for _ in range(2):
            runtime.copy_slots(source,self.home/'prefix')
            runtime.register(self.home/'bridge.json')
        for name in runtime.SLOTS:
            slot=self.home/'prefix/drive_c/LinuxMT5'/name
            self.assertTrue((slot/'terminal64.exe').is_file())
            self.assertFalse((slot/'accounts.dat').exists())
        with self.assertRaises(ValueError):
            runtime.checked(source/'terminal64.exe','0'*64)

    def test_units_do_not_enable_or_start(self):
        with patch.object(services.subprocess,'run') as run:
            services.install_units(ROOT,self.home)
            run.assert_called_once_with(['systemctl','--user','daemon-reload'],check=True)
        self.assertIn('watchdog_systemd.py',(self.home/'.config/systemd/user/linux-mt5-watchdog@.service').read_text())
        self.assertTrue((self.home/'.config/systemd/user/linux-mt5-watchdog@.timer').is_file())
        for unit in (self.home/'.config/systemd/user').glob('linux-mt5-*.service'):
            self.assertNotIn('--execute',unit.read_text())
        self.assertIn('--paper-only',(ROOT/'systemd/linux-mt5-paper.service').read_text())

    def test_provision_staged_inputs_and_order(self):
        from types import SimpleNamespace
        source=self.home/'mt'
        source.mkdir()
        installer=self.home/'py.exe'
        installer.write_bytes(b'fixture')
        (source/'terminal64.exe').write_bytes(b'test')
        args=SimpleNamespace(python_installer=installer,python_sha256=snapshot.digest(installer),
                             mt5_installer=None,terminal_source=source)
        with patch.dict(os.environ,DISPLAY=':97'),patch.object(runtime.os,'geteuid',return_value=1000),patch.object(runtime.subprocess,'run') as run:
            result=runtime.provision(args,self.home/'prefix',self.home/'config/bridge.json')
            self.assertEqual(run.call_args_list[0].args[0],('wineboot','-u'))
            self.assertEqual(run.call_args_list[1].args[0],('wine','cmd','/c','echo','WINDOWS_OK'))
            self.assertIn('/quiet',run.call_args_list[2].args[0])
            self.assertIn('numpy==1.26.4',run.call_args_list[3].args[0])
            self.assertIn('MetaTrader5==5.0.6231',run.call_args_list[3].args[0])
            self.assertIn('--only-binary=:all:',run.call_args_list[3].args[0])
            self.assertFalse(result['services_enabled'])
