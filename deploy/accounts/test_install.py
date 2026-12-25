import unittest
from install import render, LIB, UNITS, POLKIT, ensure_library_directory


class Installer(unittest.TestCase):
    def test_render(self):
        files = dict(render('observer','demo',2345,'/srv/observer',':101'))
        self.assertIn('user@2345.service', files[UNITS/'linux-mt5-account-personal.service'])
        self.assertIn('Group=demo', files[LIB/'manager.py'])
        self.assertIn('/srv/observer', files[LIB/'profiles.py'])
        self.assertIn("DISPLAY=':101'", files[LIB/'credential_run.py'])
        self.assertIn(LIB/'rc9_preflight.py', files)
        self.assertIn(LIB/'switches.py', files)
        self.assertIn(LIB/'start_preflight.py', files)

    def test_startup_settings(self):
        files = dict(render('observer','demo',2345,'/srv/observer',':101'))
        for role in ('prop','personal'):
            unit = files[UNITS/('linux-mt5-account-'+role+'.service')]
            for setting in ('LINUX_MT5_STARTUP_WAIT=45','LINUX_MT5_LOCK_BACKOFF_INITIAL_MS=20',
                            'LINUX_MT5_LOCK_BACKOFF_MAX_MS=250','TimeoutStartSec=180'):
                self.assertIn(setting,unit)

    def test_terminal_lifecycle_uses_fixed_credential_backed_system_units(self):
        from pathlib import Path
        root = Path(__file__).parent
        user_unit = (root.parents[1]/'systemd/linux-mt5-terminal@.service').read_text()
        self.assertIn('ExecStart=/usr/bin/systemctl --system start linux-mt5-terminal-start-%i.service',user_unit)
        self.assertIn('ExecStop=/usr/bin/systemctl --system start linux-mt5-terminal-stop-%i.service',user_unit)
        self.assertIn('ExecStartPost=/usr/bin/python3 /usr/local/libexec/linux-mt5-accounts/start_preflight.py --owned %i',user_unit)
        self.assertIn('ExecStartPre=/usr/bin/python3 /usr/local/libexec/linux-mt5-accounts/start_preflight.py %i',user_unit)
        self.assertIn('KillMode=control-group', user_unit)
        self.assertNotIn('KillMode=process', user_unit)
        self.assertNotIn('PassEnvironment=MT5_PROP_PASSWORD MT5_PERSONAL_PASSWORD',user_unit)
        files = dict(render('observer','demo',2345,'/srv/observer',':101'))
        for action in ('start','stop'):
            for role in ('PROP','PERSONAL'):
                unit = files[UNITS/('linux-mt5-terminal-'+action+'-'+role+'.service')]
                self.assertIn('LoadCredentialEncrypted=',unit)
                self.assertIn('User=observer',unit)
                self.assertIn('terminal-'+action,unit)
                if action == 'start':
                    for setting in ('Type=notify', 'ExitType=cgroup', 'NotifyAccess=main',
                                    'KillMode=control-group'):
                        self.assertIn(setting, unit)
                    self.assertNotIn('Type=oneshot', unit)
        rule = files[POLKIT/'50-linux-mt5-terminal.rules']
        for action in ('start','stop'):
            for role in ('PROP','PERSONAL'):
                self.assertIn('linux-mt5-terminal-'+action+'-'+role+'.service',rule)
        self.assertIn('subject.user == "observer"',rule)
        self.assertIn('action.lookup("verb") == "start"',rule)
        self.assertIn('action.lookup("verb") == "stop"',rule)
        self.assertIn('"linux-mt5-terminal-start-PROP.service"', rule)
        self.assertIn('"linux-mt5-terminal-start-PERSONAL.service"', rule)

    def test_library_directory_created_on_fresh_install(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as home:
            target = Path(home)/'usr/local/libexec/linux-mt5-accounts'
            ensure_library_directory(target)
            self.assertTrue(target.is_dir())
            self.assertEqual(0o755, target.stat().st_mode & 0o777)

    def test_private_umask_does_not_hide_helper_parent(self):
        import os
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as home:
            target = Path(home)/'libexec/linux-mt5-accounts'
            original=os.umask(0o077)
            try:
                ensure_library_directory(target)
            finally:
                os.umask(original)
            self.assertEqual(target.parent.stat().st_mode & 0o777, 0o755)
            self.assertEqual(target.stat().st_mode & 0o777, 0o755)

    def test_library_directory_symlink_rejected(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as home:
            target = Path(home)/'helper'
            actual = Path(home)/'actual'
            actual.mkdir()
            target.symlink_to(actual)
            with self.assertRaisesRegex(SystemExit, 'Untrusted destination'):
                ensure_library_directory(target)

    def test_root_rejected(self):
        with self.assertRaises(ValueError):
            dict(render('root','root',0,'/root',':97'))

    def test_inventory_read_only(self):
        import tempfile
        from pathlib import Path
        from install import compare_files
        with tempfile.TemporaryDirectory() as home:
            link = Path(home)/'link'
            secret = Path(home)/'private'
            secret.write_text('fixture')
            link.symlink_to(secret)
            result = compare_files({link:'fixture',Path(home)/'absent':'value'})
            self.assertEqual('unexpected_type',result[str(link)])
            self.assertEqual('missing',result[str(Path(home)/'absent')])
            self.assertEqual('fixture',secret.read_text())
