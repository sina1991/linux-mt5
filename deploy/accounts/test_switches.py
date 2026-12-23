"""No host services or credentials are accessed."""
from contextlib import nullcontext
from unittest import TestCase
from unittest.mock import Mock, patch
from types import SimpleNamespace
import switches
from profiles import AdminError


class SwitchTests(TestCase):
    def setUp(self):
        self.admin = Mock()
        self.admin.config_lock.side_effect = nullcontext
        self.admin.profile.return_value = dict(enabled=True,dry_run=True)
        self.admin.credential_operation.return_value = dict(ok=True,master_permission_observed=True,
                                                            trading_authorized=False)
        self.inspect = self.enterContext(patch.object(switches,'inspect_service'))
        self.enterContext(patch.object(switches,'permitted'))
        self.off = dict(runtime='inactive',boot='disabled')

    def test_show_without_login(self):
        self.inspect.return_value = self.off
        for role in ('prop','personal'):
            result = switches.control(role,'monitor','show',self.admin)
            self.assertFalse(result['broker_connection_checked'])
            self.assertEqual(role,result['role'])
        self.admin.profile.assert_not_called()
        self.admin.systemctl.assert_not_called()

    def test_runtime_independent(self):
        on = dict(self.off,runtime='active')
        self.inspect.side_effect = [self.off,on,on]
        self.assertTrue(switches.control('prop','monitor','on',self.admin)['changed'])
        self.assertFalse(switches.control('prop','monitor','on',self.admin)['changed'])
        self.assertEqual([x.args for x in self.admin.systemctl.call_args_list],
                         [('reset-failed','prop'),('start','prop')])
        self.admin.credential_operation.assert_called_once_with('prop','status')

    def test_boot_only(self):
        self.inspect.side_effect = [self.off,dict(self.off,boot='enabled')]
        result = switches.control('personal','autostart','on',self.admin)
        self.assertEqual('inactive',result['runtime'])
        self.admin.systemctl.assert_called_once_with('enable','personal')

    def test_stop_without_profile_or_login(self):
        self.inspect.side_effect = [dict(self.off,runtime='active'),self.off]
        switches.control('prop','monitor','off',self.admin)
        self.admin.systemctl.assert_called_once_with('stop','prop')
        self.admin.profile.assert_not_called()
        self.admin.credential_operation.assert_not_called()

    def test_invalid_identity_and_failed_state(self):
        self.inspect.return_value = self.off
        self.admin.credential_operation.return_value = dict(ok=False)
        with self.assertRaises(AdminError):
            switches.control('prop','autostart','on',self.admin)
        self.admin.systemctl.assert_not_called()
        self.admin.credential_operation.return_value = dict(ok=True,master_permission_observed=True,trading_authorized=False)
        with self.assertRaisesRegex(AdminError,'UNCONFIRMED'):
            switches.control('prop','autostart','on',self.admin)


class ServiceTests(TestCase):
    def test_missing_service_is_not_off(self):
        with patch.object(switches.subprocess,'run') as command:
            command.return_value = SimpleNamespace(returncode=0,stdout='LoadState=not-found')
            with self.assertRaises(AdminError):
                switches.inspect_service('prop',{})
            command.return_value.stdout='LoadState=loaded\nActiveState=active\nUnitFileState=disabled'
            self.assertEqual(dict(runtime='active',boot='disabled'),switches.inspect_service('prop',{}))
