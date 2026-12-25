"""Measure warm read-only broker account ownership checks on a temporary ledger."""
import json
import resource
import tempfile
import time

from linux_mt5.units.data import Store
from linux_mt5.units.reservations import check_reservation


def main():
    count = 5000
    with tempfile.TemporaryDirectory() as path:
        store = Store(path)
        key = 'fixture-pair'
        store.set_state('profile-broker-owner:P',dict(run_id='fixture'))
        store.set_state('pair:'+key,dict(prop='P',personal='S',request_id=key,status='opening',
                                         chain=dict(run_id='fixture')))
        for held in (False,True):
            store.set_state('profile-broker-owner:P',dict(run_id='fixture') if held else None)
            samples=[]
            start=time.perf_counter()
            cpu=time.process_time()
            for _ in range(count):
                before=time.perf_counter_ns()
                check_reservation(store,'P',key)
                samples.append((time.perf_counter_ns()-before)/1e6)
            elapsed=time.perf_counter()-start
            cpu=time.process_time()-cpu
            ordered=sorted(samples)
            def percentile(p):
                return round(ordered[(count*p+99)//100-1],6)
            print(json.dumps(dict(samples=count,held=held,p50_ms=percentile(50),p95_ms=percentile(95),
                                  p99_ms=percentile(99),max_ms=max(samples),
                                  cpu_s=cpu,wall_s=elapsed,cpu_percent=cpu/elapsed*100,
                                  throughput=count/elapsed,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                                  scope='warm read-only SQLite ownership fixture')))
        store.close()


if __name__=='__main__':
    main()
