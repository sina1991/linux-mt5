import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).parent))
import start_preflight


class StartPreflightTests(unittest.TestCase):
    def test_only_known_inactive_role_unit_allows_restart(self):
        for role in ("prop", "personal"):
            run = Mock(return_value=SimpleNamespace(returncode=3))
            self.assertTrue(start_preflight.check_inactive(role, run))
            self.assertEqual(run.call_args.args[0][-1],
                             "linux-mt5-terminal-start-" + role.upper() + ".service")
            run.return_value = SimpleNamespace(returncode=0)
            self.assertFalse(start_preflight.check_inactive(role, run))
            run.return_value = SimpleNamespace(returncode=4)
            self.assertFalse(start_preflight.check_inactive(role, run))

    def test_owned_requires_helper_exit_and_active_child_cgroup(self):
        for role in ("prop", "personal"):
            run = Mock(return_value=SimpleNamespace(returncode=0, stdout="active\n0\n"))
            self.assertTrue(start_preflight.check_owned(role, run))
            self.assertEqual(run.call_args.args[0][-1],
                             "linux-mt5-terminal-start-" + role.upper() + ".service")
        run = Mock(return_value=SimpleNamespace(returncode=0, stdout="active\n123\n"))
        ticks = iter((0, 6))
        self.assertFalse(start_preflight.check_owned("prop", run, sleep=Mock(),
                                                     clock=lambda: next(ticks)))

    def test_invalid_role_fails_without_systemctl(self):
        run = Mock()
        self.assertFalse(start_preflight.check_inactive("unknown", run))
        run.assert_not_called()

    def test_main_requires_exactly_one_inactive_role(self):
        with patch.object(start_preflight, "check_inactive", return_value=True):
            self.assertEqual(0, start_preflight.main(["PROP"]))
            self.assertEqual(1, start_preflight.main(["PROP", "PERSONAL"]))
        with patch.object(start_preflight, "check_inactive", return_value=False):
            self.assertEqual(1, start_preflight.main(["PERSONAL"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
