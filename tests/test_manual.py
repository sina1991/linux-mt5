"""Read-only manual trade workflows with a fake terminal and real SQLite."""
from contextlib import redirect_stdout
import io
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_chain
from linux_mt5.bridge.client import Bridge
from linux_mt5.bridge.manual import Manual
from linux_mt5.bridge import worker
from linux_mt5.cli import main
from linux_mt5.contracts import TradeError
from linux_mt5.units.tracking import track, render


class ManualTests(unittest.TestCase):
    switch=test_chain.ChainTests.switch
    step=test_chain.ChainTests.step

    def setUp(self):
        test_chain.ChainTests.setUp(self)
        self.switch(True,True)
        self.pair=self.step()
        self.key=self.pair['request_id']
        self.store=self.bridge.store
        self.rows=[]
        self.deals=[]
        self.calls=[]
        outer=self
        class Reader:
            def __init__(self,command): pass
            def close(self): pass
            def call(self,request,timeout=25):
                terminal,identity,op,payload=request
                outer.calls.append(op)
                result=dict(state=op,login=identity['login'],server='test',currency='USD')
                if op=='manual_quote':
                    if payload['side']=='BUY':
                        return dict(result,price=2000,sl=1999,tp=2003)
                    return dict(result,price=2000,sl=2006,tp=1998.5)
                if op in ('manual_positions','manual_history'):
                    return dict(result,positions=outer.rows,deals=outer.deals)
                raise AssertionError(op)
        self.bridge.worker_factory=Reader
        self.timestamp=int(self.now*1000)+123
        self.live=dict(ticket=100,position_id=50,magic=0,type=1,reason=0,symbol='XAUUSD',
                       price=2000.1,sl=2006.5,tp=1998,volume=.11,time_ms=self.timestamp)
        self.entry=dict(ticket=91,position_id=50,order=100,magic=0,reason=0,type=1,entry=0,
                        volume=.11,symbol='XAUUSD',time_ms=self.timestamp,commission=-.2,
                        fee=-.1,profit=0,swap=0)
        self.exit=dict(self.entry,ticket=92,order=101,type=0,entry=1,profit=16,swap=-.4,
                       time_ms=self.timestamp+5000)
        self.saved_chain=self.chain.state()

    def observer(self,role='personal'):
        return Manual(self.bridge,self.key,role)

    def plan(self):
        self.observer().plan()
        self.now+=1
        self.rows=[self.live]
        self.deals=[self.entry]

    def linked(self):
        self.plan()
        return self.observer().link(100,50)

    def test_partial_ticket_change_restart_and_once(self):
        saved=self.linked()
        self.assertEqual(saved['actual_minus_plan'],dict(price='0.1',volume='0.01',sl='0.5',tp='-0.5',delay_ms=123))
        self.rows=[dict(self.live,volume=.06,ticket=222)]
        self.deals.append(dict(self.exit,volume=.05))
        result=self.observer().refresh()
        self.assertEqual(('partial',222,None),(result['status'],result['ticket'],result['net']))
        self.rows=[]
        self.assertEqual('review',self.observer().refresh()['status'])
        self.deals.append(dict(self.exit,ticket=93,order=102,volume=.06,profit=1,swap=0))
        fresh=Bridge(self.store.home.parent,self.bridge.settings.path,worker_factory=self.bridge.worker_factory)
        self.addCleanup(fresh.close)
        final=Manual(fresh,self.key,'personal').refresh()
        self.assertEqual('closed',final['status'])
        self.assertEqual('15.7',final['net'])
        count=len(self.calls)
        self.assertEqual(final,self.observer().refresh())
        self.assertEqual(count,len(self.calls))
        self.assertEqual(self.saved_chain,self.chain.state())
        self.assertEqual(self.pair,self.store.state('pair:'+self.key))
        for table in ('broker_jobs','broker_requests'):
            self.assertEqual(0,self.store.db.execute('SELECT count(*) FROM '+table).fetchone()[0])
        for ticket in (100,222):
            report=track(self.store.home,phase=1,number=1,account='S',ticket=ticket,timeline=True)
            self.assertEqual(1,report['total'],(ticket,final['ticket']))
            leg=report['pairs'][0]['legs'][1]
            self.assertIsNone(leg['net'])
            self.assertEqual('15.7',leg['manual']['net'])
            self.assertNotIn('binding',leg['manual'])
            self.assertIn('MANUAL closed',render(report))
            self.assertEqual(['planned','open','partial','review','closed'],
                             [item['event']['status'] for item in leg['manual']['timeline']])
        self.assertFalse(self.sent or self.closed)

    def test_discovery_filters_and_ambiguity(self):
        self.plan()
        self.rows.extend([dict(self.live,magic=123),dict(self.live,reason=3),dict(self.live,type=0),
                          dict(self.live,symbol='EURUSD'),dict(self.live,time_ms=1),
                          dict(self.live,time_ms=self.timestamp+90000)])
        self.assertEqual([self.live],self.observer().find()['candidates'])
        self.assertFalse(self.observer().find('.2')['candidates'])
        self.rows.append(dict(self.live,ticket=444,position_id=445))
        with self.assertRaises(TradeError):
            self.observer().link(100,50)
        self.rows=[self.live]
        for ticket,position in [(101,50),(100,51)]:
            with self.assertRaises(TradeError):
                self.observer().link(ticket,position)

    def test_duplicate_and_identity(self):
        self.linked()
        with self.assertRaises(TradeError):
            self.observer().link(100,50)
        self.bridge.config['accounts']['S']['server']='unrelated'
        with self.assertRaises(TradeError):
            self.observer()

    def test_no_adoption_of_ea_or_mixed_position(self):
        self.plan()
        for changed in (dict(self.entry,magic=1),dict(self.entry,reason=3),dict(self.entry,position_id=99),
                        dict(self.entry,volume=.5),dict(self.entry,type=0)):
            self.deals=[changed]
            with self.assertRaises(TradeError):
                self.observer().link(100,50)
        self.deals=[self.entry,self.entry]
        with self.assertRaises(TradeError):
            self.observer().link(100,50)

    def test_missing_or_inconsistent_history_never_closes(self):
        self.linked()
        self.rows=[]
        for deals in ([],[self.entry],[self.entry,self.exit,self.exit],[self.entry,dict(self.exit,entry=2)],
                      [self.entry,dict(self.exit,volume=.3)]):
            self.deals=deals
            state=self.observer().refresh()
            self.assertEqual(('review',None),(state['status'],state['net']))

    def test_protected_prop_separate(self):
        self.observer('prop').plan()
        self.rows=[dict(self.live,type=0)]
        self.deals=[dict(self.entry,type=0)]
        self.now+=1
        result=self.observer('prop').link(100,50)
        self.assertEqual('P',result['account_id'])
        self.assertIsNone(self.observer().saved)
        self.assertFalse(result['managed'])

    def test_unprotected_refused_and_expired_plan(self):
        self.bridge.config['accounts']['S']['dry_run']=False
        with self.assertRaises(TradeError):
            self.observer()
        self.now+=90
        with self.assertRaises(TradeError):
            self.observer('prop').plan()

    def test_cli_separate_process_style(self):
        args=['--home',str(self.store.home.parent),'--backend','mt5','--bridge-config',
              str(self.bridge.settings.path),'mt5']
        factory=self.bridge.worker_factory
        def invoke(action,*extra):
            with redirect_stdout(io.StringIO()) as out,patch('linux_mt5.bridge.client.Bridge',
                    side_effect=lambda *a:Bridge(*a,worker_factory=factory)):
                code=main(args+[action,'--role','personal','--pair-id',self.key,*extra])
            self.assertEqual(0,code,out.getvalue())
            return json.loads(out.getvalue())['data']
        self.assertEqual('planned',invoke('manual-plan')['status'])
        self.now+=1
        self.rows=[self.live]
        self.deals=[self.entry]
        self.assertEqual([self.live],invoke('manual-find')['candidates'])
        self.assertEqual('open',invoke('manual-link','--ticket','100','--position-id','50')['status'])
        self.rows=[]
        self.deals.append(self.exit)
        self.assertEqual('closed',invoke('manual-refresh')['status'])

    def test_worker_history_read_only(self):
        row=SimpleNamespace(**self.live,identifier=50,time_msc=self.timestamp,price_open=2000.1)
        deal=SimpleNamespace(**self.entry,time_msc=self.timestamp)
        mt=SimpleNamespace(positions_get=lambda:(row,),history_deals_get=lambda position:(deal,),
            terminal_info=lambda:SimpleNamespace(connected=True),
            account_info=lambda:SimpleNamespace(login=2,server='test',currency='USD'))
        data=worker.execute(mt,{'login':'2','server':'test'},'manual_history',
                            dict(position_id=50,symbol='XAUUSD',offset=0))
        self.assertEqual(self.entry,data['deals'][0])
        self.assertEqual(50,data['positions'][0]['position_id'])

    def test_position_cannot_be_bound_to_second_pair(self):
        other=dict(self.pair,request_id='second',chain=dict(self.pair['chain'],number=2))
        self.store.set_state('pair:second',other)
        second=Manual(self.bridge,'second','personal')
        second.plan()
        self.linked()
        with self.assertRaises(TradeError) as err:
            second.link(100,50)
        self.assertEqual('MANUAL_DUPLICATE',err.exception.code)

    def test_concurrent_observer_cannot_overwrite_closure(self):
        self.linked()
        stale=self.observer()
        self.deals.append(self.exit)
        self.rows=[]
        self.assertEqual('closed',self.observer().refresh()['status'])
        with self.assertRaises(TradeError):
            stale.refresh()
        self.assertEqual('closed',self.observer().saved['status'])

    def test_read_only_quote_does_not_need_algo_permission(self):
        mt=SimpleNamespace(terminal_info=lambda:SimpleNamespace(connected=True),
            account_info=lambda:SimpleNamespace(login=2,server='test',currency='USD',trade_allowed=False),
            symbol_info=lambda symbol:SimpleNamespace(trade_tick_size=.01,digits=2),
            ORDER_TYPE_BUY=0,ORDER_TYPE_SELL=1,
            order_calc_profit=lambda kind,symbol,volume,entry,exit:(entry-exit)*volume*100)
        with patch.object(worker,'quote',return_value=SimpleNamespace(bid=2000,ask=2000.1)):
            data=worker.execute(mt,{'login':'2','server':'test'},'manual_quote',
                dict(symbol='XAUUSD',side='SELL',volume=.1,bracket=dict(unit='cash',side='SELL',stop=60,take=15)))
        self.assertEqual((2000,2006,1998.5),(data['price'],data['sl'],data['tp']))
