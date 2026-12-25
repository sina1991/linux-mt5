"""Measure in-process management adaptation separately from broker and subprocess."""
import argparse
import json
import resource
import time
from collections import Counter

from pair_latency import summary
from linux_mt5.management.accounts import observe
from linux_mt5.management.errors import ManagementError


def run(n,mode):
    def fixture(*_):
        return dict(ok=True,stale=False,trading_authorized=False,observed_unix=time.time(),
                    source='fixture',observed=dict(login='1',server='SIM',balance=100,equity=100,
                    currency='USD',trade_mode=0,dry_run=True,connected=True,verified=True))
    call=fixture if mode=='fixture' else lambda:observe('prop',transport=fixture)
    for _ in range(100):call()
    cpu=time.process_time();wall=time.monotonic();samples=[]
    for _ in range(n):
        start=time.perf_counter_ns()
        call()
        samples.append((time.perf_counter_ns()-start)/1e6)
    cpu=time.process_time()-cpu;wall=time.monotonic()-wall
    return dict(mode=mode,backend='in_process_fixture_not_broker',milliseconds=summary(samples),
                cpu_s=cpu,wall_s=wall,cpu_percent=cpu/wall*100,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                throughput=n/wall)


def observer_run(n,mode,role,interval):
    """Client-side only; no new login, no orders, no service/resource changes."""
    action='snapshot' if mode=='observer-snapshot' else 'status'
    samples=[];errors=Counter()
    wall=time.monotonic();cpu=time.process_time()
    for i in range(n):
        start=time.perf_counter_ns()
        try:
            observe(role,action)
        except ManagementError as error:
            errors[error.code]+=1
        else:
            samples.append((time.perf_counter_ns()-start)/1e6)
        if i+1<n:time.sleep(interval)
    cpu=time.process_time()-cpu;wall=time.monotonic()-wall
    return dict(mode=mode,backend='authenticated_observer_read_only',role=role,
                attempts=n,successes=len(samples),errors=dict(errors),
                milliseconds=summary(samples) if samples else None,
                client_cpu_s=cpu,wall_s=wall,client_cpu_percent=cpu/wall*100,
                client_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                throughput=len(samples)/wall,trading_authorized=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--count',type=int)
    p.add_argument('--mode',choices=('fixture','management','observer-snapshot','observer-live'),required=True)
    p.add_argument('--role',choices=('prop','personal'))
    p.add_argument('--interval',type=float,default=1.25)
    a=p.parse_args()
    if a.mode.startswith('observer-'):
        count=30 if a.count is None else a.count
        if not (a.role and 1<=count<=100 and 1.25<=a.interval<=60):
            p.error('Observer benchmark requires role, 1..100 samples and interval 1.25..60 seconds')
        output=observer_run(count,a.mode,a.role,a.interval)
        print(json.dumps(output));raise SystemExit(2 if output['errors'] else 0)
    count=5000 if a.count is None else a.count
    if count<1 or a.role:p.error('Fixture count must be positive; role applies to observer modes only')
    print(json.dumps(run(count,a.mode)))
