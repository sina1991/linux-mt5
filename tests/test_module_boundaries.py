"""Exercise the reporting and policy components independently of the trading runtime."""
import ast
from pathlib import Path
import sqlite3
import tempfile
import unittest

from linux_mt5.units.chain_policy import equity_breach, news_blocked
from linux_mt5.units.data import Store, report_snapshot
from linux_mt5.units.tracking import track, render


class ModuleTests(unittest.TestCase):
    def test_allowed_project_dependencies(self):
        units = Path(__file__).resolve().parents[1]/'src/linux_mt5/units'
        for name, allowed in {
            'tracking': {'data','contracts','manual_ledger'},
            'manual_policy': {'contracts'},
            'manual_ledger': {'contracts','data'},
            'advisory': {'contracts','legacy_m1','legacy_signals'},
            'display_leg': {'contracts'},
            'paper': {'contracts'},
            'chain_policy': {'contracts','personal'},
            'personal': {'contracts','leg','phase_policy'},
            'leg': {'contracts'},
            'prop': {'contracts','leg','paper'},
            'pair_supervisor': {'display_leg'},
            'emergency': {'contracts'},
            'recovery': set(),
            'latency': set(),
            'chain_ledger': {'contracts','phase_policy','data'},
            'resolution': {'contracts','emergency','data'},
            'reservations': {'contracts'},
            'simulation': {'contracts','simulation_policy','simulation_store','simulation_report'},
            'simulation_policy': {'contracts','phase_policy','market_simulation'},
            'simulation_store': {'contracts'},
            'simulation_report': {'phase_policy','simulation_policy','market_simulation'},
            'phase_policy': {'contracts'},
            'data': {'contracts'},
        }.items():
            for node in ast.walk(ast.parse((units/(name+'.py')).read_text())):
                if isinstance(node, ast.ImportFrom) and (node.level or (node.module or '').startswith('linux_mt5')):
                    refs = {node.module} if node.module else {a.name for a in node.names}
                    self.assertTrue(refs <= allowed, (name, refs))
                if isinstance(node, ast.Import):
                    self.assertFalse(any(a.name.startswith(('linux_mt5','MetaTrader5')) for a in node.names))

    def test_ops_dependencies(self):
        ops = Path(__file__).resolve().parents[1] / "src/linux_mt5/ops"
        for name, allowed in {"admin": {"runtime", "services", "snapshot", "contracts"},
                              "runtime": {"bridge.settings"}, "services": set(), "snapshot": set()}.items():
            for node in ast.walk(ast.parse((ops / (name + ".py")).read_text())):
                if isinstance(node, ast.ImportFrom) and node.level:
                    refs = {node.module} if node.module else {a.name for a in node.names}
                    self.assertTrue(refs <= allowed, (name, refs))
                elif isinstance(node, (ast.ImportFrom, ast.Import)):
                    refs = [node.module] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names]
                    self.assertFalse(any(ref.startswith(("linux_mt5", "MetaTrader5")) for ref in refs))

    def test_tracking_read_only_with_concurrent_writer(self):
        with tempfile.TemporaryDirectory() as home:
            store = Store(home)
            try:
                with store.transaction():
                    self.assertEqual(track(home)['total'],0)
                    self.assertIn('LOCAL LEDGER',render(track(home)))
                    with report_snapshot(home) as db, self.assertRaises(sqlite3.OperationalError):
                        db.execute("DELETE FROM states")
            finally:
                store.close()

    def test_limits_without_broker(self):
        spec = dict(news_utc=[5000], news_valid_until=20000)
        self.assertTrue(news_blocked(spec,1400,3600))
        self.assertFalse(news_blocked(spec,1400,600))
        config = dict(base_balance='6000',total_loss_percent='10',daily_loss_percent='5')
        state = dict(prop_balance='5875',day_pnl='-125')
        self.assertTrue(equity_breach(config,state,5700))
        self.assertFalse(equity_breach(config,state,5700.01))


class PreflightBoundary(unittest.TestCase):
    def test_preflight_has_only_observation_calls(self):
        path = Path(__file__).resolve().parents[1] / 'scripts/rc9_preflight.py'
        calls = [node for node in ast.walk(ast.parse(path.read_text()))
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                 and node.func.attr == 'request']
        self.assertEqual(sorted(ast.literal_eval(call.args[1]) for call in calls),
                         ['configuration', 'exposure', 'probe'])


