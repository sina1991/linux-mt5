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

    def test_root_rejected(self):
        with self.assertRaises(ValueError):
            dict(render('root','root',0,'/root',':97'))
