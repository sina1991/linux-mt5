"""Fresh bootstrap contracts; real package, Wine and VPS execution is separate."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]


class FreshInstallerTests(unittest.TestCase):
    def test_public_shell_entrypoints_parse(self):
        for name in ('install.sh','scripts/vps_acceptance.sh','scripts/final_verify.sh','scripts/fresh_install.sh','scripts/repair_boot.sh'):
            subprocess.run(['bash','-n',str(ROOT/name)],check=True)

    def test_boot_repair_is_limited_to_known_baseline_and_empty_inventory(self):
        repair=(ROOT/'scripts/repair_boot.sh').read_text()
        self.assertIn('old_sha=b559490160ed3063bc0f1b51e31e80774b8c4204',repair)
        self.assertIn('s.get("processes")==[]',repair)
        self.assertIn('s["boot_id"]==s.get("record_boot_id")',repair)
        self.assertLess(repair.index('check_absent\n'),repair.index('systemctl stop linux-mt5-account'))
        self.assertLess(repair.rindex('check_absent\n'),repair.index('install.py" install'))
        self.assertNotIn('terminal reset',repair)
        self.assertNotIn('wineserver -k',repair)
        self.assertNotIn('deploy.py" install',repair)
        self.assertNotIn('systemctl --user stop "linux-mt5-terminal',repair)

    def test_ref_pin_and_existing_deployment_gate(self):
        bootstrap=(ROOT/'install.sh').read_text()
        installer=(ROOT/'scripts/fresh_install.sh').read_text()
        self.assertIn('git -C "$work" fetch --depth 1 --progress origin "$ref"',bootstrap)
        self.assertIn('"$sha" == "$ref"',bootstrap)
        self.assertIn('Existing deployment: use coordinated upgrade',installer)
        self.assertIn('flock -n 9',installer)
        self.assertNotIn('4623',installer)

    def test_repeat_install_guard(self):
        text=(ROOT/'scripts/fresh_install.sh').read_text()
        start=text.index('if [[ -e "$complete"')
        guard=text[start:text.index('repair=false',start)]
        with tempfile.TemporaryDirectory() as tmp:
            result=subprocess.run(['bash','-c','complete="$1"\n'+guard,'bash',tmp],
                                  capture_output=True,text=True)
            self.assertEqual(result.returncode,2)
            self.assertIn("Provisioned host",result.stderr)
        self.assertLess(start,text.index('stage=runtime-user'))
        self.assertLess(text.index('stage=final-verification'),text.index('checkpoint "$complete"'))

    def test_checkpoint_exact_sha_and_private_mode(self):
        installer=(ROOT/'scripts/fresh_install.sh').read_text()
        start=installer.index('checkpoint_matches() {')
        helpers=installer[start:installer.index('if [[ -f "$state" ]]',start)].split('[[ ! -L "$state"')[0]
        with tempfile.TemporaryDirectory() as tmp:
            script=r"""
set -euo pipefail
sha=fixture-sha
marker="$1/checkpoint"
# CI is unprivileged; simulate root ownership but retain real mode checks.
stat() { printf '0:%s\n' "$(command stat -c '%a' "$3")"; }
""" + helpers + r"""
checkpoint "$marker"
checkpoint_matches "$marker"
test "$(cat "$marker")" = fixture-sha
chmod 644 "$marker"
if checkpoint_matches "$marker"; then exit 19; fi
chmod 600 "$marker"
sha=different
if checkpoint_matches "$marker"; then exit 20; fi
sha=fixture-sha
ln -s "$marker" "$1/link"
if checkpoint_matches "$1/link"; then exit 21; fi
"""
            result=subprocess.run(['bash','-c',script,'test',tmp],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_fresh_account_checkpoint_resumes_without_reimport(self):
        installer=(ROOT/'scripts/fresh_install.sh').read_text()
        start=installer.index('if [[ "$resume_late" == false ]]; then\n  checkpoint "$runtime_ready"')
        block=installer[start:installer.index('progress 92',start)]
        block=block.replace('/etc/linux-mt5/accounts/', '$sandbox/')
        for mode,expected,rc in (('new','install-initial',0),('partial','resume-initial',0),
                                 ('complete','verify-initial',0),('failure','install-initial',2)):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                script=r"""
