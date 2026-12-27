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

    def background_fixture(self,prepare=True):
        import os
        from contextlib import nullcontext
        directory=Path(self.enterContext(tempfile.TemporaryDirectory()))/'control'
        self.enterContext(patch.object(engine,'CONTROL_DIRECTORY',directory))
        self.enterContext(patch.object(engine,'CONTROL_OWNER',os.getuid()))
        self.enterContext(patch.object(engine,'supervisor_lock',side_effect=lambda _:nullcontext()))
        self.enterContext(patch.object(engine,'deployment_idle'))
        self.admin.config_lock.side_effect=nullcontext
        def atomic(p,data,mode,*_):
            p.write_bytes(data);p.chmod(mode)
        self.admin.atomic.side_effect=atomic
        return self.prepare()['active']['blue']['ticket'] if prepare else None

    def test_background_start_pins_config_without_running_inline(self):
        import io,json
        from types import SimpleNamespace
        self.background_fixture(prepare=False)
        args=SimpleNamespace(engine_action='background-start',profile='blue',market_role='prop',cycles=1)
        with patch('sys.stdin',SimpleNamespace(buffer=io.BytesIO(json.dumps(self.spec).encode()))), \
                patch.object(engine,'submit_background',return_value={'launch_requested':True}) as submit, \
                patch.object(engine,'launch') as launch:
            result=engine.run(args,self.admin)
        self.assertTrue(result['launch_requested'])
        launch.assert_not_called()
        ticket=engine.load()['active']['blue']['ticket']
        self.assertEqual(ticket['market_role'],'prop')
        self.assertEqual(ticket['context']['accounts'],self.accounts)
        self.assertEqual(submit.call_args.args[2]['run_id'],ticket['run_id'])
        self.assertEqual(submit.call_args.args[2]['launch'],'queued')

    def test_web_launch_requires_root_grant_and_single_revision(self):
        from types import SimpleNamespace
        self.background_fixture(prepare=False)
        ticket=engine.prepare(self.admin,v2.load(),'blue','prop',self.spec,web_control=True)['active']['blue']['ticket']
        run=engine.public()['runs']['blue'];revision=run['web_launch_revision']
        request=dict(action='engine-launch',revision=v2.load()['revision'],profile='blue',
                     run_id=ticket['run_id'],launch_revision=revision)
        with patch.object(engine,'submit_background',return_value={'launch_requested':True}) as submit:
            self.assertTrue(engine.web_launch(request,self.admin)['launch_requested'])
            self.assertIsNone(engine.public()['runs']['blue']['web_launch_revision'])
            with self.assertRaisesRegex(AdminError,'PROFILE_WEB_LAUNCH_NOT_ARMED'):
                engine.web_launch(request,self.admin)
            self.assertEqual(submit.call_count,1)
        marker=engine.read_control('blue',ticket['run_id'])
        proof=dict(run_id=ticket['run_id'],context=ticket['context'],status='active',count=0,
                   balances={self.accounts['prop']:'6000.00',self.accounts['personal']:'10000.00'},
                   fingerprint='a'*64,settlement=None,trading_authorized=False,exposure_empty=True)
        args=SimpleNamespace(engine_action='service-run',profile='blue',cycles=1,
                             run_id=ticket['run_id'],token=marker['token'])
        with patch.object(engine,'launch',return_value=proof):
            engine.run(args,self.admin)
        new=engine.public()['runs']['blue']['web_launch_revision']
        self.assertNotEqual(revision,new)
        with self.assertRaisesRegex(AdminError,'PROFILE_WEB_LAUNCH_NOT_ARMED'):
            engine.web_launch(request,self.admin)
        request['launch_revision']=new
        with patch.object(engine,'submit_background',side_effect=AdminError('PROFILE_BACKGROUND_SUBMIT_FAILED')):
            with self.assertRaisesRegex(AdminError,'PROFILE_BACKGROUND_SUBMIT_FAILED'):
                engine.web_launch(request,self.admin)
        self.assertIsNone(engine.public()['runs']['blue']['web_launch_revision'])
        self.assertIsNone(engine.read_control('blue',ticket['run_id']))
        self.assertTrue(engine.protected('blue'))

    def test_web_launch_never_arms_unapproved_ticket(self):
        ticket=self.background_fixture()
        request=dict(action='engine-launch',revision=v2.load()['revision'],profile='blue',
                     run_id=ticket['run_id'],launch_revision='invented')
        with patch.object(engine,'submit_background') as submit:
            with self.assertRaisesRegex(AdminError,'PROFILE_WEB_LAUNCH_NOT_ARMED'):
                engine.web_launch(request,self.admin)
            submit.assert_not_called()

    def test_background_single_claim_and_dashboard_pause(self):
        from types import SimpleNamespace
        ticket=self.background_fixture()
        args=SimpleNamespace(engine_action='background-resume',profile='blue',cycles=0)
        self.admin.SAFE_ENV={}
        with patch.object(engine.subprocess,'run',return_value=SimpleNamespace(returncode=0)) as run:
            result=engine.run(args,self.admin)
        self.assertTrue(result['launch_requested'])
        self.assertFalse(result['trading_authorized'])
        command=run.call_args.args[0]
        self.assertIn('--unit=linux-mt5-profile-run-blue.service',command)
        self.assertIn('--property=Restart=no',command)
        self.assertIn('service-run',command)
        marker=engine.read_control('blue',ticket['run_id'])
        self.assertEqual(marker['launch'],'queued')
        revision=engine.public()['runs']['blue']['session_revision']
        with self.assertRaisesRegex(AdminError,'PROFILE_SESSION_CHANGED_REFRESH'):
            self.f.call('engine-pause',revision=v2.load()['revision'],profile='blue',
                        run_id=ticket['run_id'],session_revision='wrong')
        self.f.call('engine-pause',revision=v2.load()['revision'],profile='blue',
                    run_id=ticket['run_id'],session_revision=revision)
        child=SimpleNamespace(engine_action='service-run',profile='blue',cycles=0,
                              run_id=ticket['run_id'],token=marker['token'])
        # Paused queued service can reconcile but cannot enter. One claim
        # only, even after an interrupted supervisor without cleanup.
        claimed=engine.service_marker(self.admin,'blue',ticket,child)
        self.assertEqual(claimed['intent'],'pause')
        self.assertEqual(claimed['launch'],'claimed')
        with self.assertRaisesRegex(AdminError,'PROFILE_SESSION_CHANGED_REFRESH'):
            engine.service_marker(self.admin,'blue',ticket,child)
        replacement=engine.open_control(self.admin,ticket,background=True)
        with self.assertRaisesRegex(AdminError,'PROFILE_SESSION_CHANGED_REFRESH'):
            self.f.call('engine-pause',revision=v2.load()['revision'],profile='blue',
                        run_id=ticket['run_id'],session_revision=revision)
        self.assertEqual(engine.read_control('blue',ticket['run_id']),replacement)

    def test_background_failed_submit_retains_fence_and_revokes_marker(self):
        from types import SimpleNamespace
        ticket=self.background_fixture()
        args=SimpleNamespace(engine_action='background-resume',profile='blue',cycles=0)
        self.admin.SAFE_ENV={}
        with patch.object(engine.subprocess,'run',return_value=SimpleNamespace(returncode=1)):
            with self.assertRaisesRegex(AdminError,'PROFILE_BACKGROUND_SUBMIT_FAILED'):
                engine.run(args,self.admin)
        self.assertIsNone(engine.read_control('blue',ticket['run_id']))
        self.assertTrue(engine.protected('blue'))

    def test_background_worker_consumes_and_publishes(self):
        from types import SimpleNamespace
        ticket=self.background_fixture()
        marker=engine.open_control(self.admin,ticket,background=True)
        args=SimpleNamespace(engine_action='service-run',profile='blue',cycles=1,
                             run_id=ticket['run_id'],token=marker['token'])
        proof=dict(run_id=ticket['run_id'],context=ticket['context'],status='active',count=0,
                   balances={self.accounts['prop']:'6000.00',self.accounts['personal']:'10000.00'},
                   fingerprint='a'*64,settlement=None,trading_authorized=False,exposure_empty=True)
        with patch.object(engine,'launch',return_value=proof) as launch:
            result=engine.run(args,self.admin)
        self.assertEqual(launch.call_args.args[-1]['launch'],'claimed')
        self.assertFalse(result['execution_fence_released'])
        self.assertIsNone(engine.read_control('blue',ticket['run_id']))
        self.assertTrue(engine.protected('blue'))
        with self.assertRaisesRegex(AdminError,'PROFILE_SESSION_CHANGED_REFRESH'):
            engine.run(args,self.admin)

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

    def test_credential_runtime_to_core_with_fixture_workers(self):
        import sys
        from contextlib import nullcontext
        from unittest.mock import patch
        self.enterContext(patch.object(sys,'path',[str(Path(__file__).resolve().parents[2]/'tests'),*sys.path]))
        import test_chain
        import profile_runtime as runtime
        import profiles
        import credential_run
        from linux_mt5.bridge.client import Bridge
        scenario=test_chain.ChainTests()
        scenario.setUp()
        self.addCleanup(scenario.doCleanups)
        bridge=scenario.bridge
        ticket=dict(backend='broker',mode='full_automatic',risk_percent='2',run_id='session',
                    context=dict(chain_id='plan',profile='blue',phase=1,accounts=dict(prop='1',personal='2')),
                    accounts={},spec=dict(scenario.spec,prop='1',personal='2',
                    config=dict(scenario.spec['config'],run_id='session')))
        hosts={}
        for i,(role,alias) in enumerate(zip(('prop','personal'),('P','S'))):
            host=dict(alias=alias,role=role,**scenario.chain.unit.identity(alias))
            ticket['accounts'][str(i+1)]=host
            hosts[role]=dict(host,password_env='CHAIN_TEST',book_id=str(i+1))
        def observe(role,action):
            self.assertEqual(action,'exposure')
            i=0 if role=='prop' else 1
            return dict(master_permission_observed=True,profile=hosts[role],ok=True,stale=False,
                        source='persistent_worker_live',terminal_ownership_verified=True,
                        observed_unix=scenario.now,identity=dict(hosts[role],trade_mode=2,
                        connected=True,verified=True,dry_run=True,currency='USD',
                        balance=scenario.balances[i],equity=scenario.balances[i]),exposure=dict(positions=0,orders=0))
        class FixtureBridge(Bridge):
            def __init__(self,home,config,**kwargs):
                super().__init__(home,config,worker_factory=bridge.worker_factory)
                for entry in self.config['accounts'].values():
                    entry['dry_run']=True
        self.enterContext(patch('linux_mt5.bridge.client.Bridge',FixtureBridge))
        self.enterContext(patch('linux_mt5.bridge.startup.managed_attachment',side_effect=lambda *_:nullcontext({'pid':1})))
        self.enterContext(patch.object(runtime,'STATE',bridge.store.home.parent))
        self.enterContext(patch.object(runtime,'rpc',side_effect=observe))
        self.enterContext(patch.object(profiles,'BRIDGE',bridge.settings.path))
        self.enterContext(patch.object(profiles,'profile',side_effect=hosts.__getitem__))
        self.enterContext(patch.object(profiles,'broker_authorized',return_value=True))
        self.enterContext(patch.object(credential_run,'environment'))
        load=self.enterContext(patch.object(credential_run,'load'))
        req=dict(ticket=ticket,action='start',cycles=1)
        self.assertFalse(runtime.broker_session(req,lambda:False)['exposure_empty'])
        self.assertEqual(load.call_count,2)
        scenario.closed.update({0:480,1:-65})
        scenario.balances[:]=[6480,9935]
        req['action']='recover'
        result=runtime.broker_session(req,lambda:False)
        self.assertEqual(result['status'],'passed')
        req['action']='read-result'
        self.assertEqual(runtime.broker_session(req,lambda:False),result)
        self.assertEqual(load.call_count,4)
        self.assertEqual(len(scenario.sent),2)

    def test_broker_root_gate_and_exact_publication_recovery(self):
        import os
        import hashlib
        import json
        self.action('chain-archive')
        binding={}
        for i,side in enumerate(('prop','personal')):
            self.f.slot('unlock',side=side)
            self.f.slot('clear',side=side)
            binding[side]=self.f.add(login=str(314+i))
            self.f.slot('assign',binding[side],side=side)
            self.f.slot('lock',side=side)
        self.action('chain-prepare')
        with self.assertRaisesRegex(AdminError,'BROKER_EXECUTION_NOT_AUTHORIZED'):
            self.prepare()
        self.assertFalse(engine.load()['active'])
        directory=engine.book.BASE/'control'
        self.enterContext(patch.object(engine,'CONTROL_DIRECTORY',directory))
        self.enterContext(patch.object(engine,'CONTROL_OWNER',os.getuid()))
        accounts={n:dict(alias=r.upper(),role=r,**engine.book.metadata(engine.book.records()[n]),
                         terminal=r) for r,n in binding.items()}
        with patch.object(engine,'broker_accounts',return_value=accounts):
            state=self.prepare()
        active=state['active']['blue']
        t=active['ticket']
        self.assertEqual(t['backend'],'broker')
        self.assertIsNone(engine.web_revision(active))
        proof=dict(t['context'],settlement_id='1'*64,status='passed',reason='TARGET_REACHED',exposure_empty=True)
        result=dict(run_id=t['run_id'],context=t['context'],status='passed',count=1,
                    balances=dict.fromkeys(binding.values(),'6480.00'),trading_authorized=False,
                    settlement=proof,fingerprint='a'*64,exposure_empty=True)
        digest=hashlib.sha256(json.dumps(result,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        with patch.object(engine,'launch',side_effect=[dict(result,count=2),result,dict(ok=False),
                                                      result,dict(ok=True,ack=digest)]):
            with self.assertRaisesRegex(AdminError,'PROFILE_PUBLICATION_UNVERIFIED'):
                engine.record_result(self.admin,v2.load(),state,result,'resume')
            self.assertEqual(plan.load(v2.load()['slots'])['profiles']['blue']['active_phase'],1)
            with self.assertRaisesRegex(AdminError,'PROFILE_PUBLICATION_UNVERIFIED'):
                engine.finish(self.admin,v2.load(),engine.load())
            self.assertEqual(engine.load()['active']['blue']['state'],'finalizing')
            self.assertFalse((directory/'blue.ack').exists())
            engine.finish(self.admin,v2.load(),engine.load())
        plans=plan.load(v2.load()['slots'])
        self.assertEqual(plans['profiles']['blue']['active_phase'],2)
        self.assertEqual(sum(e['kind']=='verified_pass' for e in plans['events']),1)
        self.assertEqual(engine.load()['balances'],{})
        self.assertEqual(len(engine.load()['history']),1)

    def test_scoped_profile_permission_follows_selected_identity(self):
        import os
        import profiles
        import rpc_client
        directory=engine.book.BASE/'control'
        for module,field,owner in ((engine,'CONTROL_DIRECTORY','CONTROL_OWNER'),
                                   (profiles,'GRANT_DIRECTORY','GRANT_OWNER')):
            self.enterContext(patch.object(module,field,directory))
            self.enterContext(patch.object(module,owner,os.getuid()))
        number=self.f.add(login='314')
        metadata=engine.book.metadata(engine.book.records()[number])
        host=dict(metadata,role='prop',book_id=number,credential_binding=metadata,
                  terminal='terminal',enabled=True,dry_run=True,alias='PROP')
        self.admin.profile.return_value=host
        self.enterContext(patch.object(engine.book,'active_roles',return_value={number:'prop'}))
        def atomic(p,data,mode,*_):
            p.write_bytes(data)
            p.chmod(mode)
        self.admin.atomic.side_effect=atomic
        observed=dict(host,trade_mode=2,connected=True,verified=True,hedging_mode=True,currency='USD')
        response=dict(ok=True,identity=observed,source='persistent_worker_live',observed_unix=self.now,
                      master_permission_observed=True,stale=False,terminal_ownership_verified=True,
                      exposure=dict(positions=1,orders=0))
        self.enterContext(patch.object(rpc_client,'call',return_value=response))
        self.assertTrue(engine.dry_run(self.admin,'prop','show')['dry_run'])
        with self.assertRaisesRegex(AdminError,'ACCOUNT_BUSY'):
            engine.dry_run(self.admin,'prop','off')
        response['exposure']['positions']=0
        for trade_mode in (0,1,2):
            observed['trade_mode']=trade_mode
            self.assertFalse(engine.dry_run(self.admin,'prop','off')['dry_run'])
            self.assertTrue(profiles.broker_authorized(host))
            self.assertFalse(profiles.broker_authorized(dict(host,book_id='other')))
            self.assertFalse(profiles.broker_authorized(dict(host,role='personal')))
            self.assertTrue(engine.dry_run(self.admin,'prop','on')['dry_run'])
            self.assertTrue(host['dry_run'])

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


class DeploymentSupersessionFenceTests(unittest.TestCase):
    def test_retired_run_requires_completed_exact_successor(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            old, new = "a"*40, "b"*40
            old_path = workspace/"runs"/old/"journal.json"
            new_path = workspace/"runs"/new/"journal.json"
            for path in (old_path, new_path):
                path.parent.mkdir(parents=True)
            retired = dict(schema=1, source_sha=old, steps=["staged"], inflight=None,
                           abandoned_staged=new)
            old_path.write_text(json.dumps(retired))
            complete = dict(schema=1, source_sha=new, inflight=None,
                            steps=["staged","quiesced","backed_up","cli_installed",
                                   "adapter_installed","units_installed","migrated","verified","complete"])
            with self.assertRaisesRegex(AdminError, "DEPLOYMENT_REVIEW_REQUIRED"):
                engine.deployment_idle(workspace)
            new_path.write_text(json.dumps(complete | {"steps": ["staged"]}))
            with self.assertRaisesRegex(AdminError, "DEPLOYMENT_REVIEW_REQUIRED"):
                engine.deployment_idle(workspace)
            new_path.write_text(json.dumps(complete))
            engine.deployment_idle(workspace)
            for update in ({"rolled_back": True}, {"source_sha": old}, {"inflight": "complete"}):
                new_path.write_text(json.dumps(complete | update))
                with self.assertRaisesRegex(AdminError, "DEPLOYMENT_REVIEW_REQUIRED"):
                    engine.deployment_idle(workspace)
            new_path.write_text(json.dumps(complete))
            for update in ({"steps": ["staged", "quiesced"]}, {"abandoned_staged": old}):
                old_path.write_text(json.dumps(retired | update))
                with self.assertRaisesRegex(AdminError, "DEPLOYMENT_REVIEW_REQUIRED"):
                    engine.deployment_idle(workspace)
