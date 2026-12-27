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

    def test_owned_accepts_both_named_property_orders(self):
        outputs = (
            "ActiveState=active\nMainPID=0\n",
            "MainPID=0\nActiveState=active\n",
        )
        for output in outputs:
            with self.subTest(output=output):
                run = Mock(return_value=SimpleNamespace(returncode=0, stdout=output))
                self.assertTrue(start_preflight.check_owned("prop", run))
                command = run.call_args.args[0]
                self.assertIn("--property=ActiveState,MainPID", command)
                self.assertNotIn("--value", command)

    def test_owned_rejects_missing_duplicate_or_malformed_properties(self):
        invalid_outputs = (
            "ActiveState=active\n",
            "MainPID=0\n",
            "ActiveState=active\nMainPID=0\nMainPID=0\n",
            "ActiveState=active\nActiveState=active\nMainPID=0\n",
            "ActiveState active\nMainPID=0\n",
            "=active\nMainPID=0\n",
            "ActiveState=\nMainPID=0\n",
            "ActiveState=unknown\nMainPID=0\n",
            "ActiveState=active\nMainPID=abc\n",
            "ActiveState=active\nMainPID=-1\n",
            "ActiveState=active\nMainPID=0\nmalformed\n",
        )
        for output in invalid_outputs:
            with self.subTest(output=output):
                run = Mock(return_value=SimpleNamespace(returncode=0, stdout=output))
                self.assertFalse(start_preflight.check_owned("prop", run))

    def test_owned_requires_helper_exit_and_active_child_cgroup(self):
        run = Mock(return_value=SimpleNamespace(
            returncode=0, stdout="MainPID=123\nActiveState=active\n"))
        ticks = iter((0, 0, 6, 15))
        self.assertFalse(start_preflight.check_owned("prop", run, sleep=Mock(),
                                                     clock=lambda: next(ticks)))

    def test_owned_delayed_helper_exit(self):
        run = Mock(side_effect=[
            SimpleNamespace(returncode=0, stdout="MainPID=123\nActiveState=active\n"),
            SimpleNamespace(returncode=0, stdout="MainPID=0\nActiveState=active\n")])
        self.assertTrue(start_preflight.check_owned(
            "personal", run, sleep=Mock(), clock=Mock(side_effect=[0, 0, 5, 6, 6.1])))
        self.assertEqual(run.call_args.kwargs["timeout"], 9)

    def test_owned_late_success_rejected(self):
        run = Mock(return_value=SimpleNamespace(
            returncode=0, stdout="MainPID=0\nActiveState=active\n"))
        self.assertFalse(start_preflight.check_owned(
            "personal", run, sleep=Mock(), clock=Mock(side_effect=[0, 14, 15])))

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
