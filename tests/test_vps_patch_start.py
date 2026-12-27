"""Offline checks for credential delivery and bounded status retries."""
from pathlib import Path
import subprocess
import unittest
from unittest.mock import Mock, patch

from scripts import vps_patch_start as startup


class PatchStartupTests(unittest.TestCase):
    @patch.object(startup.subprocess, "run")
    def test_delivery_failure_stops_startup(self, run):
        run.return_value.returncode = 1
        with self.assertRaisesRegex(startup.Halt, "PERSONAL_CREDENTIAL_DELIVERY_FAILED"):
            startup.delivery("PERSONAL")
        self.assertEqual(run.call_args.args[0][-1], "/usr/bin/true")

    @patch.object(startup.time, "sleep")
    @patch.object(startup.subprocess, "run")
    def test_only_read_only_busy_is_retried(self, run, sleep):
        run.side_effect = [
            subprocess.CompletedProcess([], 2, b'{"error":"TERMINAL_BUSY"}'),
            subprocess.CompletedProcess([], 0, b'{"ok":true}'),
        ]
        self.assertEqual(startup.read_status(["terminal", "status", "PROP"]).returncode, 0)
        sleep.assert_called_once_with(2)
        with self.assertRaisesRegex(startup.Halt, "STATUS_ONLY"):
            startup.read_status(["terminal", "start", "PROP"])
        self.assertEqual(run.call_count, 2)

    def test_observation_integration_checks_ntp_without_attestation(self):
        runner = Mock(home=Path("/home/test"))
        runner.user_exec.return_value = ["mt5", "--version"]
        check = Mock()
        check.version.return_value = "version"
        check.command.side_effect = ["version", "yes", "version", "no"]
        startup.observation_integration(check, runner)
        check.command.assert_called_with(
            "timedatectl", "show", "--property=NTPSynchronized", "--value"
        )
        with self.assertRaisesRegex(startup.Halt, "HOST_NTP_NOT_SYNCHRONIZED"):
            startup.observation_integration(check, runner)

    def test_running_dashboard_socket_requires_running_service(self):
        socket = {"ActiveState": "active", "SubState": "running", "UnitFileState": "enabled"}
        service = {"ActiveState": "active", "SubState": "running"}
        reader = startup.dashboard_unit_reader(Mock(side_effect=[socket, service]))
        self.assertEqual(reader(None, "linux-mt5-dashboard.socket")["SubState"], "listening")
        reader = startup.dashboard_unit_reader(Mock(side_effect=[socket, {"ActiveState": "failed"}]))
        with self.assertRaisesRegex(startup.Halt, "DASHBOARD_SERVICE_NOT_RUNNING"):
            reader(None, "linux-mt5-dashboard.socket")
