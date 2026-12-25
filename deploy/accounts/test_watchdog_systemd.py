"""Recovery routing remains credential-backed and honours persisted intent."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from profiles import AdminError
import watchdog_systemd
import credential_run


def response(data, code=0):
    return SimpleNamespace(returncode=code,stdout=json.dumps({'ok':True,'data':data}))


def unit(state):
    return SimpleNamespace(returncode=0,stdout='ActiveState='+state+'\nLoadState=loaded\n')


def missing(intent=None):
    return response({'lifecycle_status':'missing','processes':[],
                     'desired':intent or {'enabled':True,'desired_running':True,
                                          'watchdog_recovery':True,'hold_active':False}})


class RecoveryRouting(unittest.TestCase):
    def test_review_does_not_start(self):
        run=Mock(return_value=response({'status':'review'},3))
        self.assertEqual(watchdog_systemd.command('prop',run)['status'],'review')
        self.assertEqual(run.call_count,1)

    def test_manual_hold_does_not_start(self):
        run=Mock(side_effect=[response({'status':'missing'},3),
                              missing({'enabled':True,'desired_running':True,'watchdog_recovery':True,'hold_active':True})])
        self.assertEqual(watchdog_systemd.command('personal',run)['status'],'policy_blocked')
        self.assertEqual(run.call_count,2)

    def test_recovery_routes_through_correct_helper(self):
        for wrapper_state in ('active','failed','inactive'):
            with self.subTest(wrapper_state=wrapper_state):
                run=Mock(side_effect=[response({'status':'missing'},3),missing(),
                                      unit('failed'),unit(wrapper_state),
                                      SimpleNamespace(returncode=0),response({'lifecycle_status':'running_managed'})])
                self.assertEqual(watchdog_systemd.command('prop',run)['status'],'recovered')
                target=['systemctl','--system','start','linux-mt5-terminal-start-PROP.service'] if wrapper_state=='active' else ['systemctl','--user','start','linux-mt5-terminal@PROP.service']
                self.assertEqual(run.call_args_list[4].args[0],target)
                self.assertNotIn('--recover',run.call_args_list[0].args[0])

    def test_boot_activation_not_mistaken_for_inactive(self):
        run=Mock(side_effect=[response({'status':'missing'},3),missing(),
                              unit('activating'),unit('activating')])
        self.assertEqual(watchdog_systemd.command('prop',run)['status'],'deferred')
        self.assertEqual(run.call_count,4)

    def test_exit_three_is_not_accepted_for_arbitrary_output(self):
        for data in ({'status':'healthy'},{'status':'unexpected'}):
            run=Mock(return_value=response(data,3))
            with self.assertRaisesRegex(AdminError,'TERMINAL_CONTROL_UNCONFIRMED'):
                watchdog_systemd.command('prop',run)
            self.assertEqual(run.call_count,1)

    def test_busy_read_is_deferred_without_recovery_attempt(self):
        run=Mock(return_value=SimpleNamespace(returncode=2,stdout=json.dumps(
            {'ok':False,'error':{'code':'TERMINAL_BUSY'}})))
        self.assertEqual(watchdog_systemd.command('prop',run)['status'],'deferred')
        self.assertEqual(run.call_count,1)

    def test_helper_consumes_recovery_budget(self):
        prior=dict(status='stopped', last_operation='running',record_boot_id='boot',boot_id='boot')
        ready=dict(status='running',managed=True,lifecycle_status='running_managed',processes=[{}])
        with patch.object(credential_run,'profile'),patch.object(credential_run,'load'), \
             patch.object(credential_run,'run_terminal',side_effect=[prior,{'status':'recovered'},ready,ready]) as run, \
             patch.object(credential_run,'notify_ready') as notify:
            self.assertEqual(credential_run.dispatch('personal','terminal-start'),0)
            self.assertEqual(run.call_args_list[1].args,('personal','watchdog'))
            notify.assert_called_once_with('personal')

    def test_new_boot_requires_persisted_autostart(self):
        prior=dict(status='stopped',record_boot_id='old',boot_id='new',
                   desired=dict(desired_running=True,autostart=False))
        with patch.object(credential_run,'profile'),patch.object(credential_run,'load'), \
             patch.object(credential_run,'run_terminal',return_value=prior) as run:
            with self.assertRaisesRegex(AdminError,'TERMINAL_AUTOSTART_DISABLED'):
                credential_run.dispatch('prop','terminal-start')
            self.assertEqual(run.call_count,1)

    def test_final_status_contention_retries_only_read(self):
        busy=SimpleNamespace(returncode=2,stdout=json.dumps({'ok':False,'error':{'code':'TERMINAL_BUSY'}}))
        ready=response({'status':'running','managed':True})
        with patch.object(credential_run.subprocess,'run',side_effect=[busy,busy,ready]) as run, \
             patch.object(credential_run.time,'sleep'):
            self.assertEqual(credential_run.run_terminal('prop','status')['status'],'running')
        self.assertEqual(run.call_count,3)
        self.assertTrue(all(c.args[0][-2:]==['status','PROP'] for c in run.call_args_list))

    def test_busy_mutation_never_retried(self):
        busy=SimpleNamespace(returncode=2,stdout=json.dumps({'ok':False,'error':{'code':'TERMINAL_BUSY'}}))
        for action in ('start','watchdog','stop'):
            with patch.object(credential_run.subprocess,'run',return_value=busy) as run, \
                 self.assertRaisesRegex(AdminError,'TERMINAL_BUSY'):
                credential_run.run_terminal('personal',action)
            self.assertEqual(run.call_count,1)
