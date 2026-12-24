"""Fresh bootstrap contracts; real package, Wine and VPS execution is separate."""
from pathlib import Path
import subprocess
import tempfile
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

    def test_runtime_user_changes_directory_and_clears_root_environment(self):
        installer=(ROOT/'scripts/fresh_install.sh').read_text()
        start=installer.index('as_user() {')
        body=installer[start:installer.index('\n}\n',start)+3]
        mock=r'''
set -e
home="$1"
user=linux-mt5
uid=1000
export ROOT_ONLY_VARIABLE=private
runuser() { shift 3; "$@"; }
'''
        with tempfile.TemporaryDirectory() as home:
            outcome=subprocess.check_output(
                ['bash','-c',mock+'\n'+body+'''\nas_user /bin/bash -c 'printf "%s|%s|%s" "$PWD" "$HOME" "${ROOT_ONLY_VARIABLE:-unset}"' ''',
                 'test',home],text=True)
            self.assertEqual(outcome,home+'|'+home+'|unset')

    def test_isolated_wine9_setup_before_wine11_runtime(self):
        installer=(ROOT/'scripts/fresh_install.sh').read_text()
        self.assertIn('wine=9.0~repack-4build3',installer)
        self.assertIn('setup-wine9',installer)
        self.assertIn('a69964d73dd84e57884775b1b6b1694a8464535c',installer)
        start=installer.index('extract_mt5_source() {')
        steps=['stage=mt5-wineboot','stage=mt5-windows-ready',
               'stage=mt5-vendor-setup','stage=mt5-source-validation',
               'as_user touch "$setup/.source-complete"']
        for step in steps:
            start=installer.index(step,start)+len(step)
        start=installer.index('stage=wine9-installer-runtime',start)
        for step in ['install_wine9','extract_mt5_source','stage=wine11-production-runtime',
                     'install_wine11','stage=managed-python-and-slots']:
            start=installer.index(step,start)+len(step)
        self.assertIn('! -e /etc/linux-mt5',installer)
        self.assertIn('! -e "$home/.config/linux-mt5/bridge.json"',installer)
        self.assertIn('exit %s',installer)

    def test_extraction_shell_flow_requires_success_and_all_binaries(self):
        installer=(ROOT/'scripts/fresh_install.sh').read_text()
        start=installer.index('extract_mt5_source() {')
        body=installer[start:installer.index('\n}\n',start)+3]
        mock=r'''
set -e
home="$1"
setup="$home/setup"
source="$setup/drive_c/Program Files/MetaTrader 5"
as_user() {
    case "$*" in
        *wineboot*) [[ "$mode" != bootfail ]];;
        *"wine cmd"*) [[ "$mode" != readyfail ]];;
        *mt5setup.exe*)
            mkdir -p "$source"
            for exe in terminal64.exe MetaEditor64.exe metatester64.exe uninstall.exe; do
                [[ "$mode" == partial && "$exe" == uninstall.exe ]] || echo payload > "$source/$exe"
            done
            [[ "$mode" != setupfail ]];;
        *wineserver*) :;;
        *) "$@";;
    esac
}
mode="$2"
'''
        for mode in ('bootfail','readyfail','setupfail','partial','success'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as home:
                result=subprocess.run(['bash','-c',mock+'\n'+body+'\nextract_mt5_source',
                                       'test',home,mode])
                self.assertEqual(result.returncode==0,mode=='success')
                self.assertEqual((Path(home)/'setup/.source-complete').exists(),mode=='success')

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
