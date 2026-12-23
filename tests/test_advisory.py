import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from linux_mt5.cli import main
from linux_mt5.units.advisory import advise
from test_legacy_signals import NOW, rows


class AdvisoryTests(unittest.TestCase):
    def test_manual_side_and_expiry(self):
        for strategy,side in [('immediate','SELL'),('spike','BUY')]:
            data = advise(rows(strategy),strategy,'prop',NOW)
            self.assertEqual(side,data['manual_action'])
            self.assertNotEqual(side,advise(rows(strategy),strategy,'personal',NOW)['manual_action'])
            self.assertEqual('waiting',advise(rows(strategy),strategy,'both',NOW+60)['status'])
            self.assertFalse(data['submitted'])
            self.assertNotIn('request',data)

    def test_file_never_creates_store_or_accepts_execute(self):
        with tempfile.TemporaryDirectory() as home:
            file = Path(home)/'bars.json'
            file.write_text(json.dumps(rows('spike')))
            args = ['--home',home,'strategy','signal-only','--strategy','spike','--bars',str(file)]
            with patch('time.time',return_value=NOW),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(args),0)
                self.assertEqual(main(args+['--execute']),2)
            self.assertEqual(list(Path(home).iterdir()),[file])

    def test_live_uses_only_read_operation(self):
        with patch('linux_mt5.bridge.client.Bridge') as factory, patch('time.time',return_value=NOW), \
                patch('linux_mt5.bridge.signal_feed.terminal_control',return_value={}), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            bridge = factory.return_value
            bridge.config = {'accounts':{'FEED':{'terminal':'test'}}}
            bridge.request.return_value = dict(state='bars_m1',symbol='XAUUSD',bars=rows('spike'))
            code = main(['--backend','mt5','--bridge-config','test','strategy','signal-only',
                         '--account','FEED','--manual','personal','--strategy','spike'])
            self.assertEqual(code,0)
            self.assertEqual(json.loads(output.getvalue())['data']['manual_action'],'SELL')
            bridge.request.assert_called_once_with('FEED','bars_m1',{'symbol':'XAUUSD','count':31})
            bridge.store.transaction.assert_not_called()
