"""Observer diagnostics reveal only reviewed error codes, never raw log messages."""
import importlib.util
import json
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("observer_diag", Path(__file__).resolve().parents[1] / "scripts/vps_observer_diag.py")
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class DiagnosticTests(unittest.TestCase):
    def test_only_allowlisted_json_codes(self):
        rows = [dict(MESSAGE=json.dumps({"ok": False, "error": "CONNECTION_UNVERIFIED", "secret": "private"})),
                dict(MESSAGE=json.dumps({"ok": False, "error": "account-12345"})),
                dict(MESSAGE=json.dumps({"ok": False, "error": {"code": "private"}})),
                dict(MESSAGE="private raw message"),
                dict(MESSAGE=json.dumps({"ok": True, "error": "CREDENTIAL_MISSING"}))]
        counts, other = s.journal_codes("\n".join(map(json.dumps, rows)))
        self.assertEqual(dict(counts), {"CONNECTION_UNVERIFIED": 1})
        self.assertEqual(other, 2)

    def test_malformed_and_nonobject_logs_do_not_escape(self):
        self.assertEqual(s.journal_codes('bad\nnull\n{"MESSAGE":"null"}\n{"MESSAGE":123}'), ({}, 0))