class WatchdogBoundary(unittest.TestCase):
    def test_no_trading_or_forced_stop(self):
        path = Path(__file__).resolve().parents[1]/'src/linux_mt5/bridge/watchdog.py'
        calls = {node.func.attr for node in ast.walk(ast.parse(path.read_text()))
                 if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute)}
        self.assertFalse(calls & {'request','terminal_request','stop','stop_locked','adopt','reset','restart'})


class TimePolicyBoundary(unittest.TestCase):
    def test_pure_time_policy_has_no_io_dependencies(self):
        path = Path(__file__).resolve().parents[1]/'src/linux_mt5/bridge/time_policy.py'
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                self.assertTrue(all(a.name in ('math','statistics') for a in node.names))
            elif isinstance(node, ast.ImportFrom):
                self.fail('Time policy must not import storage or broker')
class DesiredPolicyBoundary(unittest.TestCase):
    def test_policy_is_independent_of_process_and_storage(self):
        path = Path(__file__).resolve().parents[1]/'src/linux_mt5/bridge/terminal_policy.py'
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom):
                self.assertEqual('contracts',node.module)
            elif isinstance(node, ast.Import):
                self.fail('Unexpected policy dependency')

class ManagementBoundary(unittest.TestCase):
    def test_no_management_imports_in_execution(self):
        src=Path(__file__).resolve().parents[1]/'src/linux_mt5'
        for directory in ('units','bridge'):
            for path in (src/directory).glob('*.py'):
                for node in ast.walk(ast.parse(path.read_text())):
                    if isinstance(node,ast.ImportFrom):
                        self.assertNotIn('management',node.module or '',path.name)
                        self.assertNotIn('dashboard',node.module or '',path.name)
                    elif isinstance(node,ast.Import):
                        self.assertTrue(all('management' not in alias.name and 'dashboard' not in alias.name for alias in node.names),path.name)

    def test_private_broker_profile_port_boundary(self):
        src=Path(__file__).resolve().parents[1]/'src/linux_mt5'
        path=src/'management/broker_profile_run.py'
        allowed={'contracts','units.chain','units.data','units.reservations',
                 'phase_progress','bridge.evidence','units.recovery','units.mixed_execution','units.resolution'}
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node,ast.ImportFrom) and node.level:
                self.assertIn(node.module,allowed)
            if isinstance(node,ast.Import):
                self.assertTrue(all(a.name in ('hashlib','json','math','time') for a in node.names))
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute):
                self.assertNotIn(node.func.attr,('request','terminal_request','send','order_send',
                    'systemctl','credential_operation','Popen','run'))
        # Public management routes must not import or expose the private port.
        for other in (src/'management').glob('*.py'):
            if other!=path:
                self.assertNotIn('broker_profile_run',other.read_text(),other.name)

    def test_model_replay_direct_dependencies_are_offline(self):
        path=Path(__file__).resolve().parents[1]/'src/linux_mt5/management/models.py'
        allowed={'errors','contracts','units.legacy_signals','units.strategy_engine',
                 'units.simulation','units.simulation_policy'}
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node,ast.ImportFrom) and node.level:
                self.assertIn(node.module,allowed)
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute):
                self.assertNotIn(node.func.attr,('request','terminal_request','send','order_send','Popen'))

    def test_catalogue_no_runtime_dispatch(self):
        path=Path(__file__).resolve().parents[1]/'deploy/accounts/catalogue_v2.py'
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute):
                self.assertNotIn(node.func.attr,('request','terminal_request','send','order_send',
                    'systemctl','credential_operation','select','Popen','run'))

    def test_profile_control_no_execution_dependency(self):
        for path in (Path(__file__).resolve().parents[1]/'deploy/accounts/profile_plan.py',
                     Path(__file__).resolve().parents[1]/'src/linux_mt5/management/phase_progress.py'):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute):
                    self.assertNotIn(node.func.attr,('request','terminal_request','send','order_send',
                        'systemctl','credential_operation','select','Popen','run','set_state'))
