"""Concurrent simulator Pair V2 stress. No broker, credentials or network access."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from math import ceil
import os
from pathlib import Path
import platform
import resource
import tempfile
import threading
import time
import json

from linux_mt5.contracts import OrderIntent, require
from linux_mt5.units.accounts import Accounts
from linux_mt5.units.coordinator import Coordinator
from linux_mt5.units.data import Store
from linux_mt5.units.mt5 import MT5

def summary(values):
    ordered = sorted(values)
    return {name: round(ordered[ceil(len(ordered)*pct/100)-1], 6)
            for name, pct in (("p50", 50), ("p95", 95), ("p99", 99), ("max", 100))}

def prepare(home, slots):
    store = Store(home)
    accounts, terminal = Accounts(store), MT5(store)
    slot_accounts = []
    try:
        for index in range(slots):
            prop, personal = f"P{index:03d}", f"U{index:03d}"
            prop_terminal, personal_terminal = f"TP{index:03d}", f"TU{index:03d}"
            for account, login, name in ((prop, str(100000+index*2), prop_terminal),
                                         (personal, str(100001+index*2), personal_terminal)):
                terminal.terminal("create", name)
                terminal.terminal("start", name)
                accounts.add(account, login, "SIM")
                accounts.assign(account, name)
                accounts.algo(account, True)
            slot_accounts.append((prop, personal))
    finally:
        store.close()
    return slot_accounts

def run(count, concurrency):
    require(type(count) is int and count > 0, "STRESS_INPUT", "count must be positive.")
    require(type(concurrency) is int and 1 <= concurrency <= 64,
            "STRESS_INPUT", "concurrency must be from 1 to 64.")
    durations, dispatches = [], []
    failures = []
    peak_threads = [1]
    metrics_lock = threading.Lock()
    slot_locks = [threading.Lock() for _ in range(concurrency)]
    with tempfile.TemporaryDirectory(prefix="linux-mt5-pair-stress-") as directory:
        home = Path(directory)
        slots = prepare(home, concurrency)
        start = time.monotonic()
        cpu_start = time.process_time()
        def execute(index):
            slot = index % concurrency
            with slot_locks[slot]:
                prop, personal = slots[slot]
                key = f"stress-{index:08d}"
                store = Store(home)
                try:
                    coordinator = Coordinator(store)
                    orders = [
                        OrderIntent(key+":prop", prop, "EURUSD", "buy", ".10", "50", "100",
                                    "cash", time.time()+300),
                        OrderIntent(key+":personal", personal, "EURUSD", "sell", ".02", "50", "100",
                                    "cash", time.time()+300),
                    ]
                    before = time.monotonic_ns()
                    nonlocal_peak = threading.active_count()
                    with metrics_lock:
                        peak_threads[0] = max(peak_threads[0], nonlocal_peak)
                    opened = coordinator.run(key, orders)
                    require(opened.get("status") == "paired", "STRESS_ENTRY", "Simulator Pair did not confirm both legs.")
                    dispatch_ms = float(opened.get("dispatch_ms", 0))
                    closed = coordinator.reconcile(key, close=True)
                    require(closed.get("status") == "completed", "STRESS_CLOSE", "Simulator Pair did not close both legs.")
                    require(not MT5(store).positions(prop) and not MT5(store).positions(personal),
                            "STRESS_EXPOSURE", "A simulator account still has an open position.")
                    elapsed = (time.monotonic_ns()-before)/1e6
                    with metrics_lock:
                        durations.append(elapsed)
                        dispatches.append(dispatch_ms)
                    return elapsed
                finally:
                    store.close()
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = {pool.submit(execute, index): index for index in range(count)}
            for future in as_completed(futures):
                try:
                    future.result()
                except Exception as exc:
                    failures.append({"index": futures[future], "error": type(exc).__name__+": "+str(exc)})
                    if len(failures) >= 20:
                        for pending in futures:
                            pending.cancel()
                        break
        wall = time.monotonic()-start
        cpu = time.process_time()-cpu_start
        require(not failures, "STRESS_FAILED", json.dumps(failures[:5], sort_keys=True))
        require(len(durations) == count, "STRESS_COUNT", "Not all requested pair iterations completed.")
        db = home/"simulator.sqlite"
        wal = home/"simulator.sqlite-wal"
        result = {
            "backend": "simulator", "broker_verified": False, "orders_executed": False,
            "python": platform.python_version(), "platform": platform.platform(),
            "pairs": count, "account_slots": concurrency, "max_concurrent_pairs": concurrency,
            "legs": count*2, "wall_seconds": round(wall, 6), "cpu_seconds": round(cpu, 6),
            "pairs_per_second": round(count/wall, 3), "cpu_percent": round(100*cpu/wall, 2),
            "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "threads_end": threading.active_count(), "threads_peak": peak_threads[0],
            "processes_observed": 1,
            "database_bytes": db.stat().st_size,
            "wal_bytes": wal.stat().st_size if wal.exists() else 0,
            "end_to_end_ms": summary(durations), "parallel_dispatch_ms": summary(dispatches),
        }
        return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--concurrency", type=int, default=8)
    args = parser.parse_args()
    print(json.dumps(run(args.count, args.concurrency), indent=2, allow_nan=False))

if __name__ == "__main__":
    main()
