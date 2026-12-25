from decimal import Decimal
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from linux_mt5.bridge.client import Bridge
from linux_mt5.contracts import TradeError
from linux_mt5.units.chain import Chain
from test_phase_policy import config


class ChainTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026,12,23,12,0,5,tzinfo=timezone.utc).timestamp()
        self.enterContext(patch('time.time', side_effect=lambda:self.now))
        # Historical scenarios deliberately jump wall time; synthetic clock evidence.
        self.enterContext(patch('linux_mt5.bridge.time_manager.TimeManager.entry_guard',return_value={'fixture':'scenario clock'}))
        self.enterContext(patch('linux_mt5.bridge.time_manager.TimeManager.require_clock',return_value={'clock_health':'healthy'}))
        self.enterContext(patch.dict(os.environ, {'CHAIN_TEST':'fake'}))
        home = self.enterContext(tempfile.TemporaryDirectory())
        path = Path(home)/'client.json'
        path.write_text(json.dumps({'command':['fake'],'risk_percent':2,'accounts':{
            alias:dict(login=str(i+1),server='test',terminal='C:\\'+alias+'\\terminal64.exe',
                       password_env='CHAIN_TEST') for i,alias in enumerate(('P','S'))}}))
        self.balances = [6000,10000]
        self.closed = {}
        self.sent = []
        self.operations = []
        self.paper_pnl = -1
        self.bad_status = False
        outer = self

        class Worker:
            def __init__(self, command): pass
            def close(self): pass
            def call(self, request, timeout=25):
                terminal, identity, op, data = request
                i = int(identity['login'])-1
                outer.operations.append((i,op))
                if op == 'paper_mark':
                    return dict(state=op,entry=2000,price=1999,pnl=outer.paper_pnl)
                if op == 'bars_m1':
                    stamp = int(outer.now//60)*60-60
                    return dict(state=op,bars=[dict(isOpen=False,open=2000,high=2005,low=1999,close=2004,
                        openTime=datetime.fromtimestamp(stamp,timezone.utc).isoformat())])
                if op == 'probe':
                    return dict(connected=True,login=str(i+1),server='test',currency='USD',
                                balance=outer.balances[i],equity=outer.balances[i])
                if op == 'check':
                    return dict(state='ready',estimated_loss=data['bracket']['stop'])
                if op == 'open':
                    outer.sent.append((i,data))
                    if getattr(outer,'lost_ack',False):
                        raise TimeoutError
                    outer.closed.pop(i,None)
                    return dict(state='filled',ticket=100+i,position=10+i,order_id=20+i,
                                stop_price=100,target_price=200)
                if op == 'positions':
                    return dict(state=op,positions=[])
                if op == 'close':
                    outer.closed[i] = 15
                    outer.balances[i] += 15
                    return dict(state='closed',net=15)
                if op == 'status':
                    if outer.bad_status:
                        return {'failure':'NO_ACCOUNT'}
                    if i in outer.closed:
                        return dict(state='closed',net=outer.closed[i])
                    return dict(state='open',ticket=100+i)
                raise AssertionError(op)

        self.bridge = Bridge(home,path,worker_factory=Worker)
        self.addCleanup(self.bridge.close)
        self.spec = dict(phase=1,config=dict(config(),personal_base='10000',max_pairs=4),
                         prop='P',personal='S',strategy='spike',armed_at=self.now-120,
                         daily_pairs=2,news_utc=[],news_valid_until=self.now+86400)
        self.chain = Chain(self.bridge,self.spec)
        self.lanes = self.enterContext(self.chain.unit.lanes())

    def step(self):
        return self.chain.step(self.lanes,execute=True)

    def mixed(self, local_side):
        from linux_mt5.management.broker_profile_run import BrokerProfileRun
        from linux_mt5.units.data import Store
        local=Store(self.bridge.store.home.parent/'profile-local')
        self.addCleanup(local.close)
        roles=('prop','personal')
        broker=1-local_side
        a=('P','S')[broker]
        self.bridge.config['accounts'][a]['dry_run']=False
        numbers=['1','2']
        numbers[local_side]='local:123'
        ticket=dict(backend='mixed',mode='full_automatic',risk_percent='2',run_id='mixed',
                    context=dict(chain_id='plan',profile='blue',phase=1,accounts=dict(zip(roles,numbers))),
                    accounts={numbers[broker]:dict(alias=a,**self.chain.unit.identity(a)),
                              'local:123':dict(login='123',currency='USD',opening_balance=('6000','10000')[local_side])},
                    spec=dict(self.spec,prop=numbers[0],personal=numbers[1],config=dict(self.spec['config'],run_id='mixed')),
                    market_identity=self.chain.unit.identity(a))
        self.price=2000
        def feed():
            stamp=int(self.now//60)*60-60
            return dict(ok=True,source='persistent_worker_live',stale=False,terminal_ownership_verified=True,
                        market_identity=ticket['market_identity'],observed_unix=self.now,risk_percent='2',
                        quote=dict(symbol='XAUUSD',currency='USD',quote_asset='USD',bid=self.price,ask=self.price+.01,
                                   tick_size=.01,contract_size=100,minimum=.01,maximum=100,step=.01,
                                   timestamp_verified=True,tick_utc=self.now),
                        entry_allowed=True,entry_expires=self.now+60,
                        bars=[dict(isOpen=False,open=2000,high=2005,low=1999,close=2004,
                                   openTime=datetime.fromtimestamp(stamp,timezone.utc).isoformat())])
        def exposures(aliases):
            self.assertEqual(aliases,(a,))
            return [dict(ok=True,stale=False,source='persistent_worker_live',terminal_ownership_verified=True,
                         observed_unix=self.now,identity=dict(self.chain.unit.identity(a),connected=True,
                         verified=True,dry_run=False,currency='USD',balance=self.balances[broker],
                         equity=self.balances[broker]),exposure=dict(positions=0,orders=0))]
        return lambda:BrokerProfileRun(self.bridge,ticket,entry_authorized=lambda:True,exposures=exposures,
                                       local_store=local,feed=feed),local

    def mixed_pass(self,side):
        import hashlib
        from linux_mt5.units.data import encode
        from linux_mt5.management.broker_profile_run import publication
        create,cash=self.mixed(side)
        run=create()
        self.assertFalse(run.session(action='start',cycles=1)['exposure_empty'])
        self.assertEqual(len(self.sent),1)
        self.assertTrue(cash.state('local-account:local:123')['open_request'])
        self.now+=1
        self.price=2006.51
        self.closed.update({0:480,1:-65})
        self.balances[:]=[6480,9935]
        result=create().session(action='recover',cycles=1)
        self.assertEqual(result['status'],'passed')
        self.assertEqual(len(self.sent),1)
        self.assertEqual(cash.state('mixed-owner:local:123'),'mixed')
        ack=hashlib.sha256(encode(result).encode()).hexdigest()
        with patch('linux_mt5.units.mixed_execution.release_cash',side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                publication(run.store,run.ticket,ack,local_store=cash)
        self.assertEqual(cash.state('mixed-owner:local:123'),'mixed')
        self.assertEqual(publication(run.store,run.ticket,local_store=cash),result)
        for _ in range(2):
            self.assertTrue(publication(run.store,run.ticket,ack,local_store=cash)['ok'])
        self.assertIsNone(cash.state('mixed-owner:local:123'))
        self.assertEqual(cash.state('local-account:local:123')['balance'],result['balances']['local:123'])

    def test_internal_prop_broker_personal(self):
        self.mixed_pass(0)

    def test_broker_prop_internal_personal(self):
        self.mixed_pass(1)

    def failed_mixed(self, fault):
        from linux_mt5.units import emergency
        from linux_mt5.units.tracking import track
        create,cash=self.mixed(1)
        outer=self
        class FaultWorker(self.bridge.worker_factory):
            def call(self,request,timeout=25):
                op=request[2]
                if op=='open':
                    outer.sent.append(request[3])
                    if fault=='reject':
                        return dict(state='rejected',code=10006,deal=0,order_id=0,volume=0)
                    return dict(state='partial',deal=4,order_id=7,volume=0.05,stop_price=100,target_price=200)
                if op=='recover_acknowledged':
                    return dict(state='open',ticket=100,position=10,evidence='exact_entry_deal',
                                deal=4,order_id=7,volume=0.05,stop_price=100,target_price=200)
                result=super().call(request,timeout)
                if op=='status' and result['state']=='closed':
                    result['closed_at']=123456
                return result
        self.bridge.worker_factory=FaultWorker
        run=create()
        self.assertFalse(run.session(action='start',cycles=1)['exposure_empty'])
        pair=run.chain.unit.status(run.chain.state()['pending'])
        self.assertEqual(pair['close_reason'],'peer_rejected' if fault=='reject' else 'partial_fill')
        self.assertTrue(pair['observed'][1]['closed'])
        self.assertFalse(create().session(action='recover',cycles=1)['exposure_empty'])
        with self.assertRaises(TradeError):
            create().resolve_failed()
        emergency.change(run.store,'halt','review')
        result=create().resolve_failed()
        self.assertEqual(result['status'],'ended')
        self.assertIsNone(result['settlement'])
        self.assertEqual(len(self.sent),1)
        self.assertEqual(result['balances']['local:123'],cash.state('local-account:local:123')['balance'])
        report=track(run.store.home,run_id='mixed')
        self.assertEqual(report['pairs'][0]['resolution']['status'],'archived')
        self.assertEqual(report['pairs'][0]['legs'][1]['mode'],'local')

    def test_mixed_account_cannot_be_taken_or_cleared_on_bad_ack(self):
        from linux_mt5.units.local_execution import LocalExecution
        from linux_mt5.management.broker_profile_run import publication
        create,cash=self.mixed(0)
        run=create()
        accounts={'local:123':run.ticket['accounts']['local:123'],
                  'local:456':dict(login='456',currency='USD',opening_balance='10000')}
        other=LocalExecution(cash,accounts,run.ticket['market_identity'],'2')
        with self.assertRaisesRegex(TradeError,'held by another'):
            other.idle('local:123')
        result=run.session(action='stop')
        self.assertEqual(result['status'],'ended')
        with self.assertRaises(TradeError):
            publication(run.store,run.ticket,'bad',local_store=cash)
        self.assertTrue(run.store.state('profile-broker-owner:S'))
        self.assertTrue(cash.state('mixed-owner:local:123'))

    def test_mixed_local_rejection_closes_only_broker(self):
        create,cash=self.mixed(0)
        run=create()
        original=run.mixed.local.entry
        def fail_entry(order,pair_id,preview,fault):
            if preview:
                return original(order,pair_id,preview,fault)
            raise InterruptedError()
        run.mixed.local.entry=fail_entry
        run.session(action='start',cycles=1)
        pair=run.chain.unit.status(run.chain.state()['pending'])
        self.assertEqual(pair['close_reason'],'peer_rejected')
        self.assertTrue(pair['observed'][1]['closed'])
        self.assertEqual(self.operations.count((1,'close')),1)
        self.assertFalse(create().session(action='recover',cycles=1)['exposure_empty'])
        self.assertEqual(self.operations.count((1,'close')),1)
        self.assertEqual(len(self.sent),1)

    def test_partial_fill_compensated_without_topup(self):
        self.failed_mixed('partial')

    def test_broker_rejection_compensates_internal(self):
        self.failed_mixed('reject')

    def test_mixed_timeout_does_not_infer_rejection(self):
        from linux_mt5.units import recovery
        create,cash=self.mixed(0)
        self.lost_ack=True
        run=create()
        run.session(action='start',cycles=1)
        self.assertIsNotNone(cash.state('local-account:local:123')['open_request'])
        with patch.object(recovery,'elapsed',return_value=31):
            self.assertFalse(create().session(action='recover',cycles=1)['exposure_empty'])
        self.assertIsNone(cash.state('local-account:local:123')['open_request'])
        self.assertTrue(cash.state('mixed-owner:local:123'))
        self.assertEqual(len(self.sent),1)
        with self.assertRaises(TradeError):
            create().resolve_failed()

    def broker_fixture(self):
        from linux_mt5.management.broker_profile_run import BrokerProfileRun
        for entry in self.bridge.config['accounts'].values():
            entry['dry_run']=False
        ticket=dict(backend='broker',mode='full_automatic',risk_percent='2',run_id='session',
                    context=dict(chain_id='plan',profile='blue',phase=1,accounts=dict(prop='1',personal='2')),
                    accounts={str(i+1):dict(alias=a,**self.chain.unit.identity(a))
                              for i,a in enumerate(('P','S'))},
                    spec=dict(self.spec,prop='1',personal='2',config=dict(self.spec['config'],run_id='session')))
        def exposures(aliases):
            return [dict(ok=True,stale=False,source='persistent_worker_live',
                         terminal_ownership_verified=True,observed_unix=self.now,
                         identity=dict(self.chain.unit.identity(a),connected=True,verified=True,
                                       dry_run=False,currency='USD',balance=self.balances[i],
                                       equity=self.balances[i]),exposure=dict(positions=0,orders=0))
                    for i,a in enumerate(aliases)]
        return BrokerProfileRun(self.bridge,ticket,entry_authorized=lambda:True,exposures=exposures)

    def test_broker_session_recover_outbox_and_replay(self):
        import hashlib
        from linux_mt5.management.broker_profile_run import publication
        from linux_mt5.units.data import encode
        run=self.broker_fixture()
        self.assertEqual(run.session(stopping=lambda:True)['status'],'active')
        self.assertFalse(run.session(action='start',cycles=1)['exposure_empty'])
        self.assertEqual(len(self.sent),2)
        self.bad_status=True
        self.assertFalse(self.broker_fixture().session(action='recover',cycles=1)['exposure_empty'])
        self.assertEqual(len(self.sent),2)
        self.bad_status=False
        self.closed.update({0:480,1:-65})
        self.balances[:]=[6480,9935]
        result=self.broker_fixture().session(action='recover',cycles=1)
        self.assertEqual(result['status'],'passed')
        self.assertEqual(publication(run.store,run.ticket),result)
        with self.assertRaises(TradeError):
            self.broker_fixture()
        with self.assertRaises(TradeError):
            publication(run.store,run.ticket,'wrong')
        self.assertTrue(run.store.state('profile-broker-owner:P'))
        digest=hashlib.sha256(encode(result).encode()).hexdigest()
        for _ in range(2):
            self.assertEqual(publication(run.store,run.ticket,digest)['ack'],digest)
        self.assertIsNone(run.store.state('profile-broker-owner:S'))
        self.assertEqual(len(self.sent),2)

    def test_broker_lost_ack_never_reenters_on_resume(self):
        self.lost_ack=True
        run=self.broker_fixture()
        self.assertFalse(run.session(action='start',cycles=1)['exposure_empty'])
        self.assertEqual(len(self.sent),2)
        for action in ('resume','recover','stop'):
            self.now+=5
            result=self.broker_fixture().session(action=action,cycles=1)
            self.assertFalse(result['exposure_empty'])
            self.assertEqual(len(self.sent),2)
            self.assertTrue(run.store.state('profile-broker-owner:P'))

    def test_stop_does_not_enter_or_publish_a_pass(self):
        run=self.broker_fixture()
        result=run.session(action='stop')
        self.assertEqual(result['status'],'ended')
        self.assertIsNone(result['settlement'])
        self.assertTrue(run.store.state('profile-broker-owner:P'))
        self.assertFalse(self.sent)

    def test_pinned_broker_profile_ownership_and_settlement(self):
        from linux_mt5.management.broker_profile_run import BrokerProfileRun
        from linux_mt5.units.reservations import check_reservation
        from linux_mt5.ops.deployment_policy import read_ledger
        from linux_mt5.bridge.accounts import BrokerAccounts
        for entry in self.bridge.config['accounts'].values():
            entry['dry_run'] = False
        # The fixture's original on-disk settings have the same false default.
        accounts = {str(i+1):dict(alias=a,**self.chain.unit.identity(a))
                    for i,a in enumerate(('P','S'))}
        ticket = dict(backend='broker',mode='full_automatic',risk_percent='2',run_id='broker-profile-fixture',
                      context=dict(chain_id='profile-chain',profile='blue',phase=1,
                                   accounts=dict(prop='1',personal='2')),
                      accounts=accounts,spec=dict(self.spec,prop='1',personal='2',
                          config=dict(self.spec['config'],run_id='broker-profile-fixture')))
        permitted = [False]
        def exposure(aliases):
            return [dict(ok=True,stale=False,source='persistent_worker_live',
                         terminal_ownership_verified=True,observed_unix=self.now,
                         identity=dict(self.chain.unit.identity(a),connected=True,verified=True,
                                       dry_run=False,currency='USD',balance=self.balances[i],
                                       equity=self.balances[i]),exposure=dict(positions=0,orders=0))
                    for i,a in enumerate(aliases)]
        def runner():
            return BrokerProfileRun(self.bridge,ticket,entry_authorized=lambda:permitted[0],exposures=exposure)
        with self.assertRaisesRegex(TradeError,'not authorized'):
            runner()
        permitted[0] = True
        run = runner()
        for alias in ('P','S'):
            with self.assertRaisesRegex(TradeError,'held by a pinned'):
                check_reservation(self.bridge.store,alias,None)
        with self.assertRaisesRegex(ValueError,'PROFILE_BROKER_RESERVED'):
            read_ledger(self.bridge.store.home/'simulator.sqlite')
        with self.assertRaises(TradeError):
            BrokerAccounts(self.bridge).dry_run('P','on')
        with self.assertRaisesRegex(TradeError,'Pinned profile requires reserved executor job'):
            self.bridge.request('P','open',{'symbol':'XAUUSD'},request_id='direct-test')
        altered = dict(ticket, spec=dict(ticket['spec'],daily_pairs=1))
        with self.assertRaisesRegex(TradeError,'ownership missing or changed'):
            BrokerProfileRun(self.bridge,altered,entry_authorized=lambda:True,exposures=exposure)
        permitted[0] = False
        self.assertEqual(run.step(self.lanes)['reason'],'ENTRY_NOT_AUTHORIZED')
        self.assertEqual(self.sent,[])
        permitted[0] = True
        self.assertEqual(run.step(self.lanes)['status'],'paired')
        permitted[0] = False
        self.closed.update({0:480,1:-65})
        self.balances[:]=[6480,9935]
        run = runner()
        self.assertEqual(run.step(self.lanes)['status'],'passed')
        self.assertEqual(len(self.sent),2)
        receipt = run.proof()
        self.assertEqual(receipt['status'],'passed')
        self.assertEqual(receipt['accounts'],ticket['context']['accounts'])
        self.assertEqual(run.proof(),receipt)
        original = run.exposures
        run.exposures = lambda aliases:[dict(e,observed_unix=self.now-6) for e in original(aliases)]
        with self.assertRaisesRegex(TradeError,'Fresh empty owned'):
            run.proof()
        run.exposures = original
        with self.assertRaises(TradeError):
            check_reservation(self.bridge.store,'P',None)
        with self.assertRaisesRegex(TradeError,'Exact durable acknowledgment'):
            run.publish(lambda proof:None)
        with self.assertRaises(TradeError):
            check_reservation(self.bridge.store,'P',None)
        self.assertEqual(run.publish(lambda proof:proof['settlement_id']),receipt)
        check_reservation(self.bridge.store,'P',None)
        check_reservation(self.bridge.store,'S',None)
        with self.assertRaises(TradeError):
            runner()

    def test_slippage_recovery_and_next_target(self):
        self.assertEqual(self.chain.step(self.lanes)['status'],'validated')
        self.assertFalse(self.sent)
        self.assertEqual(self.step()['status'],'paired')
        self.closed[0] = -125
        self.balances[0] -= 125
        self.chain = Chain(self.bridge,self.spec)
        state = self.step()
        self.assertEqual((state['count'],state['phase_pnl'],state['personal_balance']),(1,'-125.00','10015.00'))
        self.assertEqual(self.step()['status'],'hold')
        self.now += 60
        self.assertEqual(self.step()['status'],'paired')
        self.assertEqual([x['bracket']['take'] for i,x in self.sent if i==0],[480,605])
        self.closed[0] = -100
        self.balances[0] -= 100
        self.assertEqual(self.step()['count'],2)
        self.now += 60
        self.assertEqual(self.step()['status'],'day_limit')
        self.assertEqual(len(self.sent),4)

    def test_unverified_status_never_paired(self):
        self.bad_status = True
        self.assertEqual(self.step()['status'],'review')
        self.assertEqual(self.step()['status'],'review')
        self.assertEqual(len(self.sent),2)

    def test_freeze(self):
        self.step()
        self.closed[0] = 480
        self.balances[0] += 480
        self.assertEqual(self.step()['status'],'passed')
        self.now += 60
        self.assertEqual(self.step()['status'],'passed')
        self.assertEqual(len(self.sent),2)

    def test_mismatch_blocks_settlement(self):
        self.step()
        self.closed[0] = -125
        with self.assertRaises(TradeError):
            self.step()
        self.assertTrue(self.chain.state()['pending'])
        self.assertEqual(self.chain.state()['count'],0)

    def test_news_and_expired_calendar(self):
        self.spec['news_utc'] = [self.now+3500]
        self.assertEqual(self.step()['status'],'hold')
        self.spec['news_utc'] = []
        self.spec['news_valid_until'] = self.now-1
        self.assertEqual(self.step()['status'],'hold')
        self.assertFalse(self.sent)

    def test_phase_two_and_three_targets(self):
        for phase, target in [(2,300),(3,360)]:
            spec = dict(self.spec, phase=phase, config=dict(config(phase,run_id='phase'+str(phase)),personal_base='10000'))
            chain = Chain(self.bridge,spec)
            state = chain.step(self.lanes,execute=True)
            self.assertEqual(state['status'],'paired')
            self.assertEqual(Decimal(state['payload']['orders'][0]['tp']),target)
            self.closed.update({0:0,1:0})
            self.assertEqual(chain.step(self.lanes,execute=True)['count'],1)

    def test_calendar_close_both_legs(self):
        self.step()
        self.spec['news_utc'] = [self.now+590]
        self.assertEqual(self.step()['count'],1)
        self.assertEqual(set(self.closed),{0,1})

    def test_changed_account_mapping_blocks_replay(self):
        self.step()
        self.spec.update(prop='S',personal='P')
        with self.assertRaises(TradeError):
            Chain(self.bridge,self.spec).step(self.lanes,execute=True)
        self.assertEqual(len(self.sent),2)

    def test_track_pair_number_legs_and_settlement(self):
        from linux_mt5.units.tracking import track
        pair = self.step()
        report = track(self.bridge.store.home,phase=1,number=1,account='P',ticket='100',timeline=True)
        self.assertEqual(report['total'],1)
        self.assertEqual(report['runs'][0]['pending'],pair['request_id'])
        item = report['pairs'][0]
        self.assertEqual(item['timeline'][0]['event']['status'],'opening')
        self.assertEqual(item['timeline'][-1]['event']['status'],'paired')
        self.assertEqual(item['legs'][1]['ticket'],101)
        self.assertEqual(track(self.bridge.store.home,account='S',ticket='100')['total'],0)
        self.assertEqual(track(self.bridge.store.home,phase=2)['total'],0)
        self.closed[0] = -125
        self.balances[0] -= 125
        self.step()
        report = track(self.bridge.store.home,run_id='run-001',pair_id=pair['request_id'],status='completed')
        self.assertEqual(report['pairs'][0]['settlement']['remaining_target'],'605.00')
        self.assertEqual(report['pairs'][0]['legs'][0]['net'],-125)
        self.assertEqual(report['runs'][0]['count'],1)
        self.assertEqual(len(self.sent),2)

    def switch(self, prop, personal):
        with self.bridge.settings.edit() as data:
            data['accounts']['P']['dry_run']=prop
            data['accounts']['S']['dry_run']=personal
        self.bridge.config=self.bridge.settings.data
        self.chain=Chain(self.bridge,self.spec,account_modes=True)

    def test_broker_prop_display_personal(self):
        self.switch(False,True)
        self.assertEqual(self.chain.step(self.lanes)['status'],'validated')
        self.assertFalse(self.sent)
        result = self.step()
        self.assertEqual(result['status'],'prop_open')
        self.assertEqual(result['observed'][1]['plan']['side'],'sell')
        self.assertEqual(result['observed'][1]['status'],'display_only')
        self.assertEqual([i for i,_ in self.sent],[0])
        self.closed[0] = -125
        self.balances[0] -= 125
        self.balances[1] += 19
        result = self.step()
        self.assertEqual(result['personal_notice']['action'],'manual_exit_if_open')
        self.assertEqual(result['phase_pnl'],'-125.00')
        self.now += 60
        self.assertEqual(self.step()['status'],'prop_open')
        self.assertEqual(self.sent[-1][1]['bracket']['take'],605)
        self.assertFalse(any(i==1 for i,op in self.operations))

    def test_paper_prop_broker_personal(self):
        self.switch(True,False)
        self.assertEqual(self.step()['status'],'personal_open')
        self.assertEqual([i for i,_ in self.sent],[1])
        self.chain=Chain(self.bridge,self.spec,account_modes=True)
        self.paper_pnl = -125
        result=self.step()
        self.assertTrue(result['prop_simulated'])
        self.assertEqual(result['phase_pnl'],'-125.00')
        self.assertEqual(result['personal_balance'],'10015.00')
        self.assertEqual(self.closed,{1:15})
        self.assertFalse(any(i==0 and op in ('open','close','check') for i,op in self.operations))

    def test_both_protected_no_mutation(self):
        self.switch(True,True)
        self.assertEqual(self.step()['status'],'paper_open')
        self.paper_pnl = 481
        state=self.step()
        self.assertEqual(state['status'],'passed')
        self.assertTrue(state['prop_simulated'])
        self.assertFalse(self.sent)
        self.assertFalse(self.closed)
        self.assertFalse(any(op in ('open','close','check') for i,op in self.operations))
        self.assertEqual(self.bridge.store.db.execute('SELECT count(*) FROM broker_jobs').fetchone()[0],0)

    def test_both_enabled(self):
        self.switch(False,False)
        self.assertEqual(self.step()['status'],'paired')
        self.assertEqual(sorted(i for i,_ in self.sent),[0,1])

    def test_mode_cannot_change_mid_chain(self):
        self.switch(True,True)
        self.step()
        with self.assertRaises(TradeError):
            Chain(self.bridge,self.spec).step(self.lanes,execute=True)
        self.assertFalse(self.sent)

    def test_paper_tracking_keeps_real_net_empty(self):
        from linux_mt5.units.tracking import track, render
        self.switch(True,True)
        self.step()
        self.paper_pnl=-125
        self.step()
        report=track(self.bridge.store.home)
        prop, personal=report['pairs'][0]['legs']
        self.assertEqual(prop['paper_net'],-125)
        self.assertIsNone(prop['net'])
        self.assertEqual(personal['mode'],'display')
        self.assertIn('SIMULATED PROP',render(report))
