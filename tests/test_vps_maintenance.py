"""Simulate maintenance gates for failed PERSONAL wrapper with active helper."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock, patch, call

spec = importlib.util.spec_from_file_location("maintenance", Path(__file__).resolve().parents[1] / "scripts/vps_maintenance.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.check, self.stop, self.start, self.runner = (Mock() for _ in range(4))
        self.start.names.side_effect = lambda role: (role, role + "-helper")
        self.check.unit.side_effect = [{"ActiveState": x} for x in
                                      ("failed", "active", "inactive", "active", "active", "inactive")]

    def test_order_and_verify(self):
        self.stop.inspect.side_effect = ["running", "stopped", "stopped", "running", "stopped"]
        m.stop_both(self.check, self.stop, self.start, self.runner)
        self.assertEqual(self.stop.stop.call_args_list, [call(self.runner, "PERSONAL"), call(self.runner, "PROP")])

    def test_uncertain_stop_blocks_prop(self):
        self.stop.inspect.side_effect = ["running", "running"]
        with self.assertRaisesRegex(RuntimeError, "STOP_UNCONFIRMED"):
            m.stop_both(self.check, self.stop, self.start, self.runner)
        self.stop.stop.assert_called_once_with(self.runner, "PERSONAL")

    def test_fresh_check_failure_keeps_observers(self):
        self.runner.user_systemctl.return_value = ("timer-stop",)
        self.check.unit.side_effect = None
        self.check.unit.return_value = {"ActiveState": "inactive"}
        self.check.live.side_effect = RuntimeError("BROKER")
        with self.assertRaisesRegex(RuntimeError, "BROKER"):
            m.pause(self.check, self.runner)
        self.check.command.assert_called_once_with("timer-stop")

    def test_default_no_dispatch(self):
        with patch.object(m, "load_window") as loader:
            self.assertEqual(m.execute(False), 3)
            loader.return_value.load.assert_not_called()
