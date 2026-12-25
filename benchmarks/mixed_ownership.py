"""Measure warm dual-ledger ownership checks without market or trading operations."""
import json
from pathlib import Path
import resource
import tempfile
import time
from contextlib import closing

from linux_mt5.units.data import Store
from linux_mt5.units.reservations import check_reservation


def main():
    count=5000
    with tempfile.TemporaryDirectory() as folder, closing(Store(Path(folder)/'broker')) as core, \
            closing(Store(Path(folder)/'profile-local')) as cash:
        account='local:1'
        for alias in (account,'EXTERNAL'):
            core.set_state('profile-broker-owner:'+alias,dict(run_id='bench'))
        cash.set_state('mixed-owner:'+account,'bench')
        samples=[]
        start=time.perf_counter()
        cpu=time.process_time()
        for _ in range(count):
            t=time.perf_counter_ns()
            for alias in (account,'EXTERNAL'):
                check_reservation(core,alias,None,owner_run='bench')
            if cash.state('mixed-owner:'+account)!='bench':
                raise RuntimeError('Missing cash owner')
            samples.append((time.perf_counter_ns()-t)/1e6)
        wall=time.perf_counter()-start
        cpu=time.process_time()-cpu
        samples.sort()
        print(json.dumps(dict(samples=count,wall_s=wall,cpu_s=cpu,checks_per_s=count/wall,
                              peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                              max_ms=max(samples),percentile_ms={p:samples[(count*p+99)//100-1]
                                                               for p in (50,95,99)})))


if __name__=='__main__':
    main()
