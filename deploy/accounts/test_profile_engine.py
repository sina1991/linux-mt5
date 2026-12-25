"""Owner execution fencing, local runtime settlement and atomic publication."""
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import catalogue_v2 as v2
import profile_engine as engine
import profile_plan as plan
from profiles import AdminError
import test_catalogue_v2 as fixture
from linux_mt5.management.profile_run import ProfileRun
from linux_mt5.units.data import Store


class EngineTests(unittest.TestCase):
    def setUp(self):
        f=fixture.CatalogueTest()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.f=f;self.admin=f.admin
        self.now=datetime(2026,12,23,12,0,5,tzinfo=timezone.utc).timestamp()
        self.enterContext(patch('time.time',side_effect=lambda:self.now))
        self.admin.profile.return_value=dict(login='10',server='fixture',terminal='C:\\fixture\\terminal64.exe',enabled=True)
        self.accounts={}
        for side,amount in (('prop','6000.00'),('personal','10000.00')):
            record=f.call('create',currency='USD',opening_balance=amount,revision=v2.load()['revision'])
            n=f.add(login=record['Login'],server='mt5-linux',password='')
            self.accounts[side]=n
            f.slot('assign',n,side=side);f.slot('lock',side=side)
        self.action('chain-prepare')
        self.spec=dict(config=dict(schema_version='1.0',profile='five-pairs',day='2026-12-23',
                                   base_balance='6000',personal_base='10000',currency='USD',symbol='XAUUSD',
                                   prop=dict(volume='.8',minimum='.01',maximum='100',step='.01',stop_cash='120'),
                                   personal=dict(volume='.1',minimum='.01',maximum='100',step='.01')),
                       strategy='spike',armed_at=self.now-120,daily_pairs=2,news_utc=[],
                       news_valid_until=self.now+86400,risk_percent='2')

    def action(self,action,**kw):
        return self.f.call(action,profile='blue',revision=v2.load()['revision'],
                           profile_revision=plan.load(v2.load()['slots'])['revision'],**kw)

    def prepare(self):
        return engine.prepare(self.admin,v2.load(),'blue','prop',self.spec)

    def run_to_pass(self):
        state=self.prepare()
        ticket=state['active']['blue']['ticket']
        home=self.enterContext(tempfile.TemporaryDirectory())
        store=Store(Path(home));self.addCleanup(store.close)
        runtime=ProfileRun(store,ticket)
        def market(bid,ask):
            stamp=int(self.now//60)*60-60
            return dict(ok=True,source='persistent_worker_live',stale=False,terminal_ownership_verified=True,
                        market_identity=ticket['market_identity'],observed_unix=self.now,risk_percent='2',
                        quote=dict(symbol='XAUUSD',currency='USD',quote_asset='USD',bid=bid,ask=ask,
                                   tick_size=.01,contract_size=100,minimum=.01,maximum=100,step=.01,
                                   timestamp_verified=True,tick_utc=self.now),
                        entry_allowed=True,entry_expires=self.now+60,
                        bars=[dict(isOpen=False,open=2000,high=2005,low=1999,close=2004,
                                   openTime=datetime.fromtimestamp(stamp,timezone.utc).isoformat())])
        with runtime.chain.unit.lanes() as lanes:
            runtime.execution.update_market(market(2000,2000.01))
            self.assertEqual(runtime.chain.step(lanes,execute=True)['status'],'paired')
            self.now+=1
            runtime.execution.update_market(market(2006.51,2006.52))
            self.assertEqual(runtime.chain.step(lanes,execute=True)['status'],'passed')
        return state,runtime.proof()

    def test_pause_control_is_scoped_latched_and_rotated(self):
        import os
        import profile_runtime as runtime
        directory=Path(self.enterContext(tempfile.TemporaryDirectory()))/'control'
        for module in (engine,runtime):
            self.enterContext(patch.object(module,'CONTROL_DIRECTORY',directory))
            self.enterContext(patch.object(module,'CONTROL_OWNER',os.getuid()))
        def atomic(p,data,mode,*_):
            p.write_bytes(data);p.chmod(mode)
        self.admin.atomic.side_effect=atomic
        state=self.prepare()
        ticket=state['active']['blue']['ticket']
        with self.assertRaisesRegex(AdminError,'PROFILE_SESSION_NOT_RUNNING'):
            engine.request_pause(self.admin,state,'blue')
        marker=engine.open_control(self.admin,ticket)
        self.assertTrue(runtime.control_allows_entry('blue',marker))
        self.assertFalse(runtime.control_allows_entry('yellow',marker))
        self.assertEqual(engine.public()['runs']['blue']['session_intent'],'run')
        self.assertTrue(engine.request_pause(self.admin,state,'blue')['pause_requested'])
        self.assertTrue(engine.request_pause(self.admin,state,'blue')['pause_requested'])
        self.assertFalse(runtime.control_allows_entry('blue',marker))
        self.assertEqual(engine.public()['runs']['blue']['session_intent'],'pause')
        new=engine.open_control(self.admin,ticket)
        self.assertFalse(runtime.control_allows_entry('blue',marker))
        self.assertTrue(runtime.control_allows_entry('blue',new))
        engine.close_control('blue',marker)
        self.assertTrue(runtime.control_allows_entry('blue',new))
        engine.close_control('blue',new)
        self.assertFalse(runtime.control_allows_entry('blue',new))

    def test_supervisor_exit_stops_entry(self):
        import subprocess
        import sys
        import profile_runtime as runtime
        child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)'])
        watch=runtime.SupervisorWatch(child.pid)
        try:
            if watch.fd is not None:
                self.assertFalse(watch.stopped())
            child.terminate();child.wait(timeout=5)
            self.assertTrue(watch.stopped())
        finally:
            watch.close()
            if child.poll() is None:
                child.kill();child.wait()
        with patch.object(runtime.os,'pidfd_open',side_effect=OSError):
            watch=runtime.SupervisorWatch(12345)
            self.assertTrue(watch.stopped())

    def test_execution_fence_blocks_configuration_and_duplicate_start(self):
        state=self.prepare()
        self.assertEqual(engine.public()['active']['context']['accounts'],self.accounts)
        with self.assertRaisesRegex(AdminError,'PROFILE_EXECUTION_HELD'):
            self.action('phase-activate',phase=2)
        with self.assertRaisesRegex(AdminError,'PROFILE_EXECUTION_HELD'):
            self.action('chain-transfer',destination='yellow',phase=2)
        with self.assertRaisesRegex(AdminError,'PROFILE_EXECUTION_HELD'):
            self.action('chain-archive')
        with self.assertRaisesRegex(AdminError,'PROFILE_EXECUTION_HELD'):
            self.prepare()
        with self.assertRaises(AdminError):
            self.f.call('finish',result={})
        self.assertEqual(engine.load(),state)

    def test_runtime_proof_auto_advances_and_updates_balance(self):
        state,proof=self.run_to_pass()
        result=engine.record_result(self.admin,v2.load(),state,proof,'resume')
        self.assertTrue(result['execution_fence_released'])
        data=self.f.call('list')
        self.assertEqual(data['profile_plan']['profiles']['blue']['active_phase'],2)
        self.assertEqual(data['profile_plan']['chains'][proof['context']['chain_id']]['passed_phases'],[1])
        self.assertIsNone(data['execution']['active'])
        self.assertEqual(data['execution']['completed_runs'],1)
        record=next(a for a in data['accounts'] if a['number']==self.accounts['prop'])
        self.assertEqual(record['balance'],'6520.00')
        self.assertEqual(record['balance_source'],'local_closed_ledger')
        self.assertFalse(record['verified'])

    def test_publication_recovery_after_profile_write(self):
        state,proof=self.run_to_pass()
        state['active']['blue'].update(state='finalizing',result=proof)
        engine.persist(self.admin,state)
        # Simulate root supervisor crash after the phase file commits but
        # before the root execution fence is released.
        plan.advance_verified(self.admin,v2.load()['slots'],proof['settlement'],lambda e:e)
        result=engine.finish(self.admin,v2.load(),engine.load())
        self.assertTrue(result['execution_fence_released'])
        events=plan.load(v2.load()['slots'])['events']
        self.assertEqual(sum(e['kind']=='verified_pass' for e in events),1)

    def test_two_profiles_independent_and_legacy_serialization(self):
        blue=self.prepare()
        self.assertEqual(__import__('json').loads(engine.path().read_text())['schema_version'],1)
        for side,amount in (('prop','6000.00'),('personal','10000.00')):
            record=self.f.call('create',currency='USD',opening_balance=amount,revision=v2.load()['revision'])
            n=self.f.add(login=record['Login'],server='mt5-linux',password='')
            self.f.slot('assign',n,profile='yellow',side=side)
            self.f.slot('lock',profile='yellow',side=side)
        self.f.call('chain-prepare',profile='yellow',revision=v2.load()['revision'],
                    profile_revision=plan.load(v2.load()['slots'])['revision'])
        state=engine.prepare(self.admin,v2.load(),'yellow','prop',self.spec)
        self.assertEqual(set(engine.public()['runs']),{'blue','yellow'})
        self.assertEqual(__import__('json').loads(engine.path().read_text())['schema_version'],2)
        with self.assertRaisesRegex(AdminError,'PROFILE_SELECTION_REQUIRED'):
            engine.select_run(state)
        records=self.f.call('list')['accounts']
        self.assertEqual({a['balance_source'] for a in records},{'local_execution_held'})
        t=blue['active']['blue']['ticket']
        proof=dict(run_id=t['run_id'],context=t['context'],status='not_started',count=0,
                   balances={},fingerprint=None,settlement=None,trading_authorized=False,exposure_empty=True)
        engine.record_result(self.admin,v2.load(),state,proof,'finish','blue')
        self.assertEqual(set(engine.load()['active']),{'yellow'})
        self.assertEqual(__import__('json').loads(engine.path().read_text())['schema_version'],1)
        self.assertFalse(engine.protected('blue'))
        self.assertTrue(engine.protected('yellow'))

    def test_supervisor_per_profile_and_exclusive_maintenance(self):
        import fcntl
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp, patch.object(engine,'LOCK_DIRECTORY',Path(tmp)), \
                patch.object(engine.os,'fstat',return_value=SimpleNamespace(st_uid=0)):
            with engine.supervisor_lock('blue'):
                with self.assertRaisesRegex(AdminError,'PROFILE_SUPERVISOR_BUSY'):
                    with engine.supervisor_lock('blue'):
                        self.fail('Duplicate writer')
                with engine.supervisor_lock('yellow'):
                    with (Path(tmp)/'profile-supervisor.lock').open('a') as maintenance:
                        with self.assertRaises(BlockingIOError):
                            fcntl.flock(maintenance,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with (Path(tmp)/'profile-supervisor.lock').open('a') as maintenance:
                fcntl.flock(maintenance,fcntl.LOCK_EX|fcntl.LOCK_NB)
                with self.assertRaisesRegex(AdminError,'PROFILE_SUPERVISOR_BUSY'):
                    with engine.supervisor_lock('yellow'):
                        self.fail('Maintenance must exclude runtime')

    def test_external_route_stays_blocked(self):
        self.action('chain-archive')
        self.f.slot('unlock');self.f.slot('clear')
        n=self.f.add(login='314')
        self.f.slot('assign',n);self.f.slot('lock')
        self.action('chain-prepare')
        with self.assertRaisesRegex(AdminError,'BROKER_EXECUTION_NOT_AUTHORIZED'):
            self.prepare()
        self.assertEqual(engine.load()['active'],{})
        readiness=self.f.call('list')['execution']['readiness']['blue']
        self.assertEqual(readiness['route'],'mixed')
        self.assertIn('BROKER_EXECUTION_NOT_AUTHORIZED',readiness['blockers'])
        self.assertIn('BROKER_HOST_BINDING_REQUIRED',readiness['blockers'])
        self.assertTrue(readiness['bindings']['prop']['credential_present'])
        self.assertTrue(readiness['bindings']['prop']['identity_bound'])
        self.assertFalse(readiness['configuration_ready'])

    def test_completed_partial_run_cannot_reset_same_phase(self):
        state=self.prepare();t=state['active']['blue']['ticket']
        proof=dict(run_id=t['run_id'],context=t['context'],status='ended',count=1,
                   balances={self.accounts['prop']:'5880.00',self.accounts['personal']:'10015.00'},
                   fingerprint='a'*64,settlement=None,trading_authorized=False,exposure_empty=True)
        engine.record_result(self.admin,v2.load(),state,proof,'finish')
        with self.assertRaisesRegex(AdminError,'PROFILE_PHASE_ALREADY_EXECUTED'):
            self.prepare()
        self.assertEqual(plan.load(v2.load()['slots'])['profiles']['blue']['active_phase'],1)

    def test_wrong_result_and_explicit_empty_finish(self):
        state=self.prepare();t=state['active']['blue']['ticket']
        with self.assertRaisesRegex(AdminError,'PROFILE_RUNTIME_RESPONSE'):
            engine.record_result(self.admin,v2.load(),state,dict(run_id='other',trading_authorized=False),'finish')
        self.assertIn('blue',engine.load()['active'])
        proof=dict(run_id=t['run_id'],context=t['context'],status='not_started',count=0,
                   balances={},fingerprint=None,settlement=None,trading_authorized=False,exposure_empty=True)
        result=engine.record_result(self.admin,v2.load(),state,proof,'finish')
        self.assertTrue(result['execution_fence_released'])
        self.assertEqual(plan.load(v2.load()['slots'])['profiles']['blue']['active_phase'],1)


if __name__=='__main__':
    unittest.main()
