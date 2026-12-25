"""Measure in-process management adaptation separately from broker and subprocess."""
import argparse
import json
import resource
import time

from pair_latency import summary
from linux_mt5.management.accounts import observe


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


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--count',type=int,default=5000)
    p.add_argument('--mode',choices=('fixture','management'),required=True)
    a=p.parse_args()
    if a.count<1:p.error('count must be positive')
    print(json.dumps(run(a.count,a.mode)))
