"""Real SQLite local execution using the existing Chain and fixture market ticks."""
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from linux_mt5.contracts import TradeError
from linux_mt5.management.profile_run import ProfileRun
from linux_mt5.units.data import Store
from linux_mt5.ops.deployment_policy import read_ledger
from test_phase_policy import config


class ProfileRunTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,23,12,0,5,tzinfo=timezone.utc).timestamp()
        self.enterContext(patch('time.time',side_effect=lambda:self.now))
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store=Store(self.home)
        self.addCleanup(lambda:self.store.close())
        self.a,self.b='local:123456789012','local:123456789013'
        self.rid='a'*32
        self.source=dict(login='10',server='fixture',terminal='C:\\test\\terminal64.exe')
        ctx=dict(chain_id='b'*32,profile='blue',phase=1,accounts=dict(prop=self.a,personal=self.b))
        spec=dict(phase=1,config=dict(config(run_id=self.rid),personal_base='10000'),
                  prop=self.a,personal=self.b,strategy='spike',armed_at=self.now-120,
                  daily_pairs=2,news_utc=[],news_valid_until=self.now+86400,exit_policy='independent')
        self.ticket=dict(run_id=self.rid,context=ctx,accounts={
            a:dict(login=a[6:],currency='USD',opening_balance=balance)
            for a,balance in ((self.a,'6000.00'),(self.b,'10000.00'))},
            mode='full_automatic',backend='local',spec=spec,market_role='prop',
            market_identity=self.source,risk_percent='2')
        self.run=ProfileRun(self.store,self.ticket)

    def market(self,bid=2000,ask=2000.01,allowed=True):
        stamp=int(self.now//60)*60-60
        return dict(ok=True,source='persistent_worker_live',stale=False,terminal_ownership_verified=True,
                    market_identity=self.source,observed_unix=self.now,risk_percent=2,
                    quote=dict(symbol='XAUUSD',currency='USD',quote_asset='USD',bid=bid,ask=ask,
                               tick_size=.01,contract_size=100,minimum=.01,maximum=100,step=.01,
                               timestamp_verified=True,tick_utc=self.now),
                    entry_allowed=allowed,entry_expires=self.now+60 if allowed else None,
                    bars=[dict(isOpen=False,open=2000,high=2005,low=1999,close=2004,
                               openTime=datetime.fromtimestamp(stamp,timezone.utc).isoformat())])

    def step(self,**kwargs):
        self.run.execution.update_market(self.market(**kwargs))
        with self.run.chain.unit.lanes() as lanes:
            return self.run.chain.step(lanes,execute=True)

    def reopen(self):
        self.store.close()
        self.store=Store(self.home)
        self.run=ProfileRun(self.store,self.ticket)

    def test_existing_chain_opposite_entry_independent_exit_restart_and_pass(self):
        opened=self.step()
        self.assertEqual(opened['status'],'paired')
        self.assertEqual(opened['payload']['routing'],['local','local'])
        self.assertNotEqual(*[o['side'] for o in opened['payload']['orders']])
        self.assertFalse(any(r['submitted'] for r in opened['results']))
        self.reopen()
        self.now+=1
        self.assertEqual(self.step(bid=2006.01,ask=2006.02,allowed=False)['status'],'personal_open')
        self.assertTrue(self.run.chain.state()['pending'])
        with self.assertRaisesRegex(ValueError,'LOCAL_EXPOSURE|PAIR_RESERVED|CHAIN_PENDING'):
            read_ledger(self.home/'simulator.sqlite')
        self.now+=1
        settled=self.step(bid=2006.51,ask=2006.52,allowed=False)
        self.assertEqual(settled['status'],'passed')
        proof=self.run.proof()
        self.assertEqual(proof['settlement']['reason'],'TARGET_REACHED')
        self.assertEqual(proof['balances'],{self.a:'6480.00',self.b:'9934.80'})
        self.reopen()
        self.assertEqual(self.run.proof(),proof)
        self.assertTrue(read_ledger(self.home/'simulator.sqlite')['local_idle'])
        self.assertEqual(len([v for v in self.store.events() if v['kind']=='local.opened']),2)

    def test_clock_block_and_pause_no_entries(self):
        with self.assertRaisesRegex(TradeError,'Time Manager'):
            self.step(allowed=False)
        self.assertIsNone(self.run.chain.state()['pending'])
        result=self.run.run(lambda:self.market(allowed=False),cycles=1)
        self.assertEqual(result['count'],0)
        self.assertTrue(result['exposure_empty'])
        result=self.run.run(lambda:self.fail('unexpected feed'),stopping=lambda:True)
        self.assertEqual(result['count'],0)

    def test_pause_drains_pending_pair_without_new_entry(self):
        self.assertEqual(self.step()['status'],'paired')
        self.now+=1
        calls=[]
        def feed():
            calls.append(1)
            return self.market(bid=2006.51,ask=2006.52,allowed=False)
        proof=self.run.run(feed,cycles=2,stopping=lambda:True)
        self.assertEqual(proof['status'],'passed')
        self.assertTrue(proof['exposure_empty'])
        self.assertEqual(len(calls),1)
        self.assertEqual(len([v for v in self.store.events() if v['kind']=='local.opened']),2)

    def test_changed_ticket_and_market_identity(self):
        changed=dict(self.ticket,spec=dict(self.ticket['spec'],strategy='immediate'))
        with self.assertRaisesRegex(TradeError,'Run configuration changed'):
            ProfileRun(self.store,changed)
        bad=self.market();bad['market_identity']=dict(self.source,login='11')
        with self.assertRaises(TradeError):
            self.run.execution.update_market(bad)

    def test_local_partial_dispatch_no_resend(self):
        # Durable reserve and first cash fill, then process failure before peer.
        original=self.run.execution.entry
        def fail_second(order,pair_id,preview,fault):
            if order.account_id==self.b and not preview:
                raise RuntimeError('interrupted')
            return original(order,pair_id,preview,fault)
        with patch.object(self.run.execution,'entry',side_effect=fail_second):
            result=self.step()
        self.assertIn(result['status'],('review','completed'))
        self.reopen()
        self.now+=1
        with self.assertRaises(TradeError):
            self.step()
        self.assertTrue(self.run.chain.state()['pending'])
        self.assertEqual(len([v for v in self.store.events() if v['kind']=='local.opened']),1)
        with self.assertRaises(TradeError):
            self.run.proof()
        result=self.run.resolve_failed()
        self.assertEqual(result['status'],'ended')
        self.assertIsNone(result['settlement'])
        self.assertTrue(result['exposure_empty'])
        self.assertIsNone(self.run.chain.state()['pending'])

    def test_invalid_claim_and_balance_mismatch(self):
        with self.assertRaises(TradeError):
            self.run.execution.update_market(dict(self.market(),risk_percent=3))
        self.step();self.now+=1
        self.step(bid=2007,ask=2007.01)
        pair=self.store.state('pair:'+self.run.chain.state()['last_pair'])
        with self.store.transaction():
            pair['observed'][0]['net']+=1
            self.store.set_state('pair:'+pair['request_id'],pair)
        with self.assertRaises(TradeError):
            self.run.proof()


if __name__=='__main__':
    unittest.main()