set -euo pipefail
sandbox="$1"
mode="$2"
runtime_ready="$sandbox/runtime-ready"
accounts_ready="$sandbox/accounts-ready"
inputs="$sandbox/inputs"
resume_late=false
checkpoint() { printf OK > "$1"; }
checkpoint_matches() { test "$(cat "$1")" = OK; }
progress() { :; }
systemctl() { echo inactive; }
mt5-account() {
  printf '%s\n' "$*" >> "$sandbox/calls"
  if [[ "$mode" == failure ]]; then return 2; fi
}
case "$mode" in
 partial) resume_late=true; touch "$sandbox/prop.json" ;;
 complete) resume_late=true; printf OK > "$accounts_ready" ;;
esac
""" +block
                result=subprocess.run(['bash','-c',script,'test',tmp,mode],capture_output=True,text=True)
                self.assertEqual(result.returncode,rc,result.stderr)
                self.assertIn(expected,(Path(tmp)/'calls').read_text())
                self.assertEqual(len((Path(tmp)/'calls').read_text().splitlines()),1)
                self.assertEqual((Path(tmp)/'accounts-ready').exists(),rc==0)
        self.assertIn('if [[ "$resume_late" == false ]]; then\nstage=dependencies',installer)

    def test_headless_installer_and_version_contract(self):
        installer=(ROOT/'scripts/fresh_install.sh').read_text()
        self.assertIn('winehq-stable=11.0.0.0~noble-1',installer)
        self.assertIn('mt5setup.exe" /auto',installer)
        self.assertIn('--terminal-source "$source"',installer)
        self.assertNotIn('x11vnc',installer.lower())
        self.assertNotIn('skip-exposure',installer)
        self.assertNotIn('dry-run off',installer)

    def test_final_verification_retries_only_terminal_busy(self):
        helper=ROOT/'scripts/final_verify.sh'
        mock=r"""
