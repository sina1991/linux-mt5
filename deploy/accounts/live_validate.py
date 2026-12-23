"""Read-only bounded latency, persistence and credential re-authentication checks."""
import time,statistics
from credential_run import verify
from profiles import require

def summary(values):
    ordered=sorted(values)
    return {'samples':len(values),'minimum_ms':round(min(values),3),
            'median_ms':round(statistics.median(values),3),
            'p95_ms':round(ordered[max(0,__import__('math').ceil(.95*len(values))-1)],3),
            'maximum_ms':round(max(values),3)}

def benchmark(b,p):
    start=time.perf_counter();initial=verify(b,p);cold=(time.perf_counter()-start)*1000
    worker=b.workers[p['terminal']];pid=worker.process.pid
    probes=[];queries=[];samples=[];pids=[]
    for _ in range(10):
        start=time.perf_counter();observed=verify(b,p);probes.append((time.perf_counter()-start)*1000)
        start=time.perf_counter()
        spec=b.request(p['alias'],'configuration',{'symbol':'XAUUSD','volume':.01,'tick_offset_minutes':b.config['accounts'][p['alias']].get('tick_offset_minutes',0)})
        queries.append((time.perf_counter()-start)*1000)
        samples.append({'observed_unix':time.time(),'tick_time':spec.get('tick_time'),
                        'tick_time_msc':spec.get('tick_time_msc'),'bid':spec.get('bid'),
                        'ask':spec.get('ask'),'raw_age_s':spec.get('raw_age')})
        pids.append(worker.process.pid);time.sleep(.45)
    require(all(x==pid for x in pids),'WORKER_PERSISTENCE_FAILED')
    worker.close()  # Stop this Python worker only; never stop its terminal or peer.
    start=time.perf_counter();after=verify(b,p);reconnect=(time.perf_counter()-start)*1000
    new_pid=worker.process.pid;require(new_pid!=pid,'WORKER_RESTART_UNVERIFIED')
    exposure=b.request(p['alias'],'exposure')
    valid=[s for s in samples if type(s['tick_time_msc']) is int]
    offsets=[round((s['tick_time_msc']/1000-s['observed_unix'])/900)*15 for s in valid]
    consistent=len(valid)==10 and len(set(offsets))==1 and len({s['tick_time_msc'] for s in valid})>=3
    return {'ok':True,'identity':after,'cold_authentication_ms':round(cold,3),
            'warm_probe':summary(probes),'warm_symbol_query':summary(queries),
            'worker_pid_before':pid,'worker_pid_after_restart':new_pid,
            'worker_persistent_across_queries':True,'automatic_reauthentication':True,
            'restart_authentication_ms':round(reconnect,3),'exposure':exposure,
            'offset_samples':samples,'inferred_offset_minutes':offsets[0] if consistent else None,
            'offset_source':'multiple progressing live ticks compared with synchronized host UTC',
            'offset_independently_verified':False,'dry_run':True,'trading_authorized':False}
