"""Reproducible bounded history/report benchmark on temporary fixture journals."""
import json
from pathlib import Path
import resource
import tempfile
import time
from unittest.mock import patch

from linux_mt5.management import monitoring, system
from linux_mt5.units.data import Store


def main():
    with tempfile.TemporaryDirectory() as tmp:
        home=Path(tmp)
        for folder in ('profile-local','broker'):
            db=Store(home/folder)
            try:
                for index in range(1000):
                    db.set_state('pair:'+str(index),dict(protocol=2,request_id=str(index),
                        chain={'run_id':'fixture','phase':1,'number':index},
                        status='completed',dispatch_ms=2.0,
                        observed=[dict(closed=True,net='12.50'),dict(closed=True,net='-3.00')]))
            finally:
                db.close()
        with patch.object(system,'STATE',home):
            for name in ('history','reports'):
                samples=[]
                start=time.monotonic()
                cpu=time.process_time()
                for _ in range(200):
                    tick=time.perf_counter_ns()
                    result=getattr(monitoring,name)()
                    samples.append((time.perf_counter_ns()-tick)/1e6)
                    if name=='history':
                        assert len(result['local']['items'])==len(result['broker']['items'])==100
                    else:
                        assert result['sources']['local']['sampled_pairs']==100
                wall=time.monotonic()-start
                print(json.dumps(dict(operation=name, milliseconds=monitoring.latency_summary(samples),
                    wall_s=wall,cpu_percent=100*(time.process_time()-cpu)/wall,
                    peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    scope='temporary fixture; not broker or VPS latency')))


if __name__=='__main__':
    main()
