import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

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

    def test_invalid_role_fails_without_systemctl(self):
        run = Mock()
        self.assertFalse(start_preflight.check_inactive("unknown", run))
        run.assert_not_called()

    def test_main_requires_exactly_one_inactive_role(self):
        with unittest.mock.patch.object(start_preflight, "check_inactive", return_value=True):
            self.assertEqual(0, start_preflight.main(["PROP"]))
            self.assertEqual(1, start_preflight.main(["PROP", "PERSONAL"]))
        with unittest.mock.patch.object(start_preflight, "check_inactive", return_value=False):
            self.assertEqual(1, start_preflight.main(["PERSONAL"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
