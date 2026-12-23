"""Aggregate recorded V2 timings from a local read-only snapshot. No MT5 connection."""
import argparse
from collections import defaultdict
import json
from math import isfinite
from pathlib import Path

from linux_mt5.units.data import report_snapshot
from pair_latency import summary


def report(home, run_id=None):
    counts = defaultdict(int)
    values = defaultdict(lambda:defaultdict(list))
    with report_snapshot(home) as db:
        for row in db.execute("SELECT value FROM states WHERE key LIKE 'pair:%'"):
            pair = json.loads(row[0])
            if pair.get('protocol')!=2 or (run_id and pair.get('chain',{}).get('run_id')!=run_id):
                continue
            routes = pair['payload'].get('routing',['broker','broker'])
            group = '/'.join(routes)+'/'+pair['status']
            counts[group] += 1
            timing = dict(pair.get('latency_ms',{}),dispatch=pair.get('dispatch_ms'))
            for field,value in timing.items():
                if type(value) in (float,int) and isfinite(value):
                    values[group][field].append(value)
    return {group:dict(pairs=count,milliseconds={k:summary(v) for k,v in values[group].items()})
            for group,count in counts.items()}


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home',type=Path,required=True)
    parser.add_argument('--backend',choices=['simulator','mt5'],required=True)
    parser.add_argument('--run-id')
    args = parser.parse_args()
    home = args.home/'broker' if args.backend=='mt5' else args.home
    print(json.dumps(dict(backend=args.backend,source='local-ledger',groups=report(home,args.run_id)),indent=2))
