import unittest
from install import render, LIB, UNITS


class Installer(unittest.TestCase):
    def test_render(self):
        files = dict(render('observer','demo',2345,'/srv/observer',':101'))
        self.assertIn('user@2345.service', files[UNITS/'linux-mt5-account-personal.service'])
        self.assertIn('Group=demo', files[LIB/'manager.py'])
        self.assertIn('/srv/observer', files[LIB/'profiles.py'])
        self.assertIn("DISPLAY=':101'", files[LIB/'credential_run.py'])
        self.assertIn(LIB/'rc9_preflight.py', files)
        self.assertIn(LIB/'switches.py', files)

    def test_startup_settings(self):
        files = dict(render('observer','demo',2345,'/srv/observer',':101'))
        for role in ('prop','personal'):
            unit = files[UNITS/('linux-mt5-account-'+role+'.service')]
            for setting in ('LINUX_MT5_STARTUP_WAIT=45','LINUX_MT5_LOCK_BACKOFF_INITIAL_MS=20',
                            'LINUX_MT5_LOCK_BACKOFF_MAX_MS=250','TimeoutStartSec=180'):
                self.assertIn(setting,unit)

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
