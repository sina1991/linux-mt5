"""Recovery routing remains credential-backed and honours persisted intent."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from profiles import AdminError
import watchdog_systemd
import credential_run


def response(data):
    return SimpleNamespace(returncode=0,stdout=json.dumps({'ok':True,'data':data}))


class RecoveryRouting(unittest.TestCase):
    def test_review_does_not_start(self):
        run=Mock(return_value=response({'status':'review'}))
        self.assertEqual(watchdog_systemd.command('prop',run)['status'],'review')
        self.assertEqual(run.call_count,1)

    def test_manual_hold_does_not_start(self):
        run=Mock(side_effect=[response({'status':'missing'}),response({'desired':{'enabled':True,'desired_running':True,'watchdog_recovery':True,'hold_active':True}})])
        self.assertEqual(watchdog_systemd.command('personal',run)['status'],'policy_blocked')
        self.assertEqual(run.call_count,2)

    def test_recovery_routes_through_correct_helper(self):
        intent={'enabled':True,'desired_running':True,'watchdog_recovery':True,'hold_active':False}
        run=Mock(side_effect=[response({'status':'missing'}),response({'desired':intent}),
                              SimpleNamespace(returncode=3),SimpleNamespace(returncode=0),
                              SimpleNamespace(returncode=0),response({'lifecycle_status':'running_managed'})])
        self.assertEqual(watchdog_systemd.command('prop',run)['status'],'recovered')
        self.assertEqual(run.call_args_list[4].args[0],['systemctl','--system','start','linux-mt5-terminal-start-PROP.service'])
        self.assertNotIn('--recover',run.call_args_list[0].args[0])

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
