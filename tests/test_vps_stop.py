"""Simulate the two owner stop paths without systemd, MT5 or account access."""
import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch, call

spec = importlib.util.spec_from_file_location("stop_step", Path(__file__).resolve().parents[1] / "scripts/vps_stop.py")
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class StopTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.marker = self.folder / "attempt"
        self.r = Mock(home=self.folder, source=self.folder, sha="test")
        self.r.boot_id.return_value = "boot"
        self.v = Mock()
        self.v.coordinator.return_value = self.r
        self.v.run.return_value = 3

    def test_owner_order_and_no_replay(self):
        with patch.object(s, "gate"), patch.object(s, "inspect", return_value="stopped"), patch.object(s, "stop") as stop:
            s.perform(self.v, self.r, self.marker)
            with self.assertRaisesRegex(s.Halt, "INSPECT_ONLY"):
                s.perform(self.v, self.r, self.marker)
            self.assertEqual(stop.call_args_list, [call(self.r, "PERSONAL"), call(self.r, "PROP")])

    def test_inspection_never_stops(self):
        with patch.object(s, "load_checks", return_value=self.v), patch.object(s, "stop") as stop, \
                patch.object(s, "inspect", return_value="stopped"):
            s.execute(False)
            stop.assert_not_called()
            self.v.run.assert_called_once_with("2.5", None)

    def test_unconfirmed_personal_blocks_prop(self):
        with patch.object(s, "gate"), patch.object(s, "inspect", return_value="running"), patch.object(s, "stop") as stop:
            with self.assertRaisesRegex(s.Halt, "PERSONAL_STOP_UNCONFIRMED"):
                s.perform(self.v, self.r, self.marker)
            stop.assert_called_once_with(self.r, "PERSONAL")

    def test_busy_before_dispatch(self):
        self.v.services.side_effect = ValueError("busy")
        with patch.object(s, "stop") as stop, self.assertRaises(ValueError):
            s.perform(self.v, self.r, self.marker)
        stop.assert_not_called()
        self.assertFalse(self.marker.exists())

    def test_stop_commands_and_failure(self):
        with patch.object(s.subprocess, "run") as system, patch.object(s, "runtime") as runtime:
            system.return_value.returncode = 1
            with self.assertRaisesRegex(s.Halt, "UNCONFIRMED"):
                s.stop(self.r, "PERSONAL")
            self.assertEqual(system.call_args.args[0], ["systemctl", "--system", "start",
                                                        "linux-mt5-terminal-stop-PERSONAL.service"])
            s.stop(self.r, "PROP")
            runtime.assert_called_once_with(self.r, "mt5", "terminal", "stop", "--role", "prop",
                                            "--confirm-quiesced", "--json")

    def test_topology_and_managed_identity(self):
        name = "linux-mt5-terminal@.service"
        wrapper = self.folder / ".config/systemd/user" / name
        source = self.folder / "systemd" / name
        for path in (wrapper, source):
            path.parent.mkdir(parents=True)
            path.write_text("test")
        def unit(runner, key, user=False):
            return dict(ActiveState="failed" if "PERSONAL" in key else "active",
                        FragmentPath=str(wrapper), NeedDaemonReload="no")
        self.v.unit.side_effect = unit
        def status(runner, *args):
            return dict(data_requested=False, terminal_id=args[-1], boot_id="boot", record_boot_id="boot",
                        runtime_matches=True, status="running", managed=True, lifecycle_status="running_managed",
                        last_operation="running", processes=[{}])
        with patch.object(s, "runtime", side_effect=status):
            s.gate(self.v, self.r, s.ROLES)
            wrapper.write_text("changed")
            with self.assertRaisesRegex(s.Halt, "WRAPPER_MISMATCH"):
                s.gate(self.v, self.r, s.ROLES)
        for change in (dict(managed=False), dict(processes=[{}, {}]), dict(record_boot_id="old"),
                       dict(runtime_matches=False), dict(last_operation="unknown")):
            with patch.object(s, "runtime", return_value=status(self.r, "PROP") | change), self.assertRaises(s.Halt):
                s.inspect(self.r, "PROP")
