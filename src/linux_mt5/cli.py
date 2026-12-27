"""One CLI dispatching to eight units; unit-to-unit calls never invoke a shell."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
from . import __version__
from .contracts import OrderIntent, TradeError, require
from .units.accounts import Accounts
from .units.data import Store
from .units.interface import snapshot
from .units.mt5 import MT5
from .units.pair import Pair
from .units.phase import Phase
from .units.risk import Risk
from .units.strategy import Strategy

UNITS = ("account", "mt5", "strategy", "risk", "phase", "pair", "data", "dashboard")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise TradeError("CLI_USAGE", message)


def normalize(argv):
    """Accept the originally discussed single-dash CLI as a compatibility adapter."""
    args = list(argv)
    opts = {"home": os.environ.get("LINUX_MT5_HOME", str(Path.home() / ".local/state/linux-mt5")),
            "backend": "simulator", "bridge-config": os.environ.get("LINUX_MT5_BRIDGE_CONFIG")}
    i = 0
    while i < len(args):
        if args[i] == "--json":
            args.pop(i)
        elif args[i] in ("--home", "--backend", "--bridge-config"):
            key = args.pop(i)[2:]
            require(i < len(args), "CLI_USAGE", f"--{key} needs a value.")
            opts[key] = args.pop(i)
        else:
            i += 1
    if not args:
        return args, opts
    if args[0] in ("-" + u for u in UNITS):
        args[0] = args[0][1:]
        if args[0] == "mt5" and len(args) > 2 and args[1] == "-account":
            account, rest = args[2], args[3:]
            require(bool(rest), "CLI_USAGE", "Missing MT5 account action.")
            action = rest.pop(0).lstrip("-")
            if action == "entry":
                require(bool(rest), "CLI_USAGE", "Entry needs buy or sell.")
                args = ["mt5", "entry", "--account", account, "--side", rest.pop(0)] + rest
            elif action == "close":
                require(bool(rest), "CLI_USAGE", "Close needs a ticket.")
                args = ["mt5", "close", rest.pop(0), "--account", account] + rest
            elif action == "algo":
                args = ["account", "algo", account] + rest
            elif action in ("show", "history", "status", "exposure"):
                args = ["mt5", action, "--account", account] + rest
            else:
                raise TradeError("CLI_USAGE", "Unsupported legacy action; see --help.")
        elif args[0] == "mt5" and len(args) > 3 and args[1] == "-terminal":
            action, terminal, rest = args[2].lstrip("-"), args[3], args[4:]
            if action == "assign":
                require(len(rest) == 2 and rest[0] == "-account", "CLI_USAGE", "Assignment needs -account ALIAS.")
                args = ["account", "assign", rest[1], "--terminal", terminal]
            else:
                args = ["mt5", "terminal", action, terminal] + rest
        elif args[0] == "mt5" and args[1:3] == ["-terminal", "-list"]:
            args = ["mt5", "terminal", "list"] + args[3:]
        elif len(args) > 1:
            args[1] = args[1].lstrip("-")
    flags = {"-login", "-server", "-symbol", "-volume", "-sl", "-tp", "-unit", "-terminal", "-request-id", "-password-env", "-path"}
    return [("-" + a if a in flags else a) for a in args], opts


def order_args(p):
    p.add_argument("--account", required=True)
    p.add_argument("--side", choices=("buy", "sell"), required=True)
    p.add_argument("--symbol", default="EURUSD")
    p.add_argument("--volume", required=True)
    p.add_argument("--sl", required=True)
    p.add_argument("--tp", required=True)
    p.add_argument("--unit", dest="unit_measure", choices=("cash", "price", "distance"), required=True)
    p.add_argument("--request-id", required=True)
    p.add_argument("--expires-at", type=float)
    p.add_argument("--dry-run", action="store_true")


def parser():
    p = Parser(prog="trade", description="Linux MT5. Global: --home PATH --backend simulator|mt5 --bridge-config PATH --json")
    p.add_argument("--version", action="version", version=__version__)
    groups = p.add_subparsers(dest="unit", required=True)
    subs = {}
    for unit in UNITS:
        group = groups.add_parser(unit)
        subs[unit] = group.add_subparsers(dest="action", required=True)
        subs[unit].add_parser("health")
    # Operational diagnostics are separate from the eight trading units.
    tm = groups.add_parser("time").add_subparsers(dest="action",required=True)
    tm.add_parser("status")
    attest = tm.add_parser("attest", help="Record an optional independent UTC diagnostic")
    attest.add_argument("--reference-utc",type=float,required=True)
    attest.add_argument("--uncertainty",type=float,required=True)
    attest.add_argument("--source",required=True)
    for action in ("show","validate","suggest"):
        command = tm.add_parser(action)
        command.add_argument("account")
        command.add_argument("--symbol",default="XAUUSD")
    offset = tm.add_parser("offset")
    offset.add_argument("account")
    offset.add_argument("minutes",type=int)
    offset.add_argument("--automatic-detection",choices=("on","off"))
    offset.add_argument("--validation",choices=("on","off"))
    offset.add_argument("--history-source",choices=("unknown","utc_epoch"))
    offset.add_argument("--manual-history-offset",type=int)
    a = subs["account"]
    q = a.add_parser("add")
    q.add_argument("account"); q.add_argument("--login", required=True); q.add_argument("--server")
    q.add_argument("--password-env"); q.add_argument("--terminal")
    q = a.add_parser("edit"); q.add_argument("account"); q.add_argument("--login"); q.add_argument("--server"); q.add_argument("--password-env")
    q = a.add_parser("init"); q.add_argument("--command-json", required=True); q.add_argument("--risk-percent")
    for name in ("watch", "last"):
        command = a.add_parser(name)
        command.add_argument("account", nargs="?")
        command.add_argument("--all", action="store_true", dest="all_accounts")
        command.add_argument("--freshness", type=float, default=30)
        if name == "watch":
            command.add_argument("--interval", type=float, default=10)
            command.add_argument("--max-backoff", type=float)
            command.add_argument("--count", type=int, default=0)
    q = a.add_parser('dry-run')
    q.add_argument('account')
    q.add_argument('mode', choices=('show','on','off'), nargs='?', default='show')
    a.add_parser("list")
    for name in ("show", "status", "verify", "balance", "equity", "remove", "unassign"):
        a.add_parser(name).add_argument("account")
    q = a.add_parser("assign"); q.add_argument("account"); q.add_argument("--terminal", required=True)
    q = a.add_parser("algo"); q.add_argument("account"); q.add_argument("mode", choices=("enable", "disable"))
    m = subs["mt5"]
    q = m.add_parser("terminal").add_subparsers(dest="terminal_action", required=True)
    q.add_parser("list")
    watch = q.add_parser("watchdog")
    watch.add_argument("terminal")
    watch.add_argument("--recover", action="store_true")
    register = q.add_parser("register"); register.add_argument("terminal"); register.add_argument("--path", required=True)
    assign = q.add_parser("assign"); assign.add_argument("terminal"); assign.add_argument("--account", required=True)
    for name in ("enabled", "autostart", "recovery"):
        command = q.add_parser(name)
        command.add_argument("terminal")
        command.add_argument("mode", choices=("on", "off", "show"), nargs="?", default="show")
    for name in ("create", "start", "resume", "stop", "restart", "remove", "status", "diagnose", "adopt", "reset"):
        command = q.add_parser(name)
        command.add_argument("terminal")
        if name == 'start':
            command.add_argument('--require-managed', action='store_true')
            command.add_argument('--autostart', action='store_true')
            command.add_argument('--systemd-restart', action='store_true')
        if name == 'stop':
            mode = command.add_mutually_exclusive_group()
            mode.add_argument('--temporary', action='store_const', const='temporary', dest='stop_mode')
            mode.add_argument('--shutdown', action='store_const', const='shutdown', dest='stop_mode')
            command.set_defaults(stop_mode='persistent')
        if name in ("stop", "restart"):
            command.add_argument("--force", action="store_true")
            command.add_argument("--skip-exposure-check", action="store_true")
    q = m.add_parser("entry"); order_args(q)
    q.add_argument("--fault", default="none", choices=("none", "reject", "timeout", "lost-response", "partial"))
    for name in ("show", "history", "status", "exposure"):
        m.add_parser(name).add_argument("--account", required=True)
    q = m.add_parser("close"); q.add_argument("ticket"); q.add_argument("--account", required=True); q.add_argument("--request-id", required=True)
    m.add_parser("reconcile").add_argument("request_id")
    q = m.add_parser('preview')
    order_args(q)
    q.add_argument('--save',action='store_true')
    for action in ('manual-plan','manual-find','manual-link','manual-refresh'):
        q = m.add_parser(action)
        q.add_argument('--pair-id',required=True)
        q.add_argument('--role',required=True,choices=('prop','personal'))
        if action in ('manual-find','manual-link'):
            q.add_argument('--volume')
        if action=='manual-link':
            q.add_argument('--ticket',type=int,required=True)
            q.add_argument('--position-id',type=int,required=True)
        if action=='manual-refresh':
            q.add_argument('--count',type=int,default=1)
            q.add_argument('--interval',type=float,default=2)
    q = m.add_parser('compare')
    q.add_argument('--account',required=True)
    q.add_argument('--request-id',required=True)
    q.add_argument('--ticket',required=True,type=int)
    q.add_argument('--count',type=int,default=1)
    q.add_argument('--interval',type=float,default=2)
    q = subs["strategy"].add_parser("signal")
    q.add_argument("--side", choices=("buy", "sell"), required=True); q.add_argument("--symbol", default="EURUSD")
    subs['strategy'].add_parser('list')
    q = subs['strategy'].add_parser('evaluate'); q.add_argument('--input', required=True)
    q = subs['strategy'].add_parser('run'); q.add_argument('--input', required=True)
    q.add_argument('--dry-run', action='store_true')
    q.add_argument('--fault', default='none', choices=('none', 'reject', 'timeout', 'lost-response', 'partial'))
    q = subs['strategy'].add_parser('generate'); q.add_argument('--input', required=True)
    q.add_argument('--now', type=float)
    q = subs['strategy'].add_parser('signal-only',allow_abbrev=False)
    q.add_argument('--strategy',required=True,choices=('immediate','spike'))
    q.add_argument('--manual',default='both',choices=('prop','personal','both'))
    feed = q.add_mutually_exclusive_group(required=True)
    feed.add_argument('--account')
    feed.add_argument('--bars')
    q.add_argument('--count',type=int,default=1)
    q.add_argument('--interval',type=float,default=1)
    q = subs['strategy'].add_parser('generate-live'); q.add_argument('--input', required=True)
    q = subs['strategy'].add_parser('run-generated'); q.add_argument('--input', required=True)
    q.add_argument('--dry-run', action='store_true')
    q.add_argument('--fault', default='none', choices=('none', 'reject', 'timeout', 'lost-response', 'partial'))
    for name in ('status', 'reconcile'):
        q = subs['strategy'].add_parser(name)
        q.add_argument('--signal-id', required=True)
        q.add_argument('--strategy', default='manual-entry')
        q.add_argument('--strategy-version', default='1.0')
    order_args(subs["risk"].add_parser("check"))
    q = subs["risk"].add_parser("guard")
    q.add_argument("--account", required=True); q.add_argument("--pnl", required=True); q.add_argument("--loss-limit", required=True)
    q = subs['risk'].add_parser('guard-watch')
    q.add_argument('--account', required=True)
    q.add_argument('--loss-limit'); q.add_argument('--profit-limit')
    q.add_argument('--interval', type=float, default=1)
    q.add_argument('--count', type=int, default=0)
    q.add_argument('--dry-run', action='store_true')
    q = subs['risk'].add_parser('daily').add_subparsers(dest='daily_action', required=True)
    for name in ('show', 'clear', 'status', 'set'):
        command = q.add_parser(name)
        command.add_argument('--account', required=True)
        if name == 'set':
            command.add_argument('--max-loss-percent')
            command.add_argument('--max-losses', type=int)
            command.add_argument('--timezone', default='UTC')
            command.add_argument('--reset-hour', type=int, default=0)
    sim = subs["phase"].add_parser("simulate").add_subparsers(dest="simulation_action", required=True)
    for name in ("create","run","step","pause","resume","status","history","report","export-json","export-csv"):
        command = sim.add_parser(name)
        command.add_argument("simulation_id")
        if name == "create":
            command.add_argument("--input", required=True)
    q = subs["phase"].add_parser("track")
    q.add_argument("--phase", type=int, choices=(1,2,3))
    for field in ("run-id","pair-id","account","ticket","status"):
        q.add_argument("--"+field)
    q.add_argument("--number",type=int)
    q.add_argument("--limit",type=int,default=100)
    q.add_argument("--offset",type=int,default=0)
    q.add_argument("--timeline",action="store_true")
    q.add_argument("--table",action="store_true")
    q = subs["phase"].add_parser("resolve")
    q.add_argument("--input", required=True)
    q.add_argument("--pair-id", required=True)
    q.add_argument("--archive-at-generation", type=int)
    q.add_argument("--account-modes", action="store_true")
    q = subs["phase"].add_parser("chain")
    q.add_argument("--input", required=True)
    activation = q.add_mutually_exclusive_group()
    activation.add_argument("--execute", action="store_true")
    activation.add_argument("--paper-only", action="store_true", help="Advance only if both accounts have dry-run on.")
    q.add_argument("--account-modes", action="store_true", help="Route each leg using its dry-run switch.")
    q.add_argument("--count", type=int, default=1)
    q.add_argument("--interval", type=float, default=1)
    for name in ("start", "stop", "resume", "status"):
        subs["phase"].add_parser(name).add_argument("phase", type=int, choices=(1, 2, 3))
    for name in ('configure', 'record', 'evaluate'):
        q = subs['phase'].add_parser(name); q.add_argument('phase', type=int, choices=(1,2,3))
        q.add_argument('--input', required=True)
    q = subs['phase'].add_parser('preview'); q.add_argument('phase', type=int, choices=(1,2,3))
    q.add_argument('--equity', required=True)
    q = subs['phase'].add_parser('next-day'); q.add_argument('phase', type=int, choices=(1,2,3))
    q.add_argument('--day', required=True)
    for name in ('archive','history','defaults'):
        subs['phase'].add_parser(name).add_argument('phase', type=int, choices=(1,2,3))
    q = subs["pair"].add_parser("run"); order_args(q)
    q.add_argument("--personal", required=True)
    q.add_argument("--fault", default="none", choices=("none", "reject", "timeout", "lost-response", "partial"))
    for name in ("status", "reconcile", "close"):
        subs["pair"].add_parser(name).add_argument("request_id")
    q = subs["pair"].add_parser("run-v2")
    q.add_argument("--input", required=True)
    q.add_argument("--dry-run", action="store_true")
    for name in ("status-v2", "reconcile-v2", "close-v2"):
        subs["pair"].add_parser(name).add_argument("request_id")
    subs["pair"].add_parser("safety-v2")
    for action in ("halt", "drain", "resume"):
        q = subs["pair"].add_parser(action+"-v2")
        q.add_argument("--reason", required=True)
        if action != "halt":
            q.add_argument("--generation", type=int, required=True)
    q = subs["pair"].add_parser("watch-v2")
    q.add_argument("--interval", type=float, default=1.0)
    q.add_argument("--count", type=int, default=0)
    subs["data"].add_parser("status")
    subs["data"].add_parser("events").add_argument("--limit", type=int, default=100)
    subs["dashboard"].add_parser("show")
    return p


def intent_from(args, store):
    expiry = args.expires_at
    if expiry is None:
        old = store.db.execute("SELECT payload FROM requests WHERE id=?", (args.request_id,)).fetchone()
        pair = store.state("pair:" + args.request_id)
        if args.unit == "pair" and pair:
            expiry = pair["payload"]["intent"]["expires_at"]
        elif old:
            expiry = json.loads(old[0]).get("intent", {}).get("expires_at")
        if expiry is None:
            expiry = time.time() + 90
    return OrderIntent(args.request_id, args.account, args.symbol, args.side, args.volume, args.sl, args.tp, args.unit_measure, expiry)


def strategy_dispatch(args, store, bridge=None):
    from .units.strategy_engine import StrategyRunner, read_request
    runner = StrategyRunner(store, bridge=bridge)
    if args.action == 'run-generated':
        from .units.legacy_signals import generate
        generated = generate(read_request(args.input))
        if generated['request'] is None:
            return generated
        return runner.run(generated['request'], dry_run=args.dry_run, fault=args.fault)
    if args.action == 'run':
        return runner.run(read_request(args.input), dry_run=args.dry_run, fault=args.fault)
    return getattr(runner, args.action)(args.strategy, args.strategy_version, args.signal_id)


def phase_dispatch(args, store):
    from .units.strategy_engine import read_request
    unit = Phase(store)
    if args.action == 'health':
        return {'unit': 'phase', 'status': 'ok', 'broker_verified': False}
    if args.action in ('configure','record'):
        return getattr(unit,args.action)(args.phase,read_request(args.input))
    if args.action == 'preview': return unit.preview(args.phase,args.equity)
    if args.action == 'next-day': return unit.next_day(args.phase,args.day)
    if args.action in ('status','archive','history'): return getattr(unit,args.action)(args.phase)
    return unit.change(args.phase,args.action)


def dispatch(args, store):
    unit, action = args.unit, args.action
    require(not action.startswith('manual-'),'BACKEND_OPERATION_UNAVAILABLE','Manual observation requires MT5.')
    require(action not in ('dry-run','preview','compare') or unit=='phase',
            'BACKEND_OPERATION_UNAVAILABLE','This command requires MT5.')
    accounts, mt5 = Accounts(store), MT5(store)
    if action == "health":
        return {"unit": unit, "status": "ok", "backend": "simulator", "real_mt5_available": False}
    if unit == "account":
        if action == "add":
            require(args.password_env is None and args.terminal is None, "BACKEND_OPTION", "Broker metadata options need --backend mt5.")
            return accounts.add(args.account, args.login, args.server or "SIM")
        require(action not in ("init", "edit"), "BACKEND_OPERATION_UNAVAILABLE", "Use --backend mt5 for this command.")
        if action == "list": return accounts.list()
        if action == "assign": return accounts.assign(args.account, args.terminal)
        if action == "algo": return accounts.algo(args.account, args.mode == "enable")
        if action in ("status", "verify", "balance", "equity"): return accounts.status(args.account)
        return getattr(accounts, action if action != "show" else "get")(args.account)
    if unit == "mt5":
        if action == "terminal":
            require(args.terminal_action not in ('watchdog','diagnose','resume','enabled','autostart','recovery')
                    and not getattr(args,'autostart',False) and getattr(args,'stop_mode','persistent') == 'persistent',
                    'BACKEND_OPERATION_UNAVAILABLE','Desired-state lifecycle requires MT5.')
            return mt5.terminals() if args.terminal_action == "list" else mt5.terminal(args.terminal_action, args.terminal)
        if action == "entry": return mt5.execute(intent_from(args, store), dry_run=args.dry_run, fault=args.fault)
        if action in ("show", "history"): return mt5.positions(args.account, history=action == "history")
        if action == "status": return accounts.status(args.account)
        if action == "exposure": return {"positions": len(mt5.positions(args.account)), "orders": 0, "simulated": True}
        if action == "close": return mt5.close_position(args.account, args.ticket, args.request_id)
        if action == "reconcile": return mt5.reconcile(args.request_id)
    if unit == "strategy":
        require(action != "generate-live", "BACKEND_OPERATION_UNAVAILABLE", "Live candles require MT5.")
        return strategy_dispatch(args, store)
    if unit == "risk":
        require(action != 'daily', 'BACKEND_OPERATION_UNAVAILABLE', 'Daily broker rules require --backend mt5.')
        if action == "guard":
            accounts.get(args.account)
            return Risk(store).guard(args.account, args.pnl, args.loss_limit)
        return Risk(store).evaluate(intent_from(args, store), accounts.get(args.account))
    if unit == "phase":
        require(action not in ("chain","resolve"), "BACKEND_OPERATION_UNAVAILABLE", "Chain requires MT5.")
        return phase_dispatch(args,store)
    if unit == "pair":
        if action.endswith("-v2"): return pair_v2_dispatch(args, store)
        pair = Pair(store)
        if action == "run": return pair.run(intent_from(args, store), args.personal, fault=args.fault, dry_run=args.dry_run)
        return getattr(pair, action)(args.request_id)
    if unit == "dashboard": return snapshot(store)
    if action == "events":
        require(1 <= args.limit <= 1000, "INVALID_LIMIT", "Limit must be 1..1000.")
        return store.events(args.limit)
    return {"schema_version": store.db.execute("PRAGMA user_version").fetchone()[0], "backend": "simulator"}


def pair_v2_dispatch(args, store, bridge=None):
    from .units.coordinator import Coordinator, FINAL
    from .units.strategy_engine import read_request, order_from
    unit = Coordinator(store, bridge)
    from .units import emergency, recovery
    if args.action == 'safety-v2':
        return emergency.status(store)
    if args.action in ('halt-v2','resume-v2','drain-v2'):
        action = args.action.split('-')[0]
        stop = emergency.change(store, action, args.reason, getattr(args,'generation',None))
        if action == 'drain':
            return unit.drain(stop)
        return stop
    if args.action == 'run-v2':
        value = read_request(args.input)
        require(isinstance(value, dict) and {'request_id','prop','personal'} <= set(value) <= {'request_id','prop','personal','exit_policy'}
                and value.get('exit_policy','independent') in ('independent','synchronized'),
                'PAIR_INPUT', 'Provide request_id, prop and personal orders.')
        key = value['request_id']
        return unit.run(key, [order_from(value[role], key+':'+role) for role in ('prop','personal')],
                        dry_run=args.dry_run, exit_policy=value.get('exit_policy'))
    if args.action == 'watch-v2':
        require(0.1 <= args.interval <= 60 and args.count >= 0, 'PAIR_INPUT', 'Invalid watch interval/count.')
        count = 0
        with unit.lanes() as lanes:
            while not args.count or count < args.count:
                wake = time.monotonic() + args.interval
                for state in list(store.active_pairs()):
                    if state.get('protocol') == 2 and state['status'] not in FINAL:
                        try:
                            result = unit.reconcile(state['request_id'], lanes=lanes)
                            wake = min(wake, time.monotonic()+recovery.delay(result,args.interval))
                            print(json.dumps({'event':'pair.watch','data':result}), flush=True)
                        except TradeError as exc:
                            print(json.dumps({'event':'pair.watch','error':exc.code}), flush=True)
                count += 1
                if not args.count or count < args.count:
                    time.sleep(max(0,wake-time.monotonic()))
        return {'status':'watch_finished','cycles':count}
    if args.action == 'status-v2':
        return unit.status(args.request_id)
    return unit.reconcile(args.request_id, close=args.action == 'close-v2')


def broker_dispatch(args, bridge):
    if args.unit == 'time':
        from .bridge.time_manager import TimeManager
        manager = TimeManager(bridge)
        if args.action == 'status':
            return manager.status()
        if args.action == 'attest':
            return manager.attest(args.reference_utc,args.uncertainty,args.source)
        if args.action == 'offset':
            return manager.offset(args.account,args.minutes,
                automatic_detection=None if args.automatic_detection is None else args.automatic_detection=='on',
                validation=None if args.validation is None else args.validation=='on',
                history_source=args.history_source,manual_history_offset=args.manual_history_offset)
        return getattr(manager,args.action)(args.account,args.symbol)
    from .bridge.accounts import BrokerAccounts
    from .bridge.executor import BrokerExecutor
    if args.unit=='mt5' and args.action.startswith('manual-'):
        from .bridge.manual import Manual
        def observer():
            return Manual(bridge,args.pair_id,args.role)
        if args.action=='manual-plan':
            return observer().plan()
        if args.action=='manual-find':
            return observer().find(args.volume)
        if args.action=='manual-link':
            return observer().link(args.ticket,args.position_id,args.volume)
        require(args.count>=0 and 0.25<=args.interval<=60,'MANUAL_INPUT','Invalid interval or count.')
        cycles=0
        while True:
            result=observer().refresh()
            cycles+=1
            if result['status']=='closed' or cycles==args.count:
                return result
            print(json.dumps(dict(schema_version='1.0',backend='mt5',ok=True,data=result)),flush=True)
            time.sleep(args.interval)
    if args.unit == 'pair':
        return pair_v2_dispatch(args, bridge.store, bridge)
    if args.unit == 'strategy':
        if args.action == 'generate-live':
            from .units.strategy_engine import read_request
            from .units.legacy_signals import generate
            value = read_request(args.input)
            require(isinstance(value, dict) and 'bars' not in value and isinstance(value.get('order'),dict),
                    'STRATEGY_INPUT', 'Provide legacy template without bars.')
            account = value['order'].get('account_id')
            require(account in bridge.config['accounts'] and value.get('symbol') == 'XAUUSD',
                    'STRATEGY_INPUT', 'Provide configured account and XAUUSD.')
            response = bridge.request(account, 'bars_m1', {'symbol':value['symbol'],'count':31})
            require(response.get('state') == 'bars_m1', 'BARS_UNAVAILABLE', 'No verified closed candles.')
            return generate(dict(value,bars=response['bars']))
        return strategy_dispatch(args, bridge.store, bridge)
    if args.unit == 'phase':
        if args.action == "resolve":
            from .units.chain import Chain
            from .units.resolution import review
            from .units.strategy_engine import read_request
            return review(Chain(bridge,read_request(args.input),account_modes=args.account_modes),
                          args.pair_id,args.archive_at_generation)
        if args.action == 'chain':
            from .units.chain import Chain
            from .units.strategy_engine import read_request
            require(args.count >= 0 and 0.1 <= args.interval <= 60, 'CHAIN_INPUT', 'Invalid count or interval.')
            chain = Chain(bridge, read_request(args.input), account_modes=args.account_modes or args.paper_only)
            require(not args.paper_only or chain.routing==('paper','display'),
                    'PAPER_ONLY','Enable dry-run on both accounts before paper-only.')
            with chain.unit.lanes() as lanes:
                cycles = 0
                while True:
                    wake = time.monotonic()+args.interval
                    data = chain.step(lanes, execute=args.execute or args.paper_only)
                    cycles += 1
                    if cycles == args.count or data['status'] in ('passed','ended','failed','exhausted'):
                        return data
                    print(json.dumps({'event':'phase.chain','data':data}), flush=True)
                    from .units.recovery import delay
                    remaining = max(0,wake-time.monotonic())
                    if data.get('protocol')==2 and (args.execute or args.paper_only):
                        remaining = delay(data,remaining)
                    time.sleep(remaining)
        return phase_dispatch(args,bridge.store)
    accounts = BrokerAccounts(bridge)
    if args.unit == 'risk' and args.action == 'daily':
        from .bridge.daily import DailyGate, daily_policy
        require(args.account in bridge.config['accounts'], 'ACCOUNT_NOT_FOUND', 'Unknown configured account.')
        if args.daily_action == 'status':
            entry = bridge.config['accounts'][args.account]
            require(entry.get('terminal') is not None, 'TERMINAL_NOT_ASSIGNED', 'Assign a Terminal first.')
            from .bridge.lifecycle import terminal_control
            with bridge.terminal_lock('executor:' + entry['terminal']):
                require(terminal_control(bridge.store, bridge.settings, entry).get('phase') not in ('stopped', 'stopping', 'stop_pending', 'starting', 'unknown'),
                        'TERMINAL_STOPPED', 'Terminal lifecycle requires explicit operator action.')
                report = DailyGate(bridge).check(args.account)
                return dict(report, status='ready' if report['approved'] else 'rejected')
        if args.daily_action in ('set', 'clear'):
            policy = None
            if args.daily_action == 'set':
                policy = daily_policy({'max_loss_percent': args.max_loss_percent, 'max_losses': args.max_losses,
                                       'timezone': args.timezone, 'reset_hour': args.reset_hour})
            with bridge.settings.edit() as data:
                if policy is None:
                    data['accounts'][args.account].pop('daily_rules', None)
                else:
                    data['accounts'][args.account]['daily_rules'] = policy
            bridge.config = bridge.settings.data
        policy = bridge.config['accounts'][args.account].get('daily_rules')
        return {'account_id': args.account, 'enabled': policy is not None, 'policy': policy}
    if args.unit == "account":
        if args.action == 'dry-run': return accounts.dry_run(args.account,args.mode)
        if args.action == "health": return {"unit": "account", "status": "ok", "accounts": len(accounts.list())}
        if args.action == "add": return accounts.add(args.account, args.login, args.server, args.password_env, args.terminal)
        if args.action == "list": return accounts.list()
        if args.action == "show": return accounts.get(args.account)
        if args.action in ("status", "verify", "balance", "equity"):
            data = accounts.status(args.account)
            if args.action == "verify":
                require(data["verified"], "CONNECTION_UNVERIFIED", "Assign and verify a Terminal first.")
            return data
        if args.action == "assign": return accounts.assign(args.account, args.terminal)
        if args.action == "edit": return accounts.edit(args.account, args.login, args.server, args.password_env)
        if args.action in ("remove", "unassign"): return getattr(accounts, args.action)(args.account)
        raise TradeError("BACKEND_OPERATION_UNAVAILABLE", "Changing MT5 Algo Trading from CLI is not implemented.")
    if args.action == "terminal":
        if args.terminal_action == "list": return accounts.terminals()
        if args.terminal_action == "register": return accounts.register_terminal(args.terminal, args.path)
        if args.terminal_action == "remove": return accounts.remove_terminal(args.terminal)
        if args.terminal_action == "assign": return accounts.assign(args.account, args.terminal)
        from .bridge.terminals import Terminals
        terminals = Terminals(bridge)
        if args.terminal_action == 'diagnose':
            from .bridge.startup import diagnose_terminal
            return diagnose_terminal(terminals, args.terminal)
        if args.terminal_action == 'start':
            require(not args.systemd_restart or args.require_managed, 'CLI_USAGE', 'Systemd restart requires managed startup.')
            return terminals.start(args.terminal, require_managed=args.require_managed, autostart=args.autostart,
                                   systemd_restart=args.systemd_restart)
        if args.terminal_action == 'resume':
            return terminals.start(args.terminal, require_managed=True)
        if args.terminal_action in ('enabled','autostart','recovery'):
            if args.mode == 'show':
                return terminals.status(args.terminal)
            switch = 'watchdog_recovery' if args.terminal_action == 'recovery' else args.terminal_action
            return terminals.configure(args.terminal, switch, args.mode == 'on')
        if args.terminal_action == 'watchdog':
            from .bridge.watchdog import check_terminal
            return check_terminal(terminals,args.terminal,recover=args.recover)
        if args.terminal_action in ("status", "adopt", "reset"):
            return getattr(terminals, args.terminal_action)(args.terminal)
        if args.terminal_action == 'stop':
            return terminals.stop(args.terminal, force=args.force, skip_exposure=args.skip_exposure_check, mode=args.stop_mode)
        if args.terminal_action == 'restart':
            return terminals.restart(args.terminal, force=args.force, skip_exposure=args.skip_exposure_check)
        raise TradeError("BACKEND_OPERATION_UNAVAILABLE", "Register an installed binary. Terminal installation is not implemented.")
    executor = BrokerExecutor(bridge)
    if args.unit == 'mt5' and args.action in ('preview','compare'):
        from .bridge.preview import Preview
        preview = Preview(bridge,executor)
        if args.action == 'compare':
            require(args.count >= 0 and 0.25 <= args.interval <= 60,
                    'PREVIEW_INPUT','Invalid count or interval.')
            cycles = 0
            while True:
                result = preview.compare(args.account,args.request_id,args.ticket)
                cycles += 1
                if args.count == cycles:
                    return result
                print(json.dumps(dict(schema_version='1.0',backend='mt5',ok=True,data=result)),flush=True)
                time.sleep(args.interval)
        return preview.check(intent_from(args,bridge.store),save=args.save)
    if args.action == "entry" or args.unit == "risk":
        require(getattr(args, "fault", "none") == "none", "SIMULATOR_FAULT", "Fault injection is simulator-only.")
        return executor.entry(intent_from(args, bridge.store), dry_run=args.dry_run or args.unit == "risk")
    if args.action == "close": return executor.close(args.account, args.ticket, args.request_id)
    if args.action == "reconcile": return executor.reconcile(args.request_id)
    operation = {"status": "probe", "show": "positions", "exposure": "exposure"}[args.action]
    return bridge.request(args.account, operation)


def signal_only(args, options):
    from .units.advisory import advise
    from .units.strategy_engine import read_request
    from contextlib import closing, nullcontext
    require(args.count >= 0 and 0.1 <= args.interval <= 60, 'SIGNAL_INPUT', 'Invalid interval or count.')
    if args.account:
        from .bridge.client import Bridge
        from .bridge.signal_feed import read_gold
        require(options['backend']=='mt5' and options['bridge-config'], 'BRIDGE_CONFIG', 'Select MT5 and configure a feed.')
        context = closing(Bridge(options['home'],options['bridge-config']))
    else:
        require(options['backend']=='simulator' and args.count==1, 'SIGNAL_INPUT', 'File mode is offline and single-shot.')
        context = nullcontext()
    with context as bridge:
        cycles = 0
        while True:
            wake = time.monotonic()+args.interval
            reading = time.monotonic_ns()
            bars = read_gold(bridge,args.account) if args.account else read_request(args.bars)
            detecting = time.monotonic_ns()
            data = advise(bars,args.strategy,args.manual,time.time())
            data['latency_ms'] = dict(input_read=(detecting-reading)/1e6,
                                      signal=(time.monotonic_ns()-detecting)/1e6)
            print(json.dumps(dict(schema_version='1.0',ok=True,backend=options['backend'],data=data)),flush=True)
            cycles += 1
            if args.count == cycles:
                return 0
            time.sleep(max(0,wake-time.monotonic()))


def main(argv=None):
    store = None
    try:
        argv, options = normalize(sys.argv[1:] if argv is None else argv)
        p = parser()
        args = p.parse_args(argv)
        if args.unit == 'strategy' and args.action == 'signal-only':
            return signal_only(args,options)
        if args.unit == 'phase' and args.action == 'simulate':
            from .units.simulation import dispatch as simulate
            from .units.strategy_engine import read_request
            require(options['backend']=='simulator','BACKEND_UNAVAILABLE','Simulation replay is offline only.')
            scenario = read_request(args.input) if args.simulation_action=='create' else None
            data = simulate(options['home'],args.simulation_id,args.simulation_action,scenario)
            print(json.dumps(dict(schema_version='1.0',ok=True,backend='simulator',data=data),allow_nan=False))
            return 0
        if args.unit == 'phase' and args.action == 'track':
            from .units.tracking import track, render
            backend = options['backend']
            require(backend in ('simulator','mt5'),'BACKEND_UNAVAILABLE','Unknown backend.')
            home = Path(options['home'])
            ledger_home = home/'broker' if backend=='mt5' else home
            data = track(ledger_home, **{k:v for k,v in vars(args).items() if k not in ('unit','action','table')})
            if args.table:
                print(render(data))
                return 0
            print(json.dumps(dict(schema_version='1.0',ok=True,backend=backend,data=data),allow_nan=False))
            return 0
        if args.unit == 'phase' and args.action in ('defaults','evaluate'):
            from .units import phase_policy
            from .units.strategy_engine import read_request
            require(options['backend'] in ('simulator','mt5'), 'BACKEND_UNAVAILABLE', 'Unknown backend.')
            if args.action == 'defaults':
                data = phase_policy.defaults(args.phase)
            else:
                value = read_request(args.input)
                require(isinstance(value,dict) and set(value) == {'config','snapshot'}, 'PHASE_INPUT', 'Provide config and snapshot.')
                data = phase_policy.quote(phase_policy.normalize(args.phase,value['config']),value['snapshot'])
            print(json.dumps({'schema_version':'1.0','ok':True,'backend':options['backend'],'data':data},allow_nan=False))
            return 0
        if args.unit == 'strategy' and args.action in ('list', 'evaluate', 'signal', 'generate'):
            from .units.strategy_engine import StrategyEngine, read_request
            require(options['backend'] in ('simulator', 'mt5'), 'BACKEND_UNAVAILABLE', 'Unknown backend.')
            if args.action == 'signal':
                data = Strategy().signal(args.side, args.symbol)
            elif args.action == 'list':
                data = StrategyEngine().list()
            elif args.action == 'generate':
                from .units.legacy_signals import generate
                data = generate(read_request(args.input), now=args.now)
            else:
                plan = StrategyEngine().evaluate(read_request(args.input))
                data = {'status': 'planned' if plan.action == 'entry' else 'hold', 'submitted': False, 'plan': plan.payload()}
            print(json.dumps({'schema_version': '1.0', 'ok': True, 'backend': options['backend'], 'data': data}, allow_nan=False))
            return 0
        if args.unit == 'risk' and args.action == 'guard-watch':
            require(options['backend'] == 'mt5', 'BACKEND_OPERATION_UNAVAILABLE', 'guard-watch requires --backend mt5.')
            from .bridge.guard import Guard
            return Guard(options['home'], options['bridge-config'], args.account, loss_limit=args.loss_limit,
                         profit_limit=args.profit_limit, interval=args.interval, dry_run=args.dry_run).run(count=args.count)
        if args.unit == "account" and args.action in ("watch", "last"):
            from .bridge.monitor import Monitor
            require((args.account is not None) != args.all_accounts, "CLI_USAGE", "Choose an account or --all.")
            if args.action == "watch":
                require(args.count >= 0, "MONITOR_COUNT", "Count must be non-negative.")
            monitor = Monitor(options["home"], backend=options["backend"], config=options["bridge-config"],
                              interval=getattr(args, "interval", 10), max_backoff=getattr(args, "max_backoff", None),
                              freshness=args.freshness)
            if args.action == "watch":
                return monitor.run(args.account, all_accounts=args.all_accounts, count=args.count)
            try:
                snapshots = monitor.last(args.account, all_accounts=args.all_accounts)
                print(json.dumps({"schema_version": "1.0", "ok": True, "backend": options["backend"], "data": snapshots}, allow_nan=False))
                return 0
            finally:
                monitor.close()
        if options["backend"] == "mt5":
            from .bridge.client import Bridge
            require(bool(options["bridge-config"]), "BRIDGE_CONFIG", "Provide --bridge-config PATH.")
            if args.unit == "account" and args.action == "init":
                from .bridge.settings import initialize
                result = initialize(options["bridge-config"], json.loads(args.command_json), args.risk_percent)
                print(json.dumps({"schema_version": "1.0", "ok": True, "backend": "mt5", "data": result}))
                return 0
            require((args.unit == "pair" and args.action.endswith("-v2")) or (args.unit == "mt5" and args.action in ("status", "show", "exposure", "entry", "close", "reconcile", "terminal", "preview", "compare", "manual-plan", "manual-find", "manual-link", "manual-refresh")) or (args.unit == "risk" and args.action in ("check", "daily")) or args.unit == "account" or args.unit in ('phase','time') or (args.unit == 'strategy' and args.action in ('run', 'run-generated', 'generate-live', 'status', 'reconcile')),
                    "BACKEND_OPERATION_UNAVAILABLE", "Unsupported MT5 backend operation.")
            bridge = Bridge(options["home"], options["bridge-config"])
            try:
                data = broker_dispatch(args, bridge)
            finally:
                bridge.close()
            failed = isinstance(data, dict) and "failure" in data
            print(json.dumps({"schema_version": "1.0", "ok": not failed, "backend": "mt5", "data": data}, allow_nan=False))
            if args.unit == 'mt5' and args.action == 'terminal' and args.terminal_action == 'watchdog':
                return 0 if data['status'] in ('healthy','recovered','manual_stop') else 3
            if args.unit == "phase" and args.action == "resolve" and data.get("status") == "blocked":
                return 3
            return 2 if failed else (3 if isinstance(data, dict) and data.get("status") in ("review", "unknown", "partial", "rejected", "stop_pending", "ambiguous") else 0)
        require(options["backend"] == "simulator", "BACKEND_UNAVAILABLE", "Unknown backend.")
        if args.unit == 'time' and args.action == 'status':
            from .bridge.clock_observation import ClockObservation
            from .bridge.time_policy import tm_clock, tm_thresholds
            data = tm_clock(None,ClockObservation().observe(),tm_thresholds())
            print(json.dumps(dict(schema_version='1.0',ok=True,backend='simulator',data=data),allow_nan=False))
            return 0
        require(args.unit != "time","BACKEND_OPERATION_UNAVAILABLE","Account time diagnostics use --backend mt5; simulator uses scenario time.")
        store = Store(options["home"])
        data = dispatch(args, store)
        result = {"schema_version": "1.0", "ok": True, "backend": "simulator", "data": data}
        review = isinstance(data, dict) and data.get("status") in ("unknown", "partial", "review", "rejected")
        code = 3 if review else 0
    except TradeError as exc:
        result, code = {"schema_version": "1.0", "ok": False, "error": {"code": exc.code, "message": exc.message}}, 2
    except (sqlite3.Error, OSError):
        result, code = {"schema_version": "1.0", "ok": False, "error": {"code": "STORAGE_ERROR", "message": "Cannot access backend state or configuration."}}, 2
    except (ValueError, TypeError, ArithmeticError):
        result, code = {"schema_version": "1.0", "ok": False, "error": {"code": "INVALID_INPUT", "message": "Invalid numeric or contract value."}}, 2
    finally:
        if store:
            store.close()
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return code
