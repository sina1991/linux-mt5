import time
import unittest
from types import SimpleNamespace
from linux_mt5.bridge import worker


class LiveBarsTests(unittest.TestCase):
    def test_closed_m1_read_only_and_validation(self):
        stamp = int(time.time()//60)*60-60
        row = dict(time=stamp, open=2000, high=2002, low=1999, close=2001)
        calls = []
        fake = SimpleNamespace(terminal_info=lambda:SimpleNamespace(connected=True),
                               account_info=lambda:SimpleNamespace(login=1, server='fake'),
                               symbol_select=lambda *args:True, TIMEFRAME_M1=1)
        def rates(*args):
            calls.append(args)
            return [row]
        fake.copy_rates_from_pos = rates
        identity = {'login':'1','server':'fake','diagnostics':True}
        report = worker.execute(fake,identity,'bars_m1',{'symbol':'XAUUSD','count':1})
        self.assertEqual('bars_m1',report['state'])
        self.assertEqual([('XAUUSD',1,1,1)],calls)
        self.assertFalse(report['bars'][0]['isOpen'])
        row['time'] = stamp+120
        with self.assertRaises(worker.ValidationError):
            worker.execute(fake,identity,'bars_m1',{'symbol':'XAUUSD','count':1})
