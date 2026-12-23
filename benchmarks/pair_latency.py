"""Reproducible simulator measurements. Never instantiate a broker client."""
import argparse
from collections import defaultdict
from contextlib import nullcontext
from datetime import datetime, timezone
import json
from math import ceil
import os
from pathlib import Path
import platform
import resource
import sqlite3
import tempfile
import time
from unittest.mock import patch

from linux_mt5 import __version__
from linux_mt5.contracts import OrderIntent
from linux_mt5.units.accounts import Accounts
from linux_mt5.units.coordinator import Coordinator
from linux_mt5.units.data import Store
from linux_mt5.units.lane import Lane
from linux_mt5.units.mt5 import MT5


def summary(samples):
    ordered = sorted(samples)
    return dict(n=len(ordered), **{
        name:round(ordered[ceil(len(ordered)*pct/100)-1],6)
        for name,pct in [('p50',50),('p95',95),('p99',99),('max',100)]})


def run(mode, count, warmup, raw=False, diagnose=False):
    probe = None
    if diagnose:
        from exit_probe import ExitProbe
        probe = ExitProbe()
    values = defaultdict(list)
    starts = {}
    finished = {}
    original = Lane.entry

    def measured(lane, order, pair_id, dry_run, fault):
        if dry_run:
            return original(lane,order,pair_id,dry_run,fault)
        starts[order.account_id] = time.monotonic_ns()
        result = original(lane,order,pair_id,dry_run,fault)
        finished[order.account_id] = time.monotonic_ns()
        return result

    with (probe.instrument() if probe else nullcontext()), tempfile.TemporaryDirectory() as path, patch.object(Lane,'entry',measured):
        store = Store(path)
        accounts, mt5 = Accounts(store), MT5(store)
        try:
            for role, login in [('PROP','1'),('PERSONAL','2')]:
                mt5.terminal('create',role)
                mt5.terminal('start',role)
                accounts.add(role, login, 'SIM')
                accounts.assign(role, role)
                accounts.algo(role,True)
            unit = Coordinator(store)
            wal = Path(path)/'simulator.sqlite-wal'
            peak = 0
            process_peak = 1
            thread_peak = 1
            tasks = Path('/proc/self/task')
            with (unit.lanes() if mode=='warm' else nullcontext()) as lanes:
                for i in range(-warmup,count):
                    if i==0:
                        start_utc = datetime.now(timezone.utc).isoformat()
                        cpu, wall = time.process_time(),time.monotonic()
                        wal_start = wal.stat().st_size
                    key = 'bench-'+str(i)
                    orders = [OrderIntent(key+':'+role.lower(),role,'EURUSD',side,'.1','50','100','cash',time.time()+60)
                              for role,side in [('PROP','buy'),('PERSONAL','sell')]]
                    starts.clear()
                    finished.clear()
                    t0 = time.monotonic_ns()
                    result = unit.run(key,orders,lanes=lanes)
                    t1 = time.monotonic_ns()
                    if result['status']!='paired' or len(finished)!=2:
                        raise RuntimeError('Entry not confirmed')
                    mt5.close_position('PROP','SIM:'+key+':prop',key+':external')
                    if probe:
                        probe.begin()
                    t2 = time.monotonic_ns()
                    closed = unit.reconcile(key,lanes=lanes)
                    t3 = time.monotonic_ns()
                    if probe:
                        probe.end(i)
                    if closed['status']!='completed' or mt5.positions():
                        raise RuntimeError('Expected confirmed follower exit')
                    if i<0:
                        continue
                    values['entry_end_to_end'].append((t1-t0)/1e6)
                    values['dispatch_and_receipt'].append(result['dispatch_ms'])
                    values['lane_start_skew'].append(abs(starts['PROP']-starts['PERSONAL'])/1e6)
                    for role in starts:
                        values[role.lower()+'_lane'].append((finished[role]-starts[role])/1e6)
                    values['follower_reconcile'].append((t3-t2)/1e6)
                    for name,ms in result.get('latency_ms',{}).items():
                        values['internal_'+name].append(ms)
                    peak = max(peak,wal.stat().st_size)
                    if i%25==0 or i==count-1:
                        threads = list(tasks.iterdir())
                        thread_peak = max(thread_peak,len(threads))
                        children = set()
                        for task in threads:
                            try:
                                children.update((task/'children').read_text().split())
                            except FileNotFoundError:
                                pass
                        process_peak = max(process_peak,1+len(children))
                elapsed = time.monotonic()-wall
                usage = time.process_time()-cpu
                resources = dict(cpu_s=usage,wall_s=elapsed,cpu_percent=100*usage/elapsed,
                    peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    threads_end=len(os.listdir(tasks)),threads_sampled=thread_peak,processes_sampled=process_peak,
                    wal_start_bytes=wal_start,wal_peak_sampled_bytes=peak,wal_end_bytes=wal.stat().st_size,
                    db_bytes=(Path(path)/'simulator.sqlite').stat().st_size)
        finally:
            store.close()
    report = dict(backend='simulator',version=__version__,mode=mode,n=count,warmup=warmup,
                  python=platform.python_version(),sqlite=sqlite3.sqlite_version,platform=platform.platform(),
                  started_utc=start_utc,resources=resources,
                  milliseconds={k:summary(v) for k,v in values.items()})
    if probe:
        report['slowest_exit'] = probe.worst
    if raw:
        report['samples_ms'] = values
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=('cold','warm'),default='warm')
    parser.add_argument('--count',type=int,default=100)
    parser.add_argument('--warmup',type=int,default=5)
    parser.add_argument('--diagnose',action='store_true')
    parser.add_argument('--raw',action='store_true')
    args = parser.parse_args()
    if args.count<1 or args.warmup<0:
        parser.error('Require positive count and nonnegative warmup')
    print(json.dumps(run(**vars(args)),indent=2,allow_nan=False))


if __name__ == '__main__':
    main()
