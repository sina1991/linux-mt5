"""Private state-machine evidence adapter: no real broker or orders."""
import copy
import time
import unittest
from unittest.mock import Mock, patch

from linux_mt5.management.phase_progress import verified_receipt
from linux_mt5.management.errors import ManagementError
from linux_mt5.units.phase_policy import normalize
from test_phase_policy import config


class PhaseEvidence(unittest.TestCase):
    def setUp(self):
        self.cfg=normalize(1,config())
        self.ctx=dict(chain_id='c'*32,profile='yellow',phase=1,accounts=dict(prop='1',personal='2'))
        self.binding=[dict(login=str(i),server='test.invalid',terminal=str(i)) for i in (1,2)]
        base=self.cfg['base_balance']
        balance=self.cfg['target_balance']
        from decimal import Decimal
        net=str(Decimal(balance)-Decimal(base))
        personal=self.cfg['personal_base']
        self.state=dict(run_id=self.cfg['run_id'],phase=1,fingerprint='fixed',status='passed',
                        reason='TARGET_REACHED',pending=None,routing=['broker','broker'],
                        prop_simulated=False,personal_display=False,target_balance=balance,
                        count=1,losses=0,last_pair='pair-1',prop_balance=balance,personal_balance=personal,
                        phase_pnl=net,day_pnl=net)
        self.pair=dict(request_id='pair-1',status='completed',payload=dict(binding=self.binding),
                       chain=dict(run_id=self.cfg['run_id'],phase=1,number=1),
                       settlement=dict(phase_status='passed',prop_simulated=False,
                                       prop_balance=balance,personal_balance=personal,phase_pnl=net),
                       observed=[dict(status='filled',closed=True,net=float(net)),dict(status='filled',closed=True,net=0)])
        self.exposure=[dict(ok=True,stale=False,source='persistent_worker_live',observed_unix=time.time(),
                            identity=dict(expected,connected=True,verified=True,dry_run=False,
                                          currency=self.cfg['currency'],balance=value,equity=value),
                            exposure=dict(positions=0,orders=0))
                       for expected,value in zip(self.binding,(balance,personal))]
        self.store=Mock()
        self.store.state.side_effect=lambda key:self.state if key.startswith('chain:') else self.pair

    def verify(self):
        return verified_receipt(self.store,self.cfg,self.ctx,'fixed',self.binding,self.exposure)

    def test_closed_target_and_stable_settlement_id(self):
        a=self.verify()
        self.assertEqual(a['status'],'passed')
        self.assertTrue(a['exposure_empty'])
        self.ctx['chain_id']='d'*32
        self.assertEqual(a['settlement_id'],self.verify()['settlement_id'])

    def test_reject_pending_wrong_routing_or_unsettled(self):
        for key,value in [('pending','pair-2'),('routing',['paper','broker']),('status','active'),('fingerprint','another')]:
            with self.subTest(key=key):
                original=self.state[key]
                self.state[key]=value
                with self.assertRaises(ManagementError):self.verify()
                self.state[key]=original
        self.pair['observed'][1]['closed']=False
        with self.assertRaisesRegex(ManagementError,'PHASE_SETTLEMENT_UNVERIFIED'):self.verify()

    def test_reject_stale_open_identity_dry_run_and_balance_mismatch(self):
        for key,value in [('positions',1),('orders',1),('positions',False)]:
            old=self.exposure[0]['exposure'][key]
            self.exposure[0]['exposure'][key]=value
            with self.assertRaisesRegex(ManagementError,'PHASE_EXPOSURE_UNVERIFIED'):self.verify()
            self.exposure[0]['exposure'][key]=old
        for key,value in [('login','wrong'),('dry_run',True),('terminal','wrong')]:
            old=self.exposure[0]['identity'][key]
            self.exposure[0]['identity'][key]=value
            with self.assertRaisesRegex(ManagementError,'PHASE_EXPOSURE_UNVERIFIED'):self.verify()
            self.exposure[0]['identity'][key]=old
        with patch('linux_mt5.management.phase_progress.time.time',return_value=time.time()+6):
            with self.assertRaisesRegex(ManagementError,'PHASE_EXPOSURE_UNVERIFIED'):self.verify()
        self.exposure[0]['identity']['balance']='0'
        with self.assertRaisesRegex(ManagementError,'PHASE_BALANCE_MISMATCH'):self.verify()

    def test_policy_rechecked_not_status_only(self):
        # Fabricated passed marker with a reconciled zero-net state must not pass existing policy.
        balance=self.cfg['base_balance']
        self.state.update(prop_balance=balance,phase_pnl='0.00',day_pnl='0.00')
        self.pair['settlement'].update(prop_balance=balance,phase_pnl='0.00')
        self.exposure[0]['identity'].update(balance=balance,equity=balance)
        with self.assertRaisesRegex(ManagementError,'PHASE_TARGET_NOT_REACHED'):self.verify()