source "$1"
sleep() { :; }
read_once() {
    local n
    n=$(cat "$2")
    n=$((n+1))
    printf '%s' "$n" > "$2"
    if [[ "$3" == transient && "$n" -lt 3 || "$3" == persistent ]]; then
        printf '%s\n' '{"ok":false,"error":{"code":"TERMINAL_BUSY"}}'
        return 2
    fi
    if [[ "$3" == rpc_busy && "$n" -lt 3 ]]; then
        printf '%s\n' '{"ok":false,"error":"TERMINAL_BUSY"}'
        return 0
    fi
    if [[ "$3" == denied ]]; then
        printf '%s\n' '{"ok":false,"error":"IDENTITY_MISMATCH"}'
        return 2
    fi
    printf '%s\n' '{"ok":true}'
}
retry_read read_once "$1" "$2" "$3"
"""
        with tempfile.TemporaryDirectory() as tmp:
            count=Path(tmp)/'count'
            for mode,expected,attempts in [('transient',0,3),('rpc_busy',0,3),('persistent',2,8),('denied',2,1)]:
                count.write_text('0')
                result=subprocess.run(['bash','-c',mock,'test',str(helper),str(count),mode],
                                      capture_output=True,text=True,check=False)
                self.assertEqual(result.returncode,expected,result.stderr)
                self.assertEqual(int(count.read_text()),attempts)
                self.assertIn('"ok":'+('true' if expected==0 else 'false'),result.stdout)

    def test_exposure_gate_requires_verified_observation(self):
        import json
        helper=(ROOT/'scripts/final_verify.sh').read_text()
        line=next(x for x in helper.splitlines() if x.strip().startswith('retry_read mt5-account exposure'))
        code=line.split("python3 -c '",1)[1].rsplit("'",1)[0]
        valid=dict(ok=True,terminal_ownership_verified=True,stale=False,trading_authorized=False,
                   exposure=dict(positions=0,orders=0))
        for change in ({},{'ok':False},{'terminal_ownership_verified':False},{'stale':True},
                       {'trading_authorized':True},{'exposure':{}}):
            result=subprocess.run(['python3','-c',code],text=True,input=json.dumps(dict(valid,**change)),capture_output=True)
            self.assertEqual(result.returncode==0,not change)

    def test_registered_accounts_use_one_final_status_gate(self):
        import json
        installer=(ROOT/'scripts/final_verify.sh').read_text()
        line=next(x for x in installer.splitlines() if x.strip().startswith('account_line='))
        code=line.split("python3 -c '",1)[1].rsplit("'",1)[0]
        for mode in (0,1,2,False,None,99):
            data=dict(ok=True,stale=False,terminal_ownership_verified=True,trading_authorized=False,observed=dict(verified=True,
                      connected=True,dry_run=True,trade_mode=mode,login='fixture',balance=1,currency='USD'))
            result=subprocess.run(['python3','-c',code],text=True,input=json.dumps(data),capture_output=True)
            self.assertEqual(result.returncode==0,type(mode) is int and mode in (0,1,2))

    def test_release_version_coherence(self):
        import tomllib
        from linux_mt5 import __version__
        version=tomllib.loads((ROOT/'pyproject.toml').read_text())['project']['version']
        self.assertEqual(__version__,version)
        installer=(ROOT/'scripts/fresh_install.sh').read_text()
        self.assertIn('== '+version+' ]]',installer)
        self.assertIn('Linux-MT5 v'+version+' | Installation: PASS',installer)
        bootstrap=(ROOT/'install.sh').read_text()
        # Development and release candidates still bootstrap the published stable tag.
        import re
        stable_pin = version if re.fullmatch(r'[0-9]+[.][0-9]+[.][0-9]+', version) else '2.2.0'
        self.assertIn('ref="${2:-v'+stable_pin+'}"',bootstrap)
        self.assertIn('ref=307f41b444d21fe5f189ccdb297b4179bd75e906',bootstrap)
        self.assertIn('wine-11.0',bootstrap)

    def test_prompts_finish_before_dependencies_and_private_runtime_output(self):
        installer=(ROOT/'scripts/fresh_install.sh').read_text()
        steps=['passwd "$user" </dev/tty','book prepare-initial "$inputs" </dev/tty',
               'exec >>"$log" 2>&1 </dev/null','stage=dependencies','apt-get update',
               'book install-initial "$inputs"','stage=final-verification',
               'progress 100 "Installation verified"']
        start=0
        for step in steps:
            start=installer.index(step,start)+len(step)
        self.assertIn('mktemp -d /run/linux-mt5-input.',installer)
        self.assertIn("trap 'rm -rf -- \"$inputs\";",installer)
        self.assertNotIn('mt5-account book setup',installer)

    def test_progress_and_public_output_are_logged_and_fail_closed(self):
        installer=(ROOT/'scripts/fresh_install.sh').read_text()
        definitions='\n'.join(line for line in installer.splitlines()
                              if line.startswith(('progress()','public_step()','fail()')))
        with tempfile.TemporaryDirectory() as tmp:
            log=Path(tmp)/'install.log'
            log.touch(mode=0o600)
            script=r"""
