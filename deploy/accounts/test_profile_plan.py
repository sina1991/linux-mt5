"""Profile/phase management contracts; no service, broker or credentials."""
import json
import unittest

import catalogue_v2 as v2
import profile_plan as plan
import test_catalogue_v2 as fixture
from profiles import AdminError


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixture.CatalogueTest()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.call=self.fixture.call
        self.slot=self.fixture.slot
        self.admin=self.fixture.admin

    def state(self):
        return self.call('list')['profile_plan']

    def action(self,action,profile='blue',**kwargs):
        data=dict(profile=profile,revision=v2.load()['revision'],profile_revision=self.state()['revision'])
        data.update(kwargs)
        return self.call(action,**data)

    def lock_both(self,profile='blue',phase=1):
        ids={}
        for i,side in enumerate(('prop','personal')):
            n=self.fixture.add(login=str(10000+100*(profile=='yellow')+phase*10+i))
            self.slot('assign',n,profile=profile,phase=phase,side=side)
            self.slot('lock',profile=profile,phase=phase,side=side)
            ids[side]=n
        return ids

    def test_exact_profiles_and_exclusive_manual_activation(self):
        self.assertFalse(plan.path().exists())
        self.assertEqual(list(self.state()['profiles']),['blue','yellow'])
        self.assertFalse(plan.path().exists()) # read-only initialization
        self.action('phase-activate',phase=2)
        self.action('phase-activate',profile='yellow',phase=3)
        state=self.state()
        self.assertEqual([state['profiles'][p]['active_phase'] for p in plan.PROFILES],[2,3])
        self.assertEqual(state['events'][-1]['transition'],'manual')
        self.assertFalse(state['events'][-1]['passed'])
        self.assertTrue(plan.path().exists())
        for profile,phase in [('red',1),('blue',4),('blue',True)]:
            with self.assertRaises(AdminError):
                self.action('phase-activate',profile=profile,phase=phase)
        with self.assertRaisesRegex(AdminError,'PROFILE_CHANGED_REFRESH'):
            self.action('phase-activate',phase=1,profile_revision=0)
        with self.assertRaisesRegex(AdminError,'INVALID_PROFILE_REQUEST'):
            self.action('phase-activate',phase=1,mode='manual')

    def test_prepare_transfer_and_release_account_slots(self):
        with self.assertRaisesRegex(AdminError,'LOCK_BOTH_ACCOUNT_SLOTS'):
            self.action('chain-prepare')
        ids=self.lock_both()
        state=self.action('chain-prepare')
        chain=state['profiles']['blue']['chain_id']
        self.assertEqual(state['chains'][chain]['binding'],ids)
        with self.assertRaisesRegex(AdminError,'CHAIN_ACCOUNT_SLOTS_PROTECTED'):
            self.slot('unlock')
        state=self.action('chain-transfer',destination='yellow',phase=2)
        self.assertEqual(state['profiles']['blue']['active_phase'],1)
        self.assertIsNone(state['profiles']['blue']['chain_id'])
        self.assertEqual(state['profiles']['yellow']['active_phase'],2)
        self.assertEqual(state['profiles']['yellow']['chain_id'],chain)
        self.assertEqual(state['chains'][chain]['status'],'awaiting_accounts')
        self.assertEqual(state['chains'][chain]['passed_phases'],[])
        self.assertEqual(state['events'][-1]['previous_accounts'],ids)
        self.assertFalse(state['events'][-1]['passed'])
        for side,number in ids.items():
            self.slot('unlock',side=side)
            self.slot('clear',side=side)
            self.slot('assign',number,profile='yellow',phase=2,side=side)
            self.slot('lock',profile='yellow',phase=2,side=side)
        self.action('chain-bind',profile='yellow')
        state=self.action('chain-archive',profile='yellow')
        self.assertEqual(state['chains'][chain]['status'],'archived')
        self.assertIsNone(state['profiles']['yellow']['chain_id'])
        self.assertEqual(state['profiles']['yellow']['active_phase'],2)
        self.assertEqual(state['events'][-1]['accounts'],ids)
        self.admin.systemctl.assert_not_called()
        self.admin.credential_operation.assert_not_called()

    def test_destination_conflict_and_stale_catalogue(self):
        self.lock_both('blue')
        self.lock_both('yellow')
        self.action('chain-prepare')
        self.action('chain-prepare',profile='yellow')
        before=self.state()
        with self.assertRaisesRegex(AdminError,'DESTINATION_CHAIN_OCCUPIED'):
            self.action('chain-transfer',destination='yellow',phase=2)
        self.assertEqual(self.state(),before)
        with self.assertRaisesRegex(AdminError,'CATALOGUE_CHANGED_REFRESH'):
            self.action('phase-activate',phase=3,revision=0)
        with self.assertRaises(AdminError):
            self.action('chain-transfer',destination='blue',phase=2)

    def test_verified_auto_advance_awaits_slots_and_terminal_completion(self):
        ids=self.lock_both()
        self.lock_both(phase=2)
        self.lock_both(phase=3)
        start=self.action('chain-prepare')
        chain=start['profiles']['blue']['chain_id']
        def evidence(phase,accounts):
            return dict(chain_id=chain,profile='blue',phase=phase,accounts=accounts,
                        settlement_id=str(phase)*64,status='passed',reason='TARGET_REACHED',exposure_empty=True)
        proof=evidence(1,ids)
        with self.assertRaisesRegex(AdminError,'PHASE_SETTLEMENT_UNVERIFIED'):
            plan.advance_verified(self.admin,v2.load()['slots'],proof,lambda e:dict(e,exposure_empty=False))
        with self.assertRaisesRegex(AdminError,'PHASE_SETTLEMENT_CONTEXT_MISMATCH'):
            plan.advance_verified(self.admin,v2.load()['slots'],proof,lambda e:dict(e,phase=2))
        # Public action never accepts even a well-shaped settlement.
        with self.assertRaises(AdminError):
            self.call('verified_pass',**proof)
        state=plan.advance_verified(self.admin,v2.load()['slots'],proof,lambda e:e)
        self.assertEqual(state['profiles']['blue']['active_phase'],2)
        self.assertEqual(state['chains'][chain]['passed_phases'],[1])
        self.assertEqual(state,plan.advance_verified(self.admin,v2.load()['slots'],proof,lambda e:e))
        with self.assertRaisesRegex(AdminError,'PHASE_ALREADY_PASSED'):
            self.action('phase-activate',phase=1)
        for n in (2,3):
            current=self.state()['chains'][chain]
            state=plan.advance_verified(self.admin,v2.load()['slots'],evidence(n,current['binding']),lambda e:e)
        self.assertEqual(state['profiles']['blue']['active_phase'],3)
        self.assertIsNone(state['profiles']['blue']['chain_id'])
        self.assertEqual(state['chains'][chain]['status'],'completed')
        self.assertEqual(state['chains'][chain]['passed_phases'],[1,2,3])
        self.assertEqual(state['events'][-1]['transition'],'automatic')

    def test_automatic_move_without_next_slots_is_not_execution_ready(self):
        ids=self.lock_both()
        start=self.action('chain-prepare')
        chain=start['profiles']['blue']['chain_id']
        receipt=dict(chain_id=chain,profile='blue',phase=1,accounts=ids,
                     settlement_id='a'*64,status='passed',reason='TARGET_REACHED',exposure_empty=True)
        state=plan.advance_verified(self.admin,v2.load()['slots'],receipt,lambda e:e)
        self.assertEqual(state['profiles']['blue']['active_phase'],2)
        self.assertEqual(state['chains'][chain]['status'],'awaiting_accounts')
        self.assertIsNone(state['chains'][chain]['binding'])

    def test_changed_bindings_fail_closed_after_restart(self):
        self.lock_both()
        self.action('chain-prepare')
        # Simulate rollback to old adapter changing a protected slot.
        state=v2.load()
        state['slots']['blue:1:prop']['locked']=False
        v2.state_path().write_text(json.dumps(state))
        with self.assertRaisesRegex(AdminError,'PROFILE_BINDING_CHANGED_REVIEW'):
            self.state()
