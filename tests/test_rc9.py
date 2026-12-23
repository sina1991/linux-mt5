import json
from contextlib import nullcontext
import unittest
from unittest.mock import Mock, patch
from scripts.rc9_preflight import inspect_pair


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.bridge = Mock()
        self.bridge.config = {'accounts': {
            a: dict(login=str(i), server='private-server', terminal=f'C:/{a}/terminal64.exe',
                    dry_run=i == 1) for i, a in enumerate(('p', 's'), 1)}}
        self.bridge.terminal_lock.side_effect = lambda path: nullcontext()
        self.data = dict(
            probe=dict(trade_mode=0, connected=True, currency='USD', account_trading=True,
                       expert_allowed=True, terminal_trading=True, python_api=True),
            configuration=dict(state='configuration', currency='USD', symbols=['XAUUSD'],
                               base_asset='XAU', quote_asset='USD', minimum=.01, maximum=1,
                               step=.01, contract_size=100, volume_valid=True, adjusted_age=1,
                               raw_age=1, bid=10, ask=11, account_trading=True,
                               terminal_trading=True, python_api=True),
            exposure=dict(state='exposure', positions=0, orders=0))

        def read(alias, op, payload=None):
            return dict(self.bridge.config['accounts'][alias], **self.data[op])
        self.bridge.request.side_effect = read

    def inspect(self):
        with patch('scripts.rc9_preflight.terminal_control', return_value={}):
            return inspect_pair(self.bridge, ('p', 's'), (.01, .02))

    def test_only_reads_and_redaction(self):
        result = self.inspect()
        self.assertIsNone(result['issue'])
        self.assertTrue(result['prop']['dry_run'])
        self.assertFalse(result['personal']['dry_run'])
        self.assertNotIn('private-server', json.dumps(result))
        self.assertEqual([x.args[1] for x in self.bridge.request.call_args_list],
                         ['probe', 'configuration', 'exposure'] * 2)

    def test_real_or_unknown_stops_at_probe(self):
        for mode in (2, 1, False, None):
            self.bridge.reset_mock()
            self.data['probe']['trade_mode'] = mode
            self.assertEqual(self.inspect()['prop']['issue'], 'demo_unconfirmed')
            self.bridge.request.assert_called_once_with('p', 'probe')

    def test_bad_evidence(self):
        for op, key, value, issue in (
                ('probe', 'server', 'other', 'identity'), ('probe', 'expert_allowed', False, 'permissions'),
                ('configuration', 'adjusted_age', 16, 'quote'), ('configuration', 'step', .03, 'volume'),
                ('configuration', 'contract_size', float('nan'), 'contract'),
                ('exposure', 'orders', 1, 'exposure'), ('exposure', 'positions', False, 'exposure')):
            with self.subTest(key=key), patch.dict(self.data[op], {key: value}):
                self.assertEqual(self.inspect()['prop']['issue'], issue)

    def test_duplicate(self):
        self.bridge.config['accounts']['s']['login'] = '01'
        self.assertEqual(self.inspect()['issue'], 'duplicate_assignment')
        self.bridge.request.assert_not_called()
