"""Fresh bootstrap contracts; real package, Wine and VPS execution is separate."""
from pathlib import Path
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[1]


class FreshInstallerTests(unittest.TestCase):
    def test_public_shell_entrypoints_parse(self):
        for name in ('install.sh','scripts/fresh_install.sh'):
            subprocess.run(['bash','-n',str(ROOT/name)],check=True)

    def test_ref_pin_and_existing_deployment_gate(self):
        bootstrap=(ROOT/'install.sh').read_text()
        installer=(ROOT/'scripts/fresh_install.sh').read_text()
        self.assertIn('git -C "$work" fetch --depth 1 origin "$ref"',bootstrap)
        self.assertIn('"$sha" == "$ref"',bootstrap)
        self.assertIn('Existing deployment: use coordinated upgrade',installer)
        self.assertIn('flock -n 9',installer)
        self.assertNotIn('4623',installer)

    def test_headless_installer_and_version_contract(self):
        installer=(ROOT/'scripts/fresh_install.sh').read_text()
        self.assertIn('winehq-stable=11.0.0.0~noble-1',installer)
        self.assertIn('mt5setup.exe" /auto',installer)
        self.assertIn('--terminal-source "$source"',installer)
        self.assertNotIn('x11vnc',installer.lower())
        self.assertNotIn('skip-exposure',installer)
        self.assertNotIn('dry-run off',installer)

    def test_boot_warmup_and_recovery_not_dependent_on_terminal(self):
        runtime=(ROOT/'systemd/linux-mt5-wine-runtime.service').read_text()
        terminal=(ROOT/'systemd/linux-mt5-terminal@.service').read_text()
        watchdog=(ROOT/'systemd/linux-mt5-watchdog@.service').read_text()
        self.assertIn('RemainAfterExit=true',runtime)
        self.assertIn('wineserver -p',runtime)
        self.assertIn('import MetaTrader5',runtime)
        self.assertIn('After=linux-mt5-xvfb.service linux-mt5-wine-runtime.service',terminal)
        self.assertNotIn('Requisite=linux-mt5-terminal',watchdog)
        self.assertNotIn('linux-mt5-terminal@%i.service',watchdog)
        self.assertIn('watchdog_systemd.py',watchdog)
