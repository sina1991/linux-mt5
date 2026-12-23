"""Opt-in attribution for the slowest simulator reconciliation. No broker imports."""
import gc
import time
from contextlib import contextmanager
from unittest.mock import patch

from linux_mt5.units.data import Store
from linux_mt5.units.lane import Lane


class ExitProbe:
    def __init__(self):
        self.current = None
        self.worst = {}

    def begin(self):
        self.current = []
        self.cpu = time.process_time_ns()
        self.start = time.monotonic_ns()

    def end(self, iteration):
        elapsed = time.monotonic_ns()-self.start
        spans, self.current = self.current, None
        if iteration >= 0 and elapsed > self.worst.get('wall_ns',0):
            self.worst = dict(iteration=iteration, wall_ns=elapsed,
                              process_cpu_ns=time.process_time_ns()-self.cpu, spans=spans)

    def span(self, name, start):
        if self.current is not None and start >= self.start:
            self.current.append(dict(name=name,offset_ns=start-self.start,elapsed_ns=time.monotonic_ns()-start))

    @contextmanager
    def instrument(self):
        invoke, transaction = Lane.invoke, Store._transaction
        def call(lane, op, *args):
            start = time.monotonic_ns()
            try:
                return invoke(lane, op, *args)
            finally:
                self.span(op,start)

        @contextmanager
        def write(store):
            start = time.monotonic_ns()
            with transaction(store):
                self.span('begin',start)
                body = time.monotonic_ns()
                yield
                self.span('write',body)
                commit = time.monotonic_ns()
            self.span('commit',commit)

        def collect(phase, info):
            if phase == 'start':
                self.gc_start = time.monotonic_ns()
            elif hasattr(self,'gc_start'):
                self.span('gc',self.gc_start)

        gc.callbacks.append(collect)
        try:
            with patch.object(Lane,'invoke',call), patch.object(Store,'_transaction',write):
                yield
        finally:
            gc.callbacks.remove(collect)
