"""Cross-leg policy, actual worker request construction and independent settlement."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import test_chain
from linux_mt5.bridge import worker
from linux_mt5.contracts import TradeError
from linux_mt5.units.chain import Chain
from linux_mt5.units.pair_supervisor import decide
from linux_mt5.units.tracking import track


class PolicyTests(unittest.TestCase):
    def test_symmetric_sl_tp_no_peer_order(self):
        for reason in ('sl','tp'):
            for first in (0,1):
                legs=[dict(status='filled',ticket=i+1) for i in range(2)]
                legs[first].update(closed=True,reason=reason)
                decision=decide(legs,['broker']*2,'independent',40)
                self.assertEqual(('personal_open','prop_open')[first],decision.status)
                self.assertFalse(decision.exits)
                self.assertEqual((1-first,),decide(legs,['broker']*2,'synchronized',40).exits)
                self.assertEqual((1-first,),decide(legs,['broker']*2,'independent',40,drain=True).exits)

    def test_uncertainty_never_authorizes_unknown_ticket(self):
        legs=[dict(status='review',ticket=777),dict(status='filled',ticket=88)]
        self.assertFalse(decide(legs,['broker']*2,'independent',29.99).closing)
        self.assertEqual((1,),decide(legs,['broker']*2,'independent',30).exits)
        legs[0]['partial_pending']=True
        self.assertEqual((1,),decide(legs,['broker']*2,'independent',1).exits)
        self.assertFalse(decide(legs,['broker','display'],'independent',30,drain=True).exits)

    def test_personal_native_request_and_position_protection(self):
        meta=SimpleNamespace(volume_min=.01,volume_step=.01,volume_max=100,trade_tick_size=.01,
            filling_mode=1,trade_stops_level=1,point=.01,trade_mode=1,trade_exemode=2,digits=2)
        mt=SimpleNamespace(symbol_select=lambda *a:True,symbol_info=lambda symbol:meta,
            ORDER_TYPE_BUY=0,ORDER_TYPE_SELL=1,ORDER_FILLING_FOK=0,SYMBOL_TRADE_EXECUTION_MARKET=2,
            TRADE_ACTION_DEAL=1,positions_get=lambda:(),orders_get=lambda:(),
            order_calc_profit=lambda kind,symbol,volume,entry,exit:(entry-exit)*volume*100,
            order_check=lambda req:SimpleNamespace(retcode=0))
        data=dict(role='personal',symbol='XAUUSD',side='SELL',volume=.1,deviation=30,id='native',
                  sl=100,bracket=dict(unit='cash',side='SELL',stop=60,take=15))
        with patch.object(worker,'quote',return_value=SimpleNamespace(ask=2000.2,bid=2000)):
            req=worker.prepare(mt,data)
        self.assertEqual((2006,1998.5),(req['sl'],req['tp']))
        pos=SimpleNamespace(ticket=123,sl=2006,tp=1998.5)
        with patch.object(worker,'position',return_value=pos):
            data.update(stop_price=2006,target_price=1998.5)
            self.assertEqual('open',worker.status(mt,data)['state'])
            pos.tp=0
            with self.assertRaises(ValueError):
                worker.status(mt,data)


class IndependentChainTests(unittest.TestCase):
    setUp=test_chain.ChainTests.setUp
    step=test_chain.ChainTests.step

    def configure(self):
        self.spec['personal_brackets']=[dict(sl_cash=str(v),tp_cash='15') for v in (60,74,85,98)]
        self.chain=Chain(self.bridge,self.spec)
        original=self.bridge.worker_factory
        class NativeWorker(original):
            def call(self,request,timeout=25):
                result=super().call(request,timeout)
                if request[2]=='status' and result['state']=='closed':
                    result['reason']='sl' if result['net']<0 else 'tp'
                return result
        self.bridge.worker_factory=NativeWorker
        for lane in self.lanes:
            lane.factory=NativeWorker

    def test_prop_stops_first_personal_stays_until_own_target(self):
        self.configure()
        pair=self.step()
        legs=dict(self.sent)
        self.assertEqual(('prop','personal'),(legs[0]['role'],legs[1]['role']))
        self.assertEqual((60,15),(legs[1]['bracket']['stop'],legs[1]['bracket']['take']))
        self.closed[0]=-120
        self.balances[0]-=120
        self.chain=Chain(self.bridge,self.spec)
        self.assertEqual('personal_open',self.step()['status'])
        self.assertEqual('personal_open',self.step()['status'])
        self.assertEqual(pair['request_id'],self.chain.state()['pending'])
        report=track(self.bridge.store.home,timeline=True)['pairs'][0]
        self.assertEqual('independent_exit',report['decision'])
        self.assertEqual('independent',report['exit_policy'])
        self.closed[1]=15
        self.balances[1]+=15
        self.assertEqual(1,self.step()['count'])
        self.assertFalse(any(op=='close' for _,op in self.operations))
        self.now+=60
        self.step()
        self.assertEqual(74,dict(self.sent)[1]['bracket']['stop'])

    def test_personal_stops_first_no_prop_close(self):
        self.configure()
        self.step()
        self.closed[1]=-60
        self.balances[1]-=60
        self.assertEqual('prop_open',self.step()['status'])
        self.assertFalse(any(op=='close' for _,op in self.operations))
        self.closed[0]=480
        self.balances[0]+=480
        self.assertEqual('passed',self.step()['status'])

    def test_invalid_or_over_budget_schedule(self):
        self.configure()
        self.spec['personal_brackets'][0]['sl_cash']='99'
        with self.assertRaises(TradeError):
            self.step()
        self.spec['personal_brackets'].pop()
        with self.assertRaises(TradeError):
            Chain(self.bridge,self.spec)
        self.assertFalse(self.sent)

    def test_definitive_personal_rejection_immediate_prop_compensation(self):
        original=self.bridge.worker_factory
        class Rejection(original):
            def call(self,request,timeout=25):
                if request[2]=='open' and request[1]['login']=='2':
                    return dict(state='rejected',code=10006,deal=0,order_id=0,volume=0)
                return super().call(request,timeout)
        self.lanes[1].factory=Rejection
        pair=self.step()
        self.assertEqual('completed',pair['status'])
        self.assertEqual('peer_rejected',pair['close_reason'])
        self.assertEqual({0:15},self.closed)
        self.assertEqual(1,self.operations.count((0,'close')))
        self.assertEqual(0,self.operations.count((1,'close')))
        self.assertEqual(0,self.chain.state()['count'])
        from linux_mt5.units.reservations import check_reservation
        from linux_mt5.units.data import Store
        with self.assertRaises(TradeError):
            self.step()
        fresh = Store(self.bridge.store.home)
        self.addCleanup(fresh.close)
        for alias in ('P', 'S'):
            with self.assertRaises(TradeError) as error:
                check_reservation(fresh, alias, 'different')
            self.assertEqual('ACCOUNT_RESERVED', error.exception.code)
        from linux_mt5.units.tracking import track, render
        report = track(fresh.home, pair_id=pair['request_id'])
        self.assertTrue(report['pairs'][0]['settlement_pending'])
        self.assertIn('SETTLEMENT PENDING', render(report))
        self.assertEqual(pair['request_id'], self.chain.state()['pending'])
        self.assertEqual(1,self.operations.count((0,'close')))

    def test_late_fill_after_compensation_is_closed_once(self):
        original=self.bridge.worker_factory
        outer=self
        class Delayed(original):
            def call(self,request,timeout=25):
                if request[2]=='open':
                    outer.operations.append((1,'open'))
                    return dict(state='unconfirmed',order_id=21,deal=33,volume=request[3]['volume'],
                                stop_price=100,target_price=200)
                if request[2]=='recover_acknowledged':
                    if not outer.ready:
                        return dict(state='waiting')
                    return dict(state='open',ticket=101,position=11,evidence='exact_entry_deal',
                                deal=33,order_id=21,volume=request[3]['volume'],stop_price=100,target_price=200)
                return super().call(request,timeout)
        self.lanes[1].factory=Delayed
        self.ready=False
        pair=self.step()
        self.assertEqual('review',pair['status'])
        with patch('linux_mt5.units.recovery.elapsed',return_value=31):
            self.assertEqual('review',self.step()['status'])
        self.assertEqual({0:15},self.closed)
        self.ready=True
        unit=self.chain.unit
        for _ in range(2):
            self.assertEqual('completed',unit.reconcile(pair['request_id'],lanes=self.lanes)['status'])
        for index in (0,1):
            self.assertEqual(1,self.operations.count((index,'close')))
            self.assertEqual(1,self.operations.count((index,'open')))
