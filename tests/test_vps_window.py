"""Admission requires the observed failed wrapper with a healthy START unit."""
from pathlib import Path
import importlib.util
import unittest
from unittest.mock import Mock

spec = importlib.util.spec_from_file_location("window", Path(__file__).resolve().parents[1] / "scripts/vps_window.py")
window = importlib.util.module_from_spec(spec)
spec.loader.exec_module(window)


class WindowTests(unittest.TestCase):
    def test_failed_personal_wrapper_with_active_start(self):
        check = Mock()
        check.unit.side_effect = [{"ActiveState": "failed"}, {"ActiveState": "active", "SubState": "running"},
                                  {"ActiveState": "active"}]
        window.topology(check, Mock(), "PERSONAL")

    def test_old_topology_rejected(self):
        check = Mock()
        check.unit.side_effect = [{"ActiveState": "failed"}, {"ActiveState": "failed"}]
        with self.assertRaisesRegex(RuntimeError, "TOPOLOGY_CHANGED"):
            window.topology(check, Mock(), "PERSONAL")
