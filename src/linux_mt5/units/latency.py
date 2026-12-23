"""Per-call timing only. No account data, wall-clock subtraction or execution policy."""
from contextvars import ContextVar
from math import isfinite
from time import monotonic_ns

_active = ContextVar('lane_measurements', default=None)


def ms(start):
    return (monotonic_ns()-start)/1_000_000


def measure(sample, operation, *args):
    token = _active.set(sample)
    start = monotonic_ns()
    sample['start_ns'] = start
    try:
        return operation(*args)
    finally:
        sample['lane'] = ms(start)
        _active.reset(token)


def risk(start):
    sample = _active.get()
    if sample is not None:
        sample['risk'] = ms(start)


def worker_call(call, request, timeout):
    sample = _active.get()
    if sample is None:
        return call(request, timeout=timeout)
    started = monotonic_ns()
    sample['worker_start_ns'] = started
    try:
        result = call(request, timeout=timeout)
    finally:
        sample['worker_wait'] = ms(started)
    if isinstance(result,dict):
        for key, name in (('tick_read_ms','tick_read'),('duration_ms','order_send'),
                          ('confirm_ms','confirmation'),('worker_ms','worker')):
            value = result.get(key)
            if type(value) in (float,int) and 0 <= value < 1e12 and isfinite(value):
                sample[name] = value
    return result


def summarize(lanes, indices, origin, prefix=''):
    """Compare only timestamps taken in the coordinator process."""
    result = {}
    starts = {'start_ns':[], 'worker_start_ns':[]}
    for i in indices:
        sample = getattr(lanes[i], 'timing', {})
        role = ('prop','personal')[i]
        for field,value in sample.items():
            if field in starts:
                if value < origin:
                    continue
                starts[field].append(value)
                field = 'lane_start' if field=='start_ns' else 'worker_start'
                value = (value-origin)/1e6
            result[prefix+role+'_'+field] = value
    for field,name in [('start_ns','lane_skew'),('worker_start_ns','worker_skew')]:
        if len(starts[field])==2:
            result[prefix+name] = abs(starts[field][0]-starts[field][1])/1e6
    return result
