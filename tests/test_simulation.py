"""Offline replay regression and restart equivalence without a broker."""
import json
from pathlib import Path
import tempfile
import unittest
from linux_mt5.contracts import TradeError
from linux_mt5.units.simulation import dispatch

FIXTURES = Path(__file__).parent/'fixtures'/'simulation'


class SimulationTests(unittest.TestCase):
    def test_loss_then_three_phase_pass(self):
        scenario = json.loads((FIXTURES/'loss-recovery.json').read_text())
        with tempfile.TemporaryDirectory() as home:
            dispatch(home,'a','create',scenario)
            dispatch(home,'a','step')
            first = dispatch(home,'a','step')
            self.assertEqual('605.00',first['history'][0]['remaining_target'])
            state = dispatch(home,'a','run')
            self.assertEqual('completed',state['status'])
            self.assertEqual(['6480.00','6300.00','6360.00'],
                             [p['prop_balance'] for p in state['phases']])
            self.assertEqual(state,dispatch(home,'a','run'))
            report = dispatch(home,'a','report')
            self.assertFalse(report['broker_verified'])
            self.assertEqual(4,sum(p['pairs'] for p in report['phases']))
            self.assertEqual(9,len(dispatch(home,'a','export-csv')['csv'].splitlines()))

    def test_pause_resume_and_idempotent_create(self):
        scenario = json.loads((FIXTURES/'loss-recovery.json').read_text())
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            dispatch(first,'same','create',scenario)
            expected = dispatch(first,'same','run')
            dispatch(second,'same','create',scenario)
            dispatch(second,'same','step')
            dispatch(second,'same','step')
            paused = dispatch(second,'same','pause')
            self.assertEqual(paused,dispatch(second,'same','run'))
            self.assertEqual(paused,dispatch(second,'same','create',scenario))
            dispatch(second,'same','resume')
            self.assertEqual(expected,dispatch(second,'same','run'))
            self.assertEqual(dispatch(first,'same','report'),dispatch(second,'same','report'))
            self.assertFalse((Path(second)/'state.sqlite3').exists())

    def test_freeze_and_new_accounts(self):
        scenario = json.loads((FIXTURES/'first-win.json').read_text())
        with tempfile.TemporaryDirectory() as home:
            dispatch(home,'a','create',scenario)
            result = dispatch(home,'a','run')
            self.assertEqual('awaiting_approval',result['status'])
            self.assertEqual('passed',result['phases'][0]['status'])
            self.assertEqual(result,dispatch(home,'a','run'))
            scenario['events'].append(dict(scenario['events'][0],phase=2))
            dispatch(home,'b','create',scenario)
            with self.assertRaises(TradeError):
                dispatch(home,'b','run')
            self.assertEqual(2,dispatch(home,'b','status')['cursor'])

    def test_daily_limit_and_new_day(self):
        scenario = json.loads((FIXTURES/'daily-limit.json').read_text())
        with tempfile.TemporaryDirectory() as home:
            dispatch(home,'a','create',scenario)
            dispatch(home,'a','step')
            state = dispatch(home,'a','step')
            self.assertEqual('day_limit',state['status'])
            state = dispatch(home,'a','step')
            self.assertEqual(0,state['phases'][0]['daily_count'])
            self.assertEqual(1,state['phases'][0]['count'])
            self.assertEqual('awaiting_approval',dispatch(home,'a','run')['status'])
