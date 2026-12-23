"""Time evidence cache, per-account configuration and read-only timestamp diagnostics."""
import hashlib
import json
from ..contracts import require, TradeError
from ..units.data import encode
from .clock_observation import ClockObservation
from .time_policy import tm_number, tm_epoch, tm_offset, tm_thresholds, tm_profile, tm_clock, tm_tick, tm_samples
from .startup import managed_attachment
from .evidence import time_rejected

CLOCK_KEY = 'time:clock:v1'


class TimeManager:
    def __init__(self, bridge, clock=None):
        self.bridge, self.store = bridge, bridge.store
        self.clock = clock or ClockObservation()
        self.thresholds = tm_thresholds(bridge.config.get('clock_policy'))

    def status(self, observation=None):
        observation = self.clock.observe() if observation is None else observation
        evidence = self.store.state(CLOCK_KEY)
        result = tm_clock(evidence, observation, self.thresholds)
        if evidence and result['blocking_reason']=='CLOCK_DISCONTINUITY' and not evidence.get('revoked'):
            with self.store.transaction():
                if self.store.state(CLOCK_KEY)==evidence:
                    self.store.set_state(CLOCK_KEY,dict(evidence,revoked=True))
        return result

    def attest(self, reference_utc, uncertainty, source):
        """Operator-provided independent UTC measurement, including measurement delay."""
        require(tm_number(uncertainty) and uncertainty >= 0 and isinstance(source,str) and 0 < len(source) <= 128,
                'CLOCK_EVIDENCE_INVALID', 'Supply reference uncertainty and provenance.')
        tm_epoch(reference_utc,'s','utc_epoch')
        obs = self.clock.observe()
        require(bool(obs['boot']), 'BOOT_ID_UNAVAILABLE', 'Cannot bind evidence to this boot.')
        evidence = dict(obs, reference_utc=reference_utc, uncertainty=uncertainty,
                        error=obs['wall']-reference_utc, source=source)
        with self.store.transaction():
            self.store.set_state(CLOCK_KEY,evidence)
            self.store.event('time.clock_attested', evidence)
        return self.status(obs)

    def account(self, alias):
        entry = self.bridge.config['accounts'].get(alias)
        require(entry is not None,'ACCOUNT_NOT_FOUND','Unknown configured account.')
        return entry, tm_profile(entry)

    def key(self, alias, symbol, entry, profile):
        identity = [alias,entry.get('login'),entry.get('server'),entry.get('terminal'),entry.get('time_revision',0),profile,symbol]
        return 'time:offset:v1:'+hashlib.sha256(encode(identity).encode()).hexdigest()

    def offset(self, alias, minutes, *, automatic_detection=None, validation=None, history_source=None, manual_history_offset=None):
        require(type(minutes) is int and -840 <= minutes <= 840,'TICK_OFFSET_INVALID','Offset must be integer minutes from -840 to 840.')
        entry, profile = self.account(alias)
        # Existing metadata update is atomic; no broker calls or terminal changes.
        from ..units.reservations import check_reservation
        with self.bridge.settings.edit() as data:
            check_reservation(self.store,alias,None)
            if self.store.db.execute("SELECT 1 FROM sqlite_master WHERE name='broker_jobs'").fetchone():
                require(not self.store.db.execute("SELECT 1 FROM broker_jobs WHERE account=? AND state IN ('unknown','review','filled')",(alias,)).fetchone(),
                        'ACCOUNT_BUSY','Reconcile managed orders before changing time configuration.')
            for row in self.store.db.execute('SELECT payload,result FROM broker_requests'):
                if json.loads(row['payload']).get('account_id')==alias:
                    result = json.loads(row['result'])
                    require(result.get('state') in ('filled','closed') or time_rejected(result),
                            'ACCOUNT_UNRESOLVED','Resolve uncertain transport operations before changing time configuration.')
            target = data['accounts'][alias]
            target['tick_offset_minutes'] = minutes
            options = dict(target.get('time_manager',{}), offset_mode='manual',
                           tick_source='broker_shifted' if minutes else 'utc_epoch',
                           manual_history_offset_minutes=profile['manual_history_offset_minutes'])
            if history_source is not None:
                options['history_source'] = history_source
            if manual_history_offset is not None:
                options['manual_history_offset_minutes'] = tm_offset(manual_history_offset)
            if automatic_detection is not None:
                options['automatic_detection'] = automatic_detection
            if validation is not None:
                options['offset_validation'] = validation
            target['time_manager'] = options
            target['time_revision'] = target.get('time_revision',0)+1
        self.bridge.config = self.bridge.settings.data
        # Revision is per account; other accounts retain their independent evidence.
        with self.store.transaction():
            self.store.event('time.offset_configured',dict(account_id=alias,offset_minutes=minutes))
        return self.show(alias)

    def samples(self, alias, symbol, observation):
        entry, profile = self.account(alias)
        samples = self.store.state(self.key(alias,symbol,entry,profile),[])
        evidence = self.store.state(CLOCK_KEY) or {}
        return [s for s in samples if s['boot']==observation['boot'] and s.get('clock_mono')==evidence.get('mono')
                and 0 <= observation['mono']-s['mono'] < self.thresholds['offset_ttl']
                and abs(observation['wall']-s['wall']-(observation['mono']-s['mono'])) <= self.thresholds['max_step']]

    def show(self, alias, symbol='XAUUSD'):
        obs = self.clock.observe()
        _, profile = self.account(alias)
        samples = self.samples(alias,symbol,obs)
        result = tm_samples(samples,self.thresholds)
        clock = self.status(obs)
        entry, profile = self.account(alias)
        reason = clock['blocking_reason'] or ('OFFSET_VALIDATION_DISABLED' if not profile['offset_validation'] else
                  'HISTORY_TIME_UNVERIFIED' if entry.get('daily_rules') and profile['history_source']!='utc_epoch' else
                  None if result['validation_status']=='validated' else 'OFFSET_UNVERIFIED')
        latest = self.store.state(self.key(alias,symbol,entry,profile)+':diagnostic',{})
        return dict(profile, account_id=alias,symbol=symbol, **clock, offset_evidence_age=obs['mono']-samples[-1]['mono'] if samples else None,
                    timestamp_source=profile['tick_source'], broker_timestamp=latest.get('raw_timestamp'),
                    raw_timestamp_ms=latest.get('raw_timestamp_ms'), observation_reason=latest.get('blocking_reason'),
                    diagnostic_age=obs['mono']-latest['mono'] if latest and latest['boot']==obs['boot'] else None,
                    normalized_utc_timestamp=latest.get('normalized_utc'),
                    raw_tick_age=latest.get('raw_tick_age'), adjusted_tick_age=latest.get('adjusted_tick_age'),
                    validation_status=result['validation_status'], suggested_offset=result['suggested_offset'] if profile['automatic_detection'] else None,
                    seasonal_change_possible=result['seasonal_change_possible'], samples=len(samples),
                    entry_blocking_reason=reason)

    def validate(self, alias, symbol='XAUUSD'):
        entry, profile = self.account(alias)
        # Only a managed terminal is eligible for the read-only sample.
        with managed_attachment(self.bridge,entry) as expected:
            before = self.clock.observe()
            raw = self.bridge.request(alias,'time_tick',{'symbol':symbol},expected_process=expected)
            after = self.clock.observe()
            require(raw.get('state')=='time_tick','TIME_SAMPLE_UNAVAILABLE','No verified timestamp response.')
            elapsed = after['mono']-before['mono']
            require(before['boot']==after['boot'] and 0 <= elapsed <= self.thresholds['max_roundtrip']
                    and abs(after['wall']-before['wall']-elapsed) <= self.thresholds['max_step'],
                    'CLOCK_DISCONTINUITY','Clock or observation interval changed.')
            report = tm_tick(raw.get('time'),raw.get('time_msc'),after['wall'],profile,self.thresholds)
            key = self.key(alias,symbol,entry,profile)
            health = self.status(after)
            clock_evidence = self.store.state(CLOCK_KEY)
            samples = self.samples(alias,symbol,after)
            # Observations never change configuration. Invalid/new seasonal series
            # replace prior validation immediately; duplicate quotes add no evidence.
            if health['clock_health']=='healthy' and profile['offset_validation'] and clock_evidence:
                if report.get('raw_tick_age') is None or (samples and raw['time_msc'] < samples[-1]['raw_timestamp_ms']):
                    samples = []
                else:
                    if samples and (report['validation_status'] != samples[-1]['validation_status']
                            or round(-report['raw_tick_age']/60) != round(-samples[-1]['raw_tick_age']/60)):
                        samples = []
                    if not samples or raw['time_msc'] > samples[-1]['raw_timestamp_ms']:
                        samples = (samples+[dict(report,**after,clock_mono=clock_evidence['mono'])])[-20:]
            else:
                samples = []
            with self.store.transaction():
                if self.store.state(CLOCK_KEY) != clock_evidence:
                    samples = []
                self.store.set_state(key,samples)
                self.store.set_state(key+':diagnostic',dict(report,**after))
            return dict(self.show(alias,symbol), observation=report, roundtrip_seconds=elapsed)

    def suggest(self, alias, symbol='XAUUSD'):
        result = self.show(alias,symbol)
        # Explicit request permits a suggestion even when background detection is off.
        if result['clock_health']=='healthy':
            result.update(tm_samples(self.samples(alias,symbol,self.clock.observe()),self.thresholds))
        else:
            result['suggested_offset']=None
        result['automatic_change']=False
        return result

    def require_clock(self):
        health = self.status()
        require(health['clock_health']=='healthy',health['blocking_reason'] or 'CLOCK_UNVERIFIED',
                'New entries require current UTC evidence.')
        return health

    def entry_guard(self, alias, symbol):
        require(isinstance(symbol,str) and bool(symbol),'INVALID_SYMBOL','A timestamp-validated symbol is required.')
        obs = self.clock.observe()
        entry, profile = self.account(alias)
        evidence = self.store.state(CLOCK_KEY)
        health = self.status(obs)
        require(health['clock_health']=='healthy', health['blocking_reason'] or 'CLOCK_UNVERIFIED','New entries require current UTC evidence.')
        require(profile['offset_validation'],'OFFSET_VALIDATION_DISABLED','New entries require offset validation.')
        require(not entry.get('daily_rules') or profile['history_source']=='utc_epoch',
                'HISTORY_TIME_UNVERIFIED','Daily risk requires explicitly verified UTC-native deal history.')
        samples = self.samples(alias,symbol,obs)
        require(tm_samples(samples,self.thresholds)['validation_status']=='validated',
                'OFFSET_UNVERIFIED','Validate fresh advancing ticks for this account and symbol.')
        require(self.store.state(CLOCK_KEY)==evidence,'CLOCK_EVIDENCE_STALE','Clock evidence changed during validation.')
        remaining = min(self.thresholds['evidence_ttl']-(obs['mono']-evidence['mono']),
                        self.thresholds['offset_ttl']-(obs['mono']-samples[0]['mono']))
        require(remaining>0,'CLOCK_EVIDENCE_STALE','Time evidence expired.')
        return dict(profile=profile,thresholds=self.thresholds,issued_utc=obs['wall'],
                    expires_utc=obs['wall']+remaining)
