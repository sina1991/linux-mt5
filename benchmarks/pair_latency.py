"""Measure local simulator end-to-end entry and dispatch; no broker calls."""
import statistics
import tempfile
import time
from linux_mt5.contracts import OrderIntent
from linux_mt5.units.accounts import Accounts
from linux_mt5.units.coordinator import Coordinator
from linux_mt5.units.data import Store
from linux_mt5.units.mt5 import MT5

def main():
    timings, dispatch = [], []
    with tempfile.TemporaryDirectory() as path:
        store = Store(path)
        accounts, mt5 = Accounts(store), MT5(store)
        try:
            for role, login in [('PROP','1'),('PERSONAL','2')]:
                mt5.terminal('create',role)
                mt5.terminal('start',role)
                accounts.add(role, login, 'SIM')
                accounts.assign(role, role)
                accounts.algo(role,True)
            unit = Coordinator(store)
            for i in range(50):
                key = 'bench-'+str(i)
                orders = [OrderIntent(key+':'+role.lower(),role,'EURUSD',side,'.1','50','100','cash',time.time()+60)
                          for role,side in [('PROP','buy'),('PERSONAL','sell')]]
                start = time.monotonic_ns()
                result = unit.run(key,orders)
                assert result['status'] == 'paired', result
                timings.append((time.monotonic_ns()-start)/1e6)
                dispatch.append(result['dispatch_ms'])
                assert unit.reconcile(key,close=True)['status']=='completed'
        finally:
            store.close()
    for name, samples in [('entry_end_to_end',timings),('dispatch_and_receipt',dispatch)]:
        print(f'{name} n={len(samples)} median_ms={statistics.median(samples):.3f} p95_ms={sorted(samples)[47]:.3f} max_ms={max(samples):.3f}')

if __name__ == '__main__':
    main()
