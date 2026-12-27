"""Offline checks for credential delivery and bounded status retries."""
import subprocess
import unittest
from unittest.mock import patch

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
