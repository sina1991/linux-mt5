"""Exact order evidence from fake MT5 history. Never open or close a position."""
from types import SimpleNamespace as Row
import time
import unittest
from unittest.mock import Mock, patch

from linux_mt5.bridge import worker
from linux_mt5.bridge.evidence import recover_entry


class SplitTests(unittest.TestCase):
    def setUp(self):
        self.mt = Mock(DEAL_ENTRY_IN=0, DEAL_ENTRY_OUT=1, ORDER_TYPE_BUY=0, ORDER_TYPE_SELL=1,
                       POSITION_TYPE_BUY=0, DEAL_REASON_TP=5, DEAL_REASON_SL=6)
        self.enterContext(patch.object(worker,'account'))
        self.mt.orders_get.return_value = ()
        self.mt.positions_get.return_value = ()
        self.p = dict(symbol='XAUUSD', side='BUY', order_id=8, deal=12, volume=.3,
                      sent_ms=int(time.time()*1000), role='prop', stop_price=100, target_price=110)
        self.rows = [Row(ticket=t, order=8, symbol='XAUUSD', position_id=50,
                         volume=v, type=0, entry=0, magic=worker.MAGIC, time_msc=t, price=102,
                         profit=0, commission=-1, swap=0, fee=0) for t,v in ((11,.1),(12,.2))]
        self.mt.history_deals_get.return_value = self.rows
        self.mt.history_orders_get.return_value = ()
        self.mt.account_info.return_value = None
        self.addCleanup(self.mt.order_send.assert_not_called)

    def observe(self):
        return worker.recover_acknowledged(self.mt, {}, self.p, observe_only=True)

    def test_exact_split_closed(self):
        exit_row = Row(**vars(self.rows[0]))
        exit_row.__dict__.update(ticket=21, order=9, entry=1, type=1, volume=.3, profit=15,
                                 reason=5, time_msc=21)
        self.mt.history_deals_get.side_effect = [self.rows, [*self.rows, exit_row]]
        result = self.observe()
        self.assertEqual(('closed',12,[11,12]), (result['state'],result['net'],result['entry_deals']))

    def test_exact_split_live_window(self):
        self.mt.history_deals_get.side_effect = [(), self.rows]
        self.mt.positions_get.return_value = (Row(identifier=50, symbol='XAUUSD', magic=worker.MAGIC,
            volume=.3, type=0, ticket=22, sl=100, tp=110, price_open=102),)
        seen = self.observe()
        bridge = Mock()
        bridge.request.return_value = seen
        receipt, _ = recover_entry(bridge,'P',self.p,dict(broker_result=dict(self.p,state='unconfirmed')))
        self.assertEqual([11,12], receipt['entry_deals'])
        self.assertFalse(receipt['partial_fill'])

    def test_empty_history_and_missing_ack(self):
        self.mt.history_deals_get.return_value = ()
        self.assertEqual('waiting', self.observe()['state'])
        bridge = Mock()
        self.assertIsNone(recover_entry(bridge,'P',self.p,dict(broker_result=dict(self.p,deal=0,state='partial'))))
        bridge.request.assert_not_called()

    def test_ambiguous_evidence_is_not_a_fill(self):
        for field,value in [('ticket',12),('position_id',49),('type',1),('magic',0),
                            ('entry',1),('order',9),('volume',.2),('symbol','other')]:
            with self.subTest(field=field), patch.object(self.rows[0],field,value):
                with self.assertRaises(ValueError):
                    self.observe()
        self.mt.history_deals_get.side_effect = [(), self.rows]
        self.p['volume'] = .2
        with self.assertRaises(ValueError):
            self.observe()
