"""Warm two-pipe round trips to an isolated local echo process. No MT5 runtime."""
import argparse
import json
import sys
import time
from contextlib import closing

from linux_mt5.bridge.transport import TerminalWorker
from pair_latency import summary


def run(count):
    samples = []
    with closing(TerminalWorker([sys.executable])) as worker:
        worker.source = """import sys
def serve():
    for line in sys.stdin.buffer:
        sys.stdout.buffer.write(line)
        sys.stdout.buffer.flush()
"""
        for i in range(-10,count):
            payload = dict(sequence=i,padding='x'*256)
            start = time.monotonic_ns()
            response = worker.call(payload)
            elapsed = (time.monotonic_ns()-start)/1e6
            if payload != response:
                raise RuntimeError('Echo mismatch')
            if i>=0:
                samples.append(elapsed)
    return dict(backend='local_echo',milliseconds=summary(samples))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count',type=int,default=5000)
    args = parser.parse_args()
    if args.count < 1:
        parser.error('count must be positive')
    print(json.dumps(run(args.count)))