set -euo pipefail
log="$1"
exec 3>&1 4>&2
exec >>"$log" 2>&1
""" + definitions + r"""
progress 12 "Installing dependencies"
public_step bash -c 'echo PACKAGE_STDOUT; echo PACKAGE_STDERR >&2'
echo PRIVATE_RUNTIME_FIXTURE
public_step bash -c 'echo FAILING_COMMAND; exit 17'
progress 100 "Installation verified"
"""
            result=subprocess.run(['bash','-c',script,'test',str(log)],capture_output=True,text=True)
            self.assertEqual(result.returncode,17)
            for message in ('[ 12%] Installing dependencies','PACKAGE_STDOUT','PACKAGE_STDERR','FAILING_COMMAND'):
                self.assertIn(message,result.stdout)
                self.assertEqual(log.read_text().count(message),1)
            self.assertNotIn('PRIVATE_RUNTIME_FIXTURE',result.stdout+result.stderr)
            self.assertIn('PRIVATE_RUNTIME_FIXTURE',log.read_text())
            self.assertNotIn('Installation verified',result.stdout+log.read_text())
            self.assertEqual(log.stat().st_mode & 0o777,0o600)
        self.assertNotIn('clear >&3',installer)

    def test_verified_summary_displays_live_balance(self):
        import json
        helper=(ROOT/'scripts/final_verify.sh').read_text()
        line=next(x for x in helper.splitlines() if x.strip().startswith('account_line='))
        code=line.split("python3 -c '",1)[1].rsplit("'",1)[0]
        data=dict(ok=True,stale=False,terminal_ownership_verified=True,trading_authorized=False,
                  observed=dict(verified=True,connected=True,dry_run=True,trade_mode=2,
                                login='123456',balance=1357.25,currency='USD'))
        result=subprocess.run(['python3','-c',code],text=True,input=json.dumps(data),capture_output=True)
        self.assertEqual(result.returncode,0)
        self.assertEqual(result.stdout.strip(),'Connected | Login: 123456 | Balance: 1357.25 USD')
        data['observed']['verified']=False
        result=subprocess.run(['python3','-c',code],text=True,input=json.dumps(data),capture_output=True)
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(result.stdout,'')

    def test_runtime_user_changes_directory_and_clears_root_environment(self):
        installer=(ROOT/'scripts/final_verify.sh').read_text()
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
            values=subprocess.check_output(
                ['bash','-c',mock+'\n'+body+'\nas_user /bin/bash -c \'echo "$LINUX_MT5_BRIDGE_CONFIG|$LINUX_MT5_HOME"\'',
                 'test',home],text=True).strip()
            self.assertEqual(values,home+'/.config/linux-mt5/bridge.json|'+home+'/.local/state/linux-mt5')

    def test_isolated_wine9_setup_before_wine11_runtime(self):
        installer=(ROOT/'scripts/fresh_install.sh').read_text()
        self.assertIn('wine=9.0~repack-4build3',installer)
        self.assertIn('setup-wine9',installer)
        self.assertIn('824f666e75a35d40d639c33755c9c741c1443b09',installer)
        start=installer.index('extract_mt5_source() {')
        steps=['stage=mt5-source-reuse','stage=mt5-wineboot','stage=mt5-windows-ready',
               'stage=mt5-vendor-setup','stage=mt5-source-validation',
               'stage=mt5-source-quiesce','as_user touch "$setup/.source-complete"']
        for step in steps:
            start=installer.index(step,start)+len(step)
        start=installer.index('stage=wine9-installer-runtime',start)
        for step in ['install_wine9','extract_mt5_source','stage=wine11-production-runtime',
                     'install_wine11','stage=managed-python-and-slots']:
            start=installer.index(step,start)+len(step)
        self.assertIn('! -e /etc/linux-mt5',installer)
        self.assertIn('! -e "$home/.config/linux-mt5/bridge.json"',installer)
        self.assertIn('exit %s',installer)

    def test_extraction_shell_flow_requires_valid_files_not_just_vendor_exit(self):
        installer=(ROOT/'scripts/fresh_install.sh').read_text()
        start=installer.index('extract_mt5_source() {')
        body=installer[start:installer.index('\n}\n',start)+3]
        mock=r'''
set -e
home="$1"
setup="$home/setup"
source="$setup/drive_c/Program Files/MetaTrader 5"
sleep() { :; }
progress() { :; }
validate_source() {
    for exe in terminal64.exe MetaEditor64.exe metatester64.exe uninstall.exe; do
        [[ -s "$source/$exe" ]] || return 1
    done
}
as_user() {
    case "$*" in
        *wineboot*) [[ "$mode" != bootfail ]];;
        *"wine cmd"*) [[ "$mode" != readyfail ]];;
        *mt5setup.exe*)
            touch "$home/vendor-ran"
            mkdir -p "$source"
            for exe in terminal64.exe MetaEditor64.exe metatester64.exe uninstall.exe; do
                [[ "$mode" == partial && "$exe" == uninstall.exe ]] || echo payload > "$source/$exe"
            done
            if [[ "$mode" == setupfail ]]; then return 1; fi
            if [[ "$mode" == timeout ]]; then return 124; fi
            ;;
        *wineserver*) :;;
        *) "$@";;
    esac
}
mode="$2"
if [[ "$mode" == reuse ]]; then
    mkdir -p "$source"
    for exe in terminal64.exe MetaEditor64.exe metatester64.exe uninstall.exe; do
        echo payload > "$source/$exe"
    done
fi
'''
        for mode in ('bootfail','readyfail','setupfail','partial','timeout','success','reuse'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as home:
                result=subprocess.run(['bash','-c',mock+'\n'+body+'\nextract_mt5_source',
                                       'test',home,mode])
                expected=mode in ('setupfail','success','reuse')
                self.assertEqual(result.returncode==0,expected)
                self.assertEqual((Path(home)/'setup/.source-complete').exists(),expected)
                if mode=='reuse':
                    self.assertFalse((Path(home)/'vendor-ran').exists())

    def test_real_pe_validator_rejects_truncated_or_non_pe_file(self):
        import struct
        validator=ROOT/'scripts/validate_mt5_source.py'
        with tempfile.TemporaryDirectory() as home:
            source=Path(home)
            image=bytearray(1024)
            image[:2]=b'MZ'
            struct.pack_into('<I',image,60,64)
            image[64:68]=b'PE\0\0'
            struct.pack_into('<HHIIIHH',image,68,0x8664,1,0,0,0,240,2)
            struct.pack_into('<H',image,88,0x20B)
            struct.pack_into('<II',image,88+240+16,512,512)
            for name in ('terminal64.exe','MetaEditor64.exe','metatester64.exe','uninstall.exe'):
                (source/name).write_bytes(image)
            argv=['python3',str(validator),str(source)]
            self.assertEqual(subprocess.run(argv,capture_output=True).returncode,0)
            for broken in (image[:700],b'not a PE file'):
                (source/'terminal64.exe').write_bytes(broken)
                self.assertNotEqual(subprocess.run(argv,capture_output=True).returncode,0)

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


class InstalledDashboardTests(unittest.TestCase):
    def test_isolated_install_update_rollback_and_uninstall(self):
        import os
        from linux_mt5 import __version__
        with tempfile.TemporaryDirectory() as tmp:
            env={'HOME':tmp,'PATH':os.environ['PATH'],'PYTHONDONTWRITEBYTECODE':'1'}
            binary=Path(tmp)/'.local/bin'
            def run(*cmd):
                return subprocess.run(cmd,env=env,cwd=tmp,capture_output=True,
                                      text=True,check=True,timeout=30).stdout
            first=None
            for operation in ('install','update','rollback'):
                run('python3',ROOT/'scripts/deploy.py',operation)
                self.assertEqual(run(binary/'mt5','--version').strip(),__version__)
                self.assertIn('--port',run(binary/'mt5-dashboard','--help'))
                current=(binary/'mt5-dashboard').resolve(strict=True)
                self.assertTrue((current.parent/'src/linux_mt5/dashboard/assets/app.js').is_file())
                if operation=='install':
                    first=current
                elif operation=='update':
                    self.assertNotEqual(first,current)
                else:
                    self.assertEqual(first,current)
            run('python3',ROOT/'scripts/deploy.py','uninstall')
            self.assertFalse((binary/'mt5-dashboard').is_symlink())
