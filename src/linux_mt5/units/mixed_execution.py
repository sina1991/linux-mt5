"""One durable internal cash lane and one authenticated broker lane, in role order."""
from contextlib import contextmanager

from ..contracts import require
from ..bridge.executor import BrokerExecutor
from ..bridge.time_manager import TimeManager
from .lane import Lane
from .local_execution import LocalExecution, LocalLane


class MixedExecution:
    def __init__(self, bridge, local_store, ticket, aliases, feed, permitted):
        self.bridge, self.store = bridge, bridge.store
        records = {a:v for a,v in ticket['accounts'].items() if a.startswith('local:')}
        require(len(records)==1 and local_store and callable(feed),
                'PROFILE_ROUTE','Mixed execution needs one durable cash account and feed.')
        self.local_id = next(iter(records))
        self.aliases = aliases
        self.routing = tuple('local' if a==self.local_id else 'broker' for a in aliases)
        self.broker_id = aliases[self.routing.index('broker')]
        self.feed = feed
        self.owner = ticket['run_id']
        self.local = LocalExecution(local_store,records,ticket['market_identity'],ticket['risk_percent'],
                                    reservation_store=self.store,owner=self.owner)
        self.local.entry_permitted = permitted
        self.executor = BrokerExecutor(bridge)

    def identity(self, account):
        return self.local.identity(account) if account==self.local_id else self.executor.identity(account)

    def entry_guard(self):
        self.local.entry_guard()
        TimeManager(self.bridge).entry_guard(self.broker_id,'XAUUSD')

    def idle(self, account):
        if account==self.local_id:
            self.local.idle(account)
        else:
            require(account==self.broker_id and not self.store.db.execute(
                "SELECT 1 FROM broker_jobs WHERE account=? AND state NOT IN ('closed','rejected','cancelled')",
                (account,)).fetchone(),'ACCOUNT_BUSY','Unresolved broker job.')

    def refresh(self, pending):
        try:
            self.local.update_market(self.feed())
        except Exception:
            self.local.market = None
            if not pending:
                raise
            # Reconcile the broker even when local marks are unavailable.

    @contextmanager
    def lanes(self):
        broker = Lane(self.store,self.bridge)
        try:
            yield [LocalLane(self.local) if mode=='local' else broker for mode in self.routing]
        finally:
            broker.close()

    def claim(self):
        store = self.local.store
        key = 'mixed-owner:'+self.local_id
        with store.transaction():
            previous = store.state(key)
            require(previous in (None,self.owner),'ACCOUNT_RESERVED','Cash lane already reserved.')
            if previous is None:
                require(not store.state('local-account:'+self.local_id)['open_request']
                        and not store.state('mixed-release:'+self.owner),
                        'ACCOUNT_BUSY','Internal ledger requires review.')
                store.set_state(key,self.owner)
            self.local.owner = self.owner


def release_cash(store,account,owner,ack):
    """Retry after the Core ack commits but before the cash ledger commits."""
    key = 'mixed-release:'+owner
    prior = store.state(key)
    if prior is not None:
        require(prior==[account,ack],'PROFILE_PUBLICATION_UNVERIFIED','Conflicting cash release.')
        return
    require(store.state('mixed-owner:'+account)==owner
            and store.state('local-account:'+account)['open_request'] is None,
            'ACCOUNT_RESERVED','Cash ownership changed.')
    store.set_state('mixed-owner:'+account,None)
    store.set_state(key,[account,ack])
