"""Real systemd cgroup ownership regression; skipped when no suitable manager exists."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid


def systemd_run_command(unit, child):
    """Build the exact systemd-run argv used by the real cgroup integration test."""
    return [
        "systemd-run", "--system", "--unit=" + unit,
        "--property=Type=notify", "--property=ExitType=cgroup",
        "--property=NotifyAccess=main", "--property=KillMode=control-group",
        "--property=TimeoutStartSec=10", sys.executable, "-c", child
    ]


class SystemdCommandConstructionTests(unittest.TestCase):
    def test_generated_systemd_command_has_executable_and_nul_free_arguments(self):
        command = systemd_run_command("a2-0015-regression.service", "pass")
        self.assertEqual("systemd-run", command[0])
        self.assertEqual(["-c", "pass"], command[-2:])
        self.assertTrue(all("\\x00" not in argument for argument in command))


@unittest.skipUnless(os.geteuid() == 0 and Path("/run/systemd/system").exists()
                     and shutil.which("systemd-run") and shutil.which("systemctl"),
                     "requires root and a running system systemd manager")
class SystemdCgroupOwnershipTests(unittest.TestCase):
    def test_detached_child_survives_helper_exit_and_is_stopped_with_its_unit(self):
        version = subprocess.run(["systemd", "--version"], capture_output=True, text=True)
        if version.returncode != 0 or int(version.stdout.split()[1]) < 250:
            self.skipTest("systemd ExitType=cgroup requires systemd >= 250")
        manager = subprocess.run(["systemctl", "is-system-running"],
                                 capture_output=True, text=True)
        if manager.returncode not in (0, 1):
            self.skipTest("system systemd manager is unavailable")

        with tempfile.TemporaryDirectory() as folder:
            pid_file = Path(folder) / "child.pid"
            unit = "a2-0014-cgroup-" + uuid.uuid4().hex + ".service"
            child = (
                "import subprocess,sys,time; "
                "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(120)'],"
                "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); "
                f"open({str(pid_file)!r},'w').write(str(p.pid)); "
                "import os,socket; "
                "a=os.environ['NOTIFY_SOCKET']; "
                "a=('\\0'+a[1:]) if a.startswith('@') else a; "
                "s=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM); "
                "s.connect(a); s.sendall(b'READY=1'); s.close()"
            )
            started = False
            try:
                command = systemd_run_command(unit, child)
                self.assertIsNotNone(shutil.which(command[0]), "systemd-run executable is unavailable")
                self.assertTrue(all("\\x00" not in argument for argument in command),
                                "subprocess argv must never contain embedded NUL")
                result = subprocess.run(command, capture_output=True, text=True, timeout=20)
                self.assertEqual(0, result.returncode, result.stderr)
                started = True
                self.assertTrue(pid_file.is_file(), "helper did not publish child PID")
                pid = int(pid_file.read_text())
                time.sleep(0.2)
                self.assertEqual(0, subprocess.run(["systemctl", "is-active", "--quiet", unit]).returncode)
                os.kill(pid, 0)  # helper exited; its detached child must still exist
            finally:
                if started:
                    subprocess.run(["systemctl", "stop", unit], capture_output=True, timeout=20)
                if pid_file.exists():
                    pid = int(pid_file.read_text())
                    deadline = time.monotonic() + 5
                    while time.monotonic() < deadline:
                        try:
                            stat = Path("/proc")/str(pid)/"stat"
                            if not stat.exists() or stat.read_text().split()[2] == "Z":
                                break
                            os.kill(pid, 0)
                        except (ProcessLookupError, FileNotFoundError):
                            break
                        time.sleep(0.05)
                    else:
                        self.fail("systemd stop left the child alive outside its owned cgroup")
