"""Pure timestamp and clock policy; also embedded in the isolated Windows worker."""
import math
import statistics

TM_DEFAULTS = dict(evidence_ttl=300, offset_ttl=180, max_clock_error=1.0,
                   max_uncertainty=.5, max_step=.5, max_tick_age=15.0,
                   max_future=2.0, max_roundtrip=2.0, min_samples=3, min_span=10.0)


def tm_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def tm_offset(value):
    if type(value) is not int or not -840 <= value <= 840:
        raise ValueError('TICK_OFFSET_INVALID')
    return value


def tm_thresholds(overrides=None):
    if overrides is not None and (not isinstance(overrides, dict) or set(overrides) - set(TM_DEFAULTS)):
        raise ValueError('CLOCK_POLICY_INVALID')
    result = dict(TM_DEFAULTS, **(overrides or {}))
    if not all(tm_number(v) and v > 0 for v in result.values()):
        raise ValueError('CLOCK_POLICY_INVALID')
    if not (type(result['min_samples']) is int and 3 <= result['min_samples'] <= 20
            and result['min_span'] < result['offset_ttl'] <= 3600
            and result['evidence_ttl'] <= 3600 and result['max_clock_error'] <= 5
            and result['max_uncertainty'] <= 2 and result['max_step'] <= 2
            and result['max_tick_age'] <= 60 and result['max_future'] <= 5
            and result['max_roundtrip'] <= 10):
        raise ValueError('CLOCK_POLICY_INVALID')
    return result


def tm_profile(entry):
    options = entry.get('time_manager', {})
    if not isinstance(options, dict) or set(options) - {'offset_mode','automatic_detection','offset_validation','tick_source','history_source','manual_history_offset_minutes'}:
        raise ValueError('TIME_PROFILE_INVALID')
    offset = tm_offset(entry.get('tick_offset_minutes', 0))
    mode = options.get('offset_mode', 'manual')
    auto = options.get('automatic_detection', False)
    validation = options.get('offset_validation', True)
    source = options.get('tick_source', 'broker_shifted' if offset else 'utc_epoch')
    history = options.get('history_source','unknown')
    manual_offset = tm_offset(options.get('manual_history_offset_minutes',offset))
    if (mode != 'manual' or type(auto) is not bool or type(validation) is not bool
            or history not in ('unknown','utc_epoch')
            or source not in ('utc_epoch','broker_shifted') or source == 'utc_epoch' and offset != 0):
        raise ValueError('TIME_PROFILE_INVALID')
    return dict(offset_mode=mode, offset_minutes=offset if 'tick_offset_minutes' in entry else None,
                effective_offset_minutes=offset, initial_candidate_minutes=120,
                automatic_detection=auto, offset_validation=validation, tick_source=source,
                history_source=history, manual_history_offset_minutes=manual_offset)


def tm_epoch(value, unit, source, offset=0):
    """Normalize once from an explicitly tagged source; reject wrong unit/era."""
    tm_offset(offset)
    if unit not in ('s','ms') or source not in ('utc_epoch','broker_shifted','normalized_utc'):
        raise ValueError('TIME_SOURCE_INVALID')
    if not tm_number(value) or unit == 'ms' and type(value) is not int:
        raise ValueError('TIMESTAMP_MISSING' if value is None or value == 0 else 'TIMESTAMP_UNIT_INVALID')
    seconds = value / (1000 if unit == 'ms' else 1)
    if not 946684800 <= seconds < 4102444800:
        raise ValueError('TIMESTAMP_UNIT_INVALID')
    if source in ('utc_epoch','normalized_utc') and offset != 0:
        raise ValueError('TIME_DOUBLE_NORMALIZATION')
    return seconds - (offset * 60 if source == 'broker_shifted' else 0)


def tm_tick(raw, millis, now, profile, thresholds):
    offset = profile['effective_offset_minutes']
    report = dict(timestamp_source=profile['tick_source'], raw_timestamp=raw if tm_number(raw) else None,
                  raw_timestamp_ms=millis if tm_number(millis) else None,
                  configured_offset=profile['offset_minutes'], effective_offset=offset,
                  normalized_utc=None, raw_tick_age=None, adjusted_tick_age=None, validation_status='invalid')
    try:
        if not tm_number(raw) or type(millis) is not int or millis <= 0 or raw <= 0:
            raise ValueError('TIMESTAMP_MISSING')
        utc = tm_epoch(raw, 's', profile['tick_source'], offset)
        precise = tm_epoch(millis, 'ms', profile['tick_source'], offset)
        if int(raw) != raw or millis // 1000 != raw:
            raise ValueError('TIMESTAMP_UNIT_INVALID')
        report.update(normalized_utc=precise, raw_tick_age=now-millis/1000,
                      adjusted_tick_age=now-precise)
        age = report['adjusted_tick_age']
        if age < -thresholds['max_future']:
            reason = 'TICK_FUTURE'
        elif age > thresholds['max_tick_age']:
            reason = 'TICK_STALE'
        else:
            reason = None
        report.update(validation_status='valid' if reason is None else 'invalid', blocking_reason=reason)
    except ValueError as exc:
        report['blocking_reason'] = str(exc)
    return report


def tm_clock(evidence, observation, thresholds):
    result = dict(clock_health='unknown', evidence_age=None, blocking_reason='CLOCK_EVIDENCE_MISSING',
                  vps_utc=observation['wall'], source=None, evidence_kind=None)
    if not evidence or not observation['boot'] or evidence.get('boot') != observation['boot']:
        return result
    age = observation['mono'] - evidence['mono']
    drift = observation['wall'] - evidence['wall'] - age
    result.update(evidence_age=age, source=evidence['source'], clock_error=evidence['error'],
                  uncertainty=evidence['uncertainty'], discontinuity=drift,
                  evidence_kind='operator_attested_independent_reference')
    if evidence.get('revoked') or age < 0 or abs(drift) > thresholds['max_step']:
        result.update(clock_health='unsafe', blocking_reason='CLOCK_DISCONTINUITY')
    elif age >= thresholds['evidence_ttl']:
        result.update(clock_health='stale', blocking_reason='CLOCK_EVIDENCE_STALE')
    elif evidence['uncertainty'] > thresholds['max_uncertainty']:
        result.update(clock_health='degraded', blocking_reason='CLOCK_UNCERTAINTY')
    elif abs(evidence['error']) + evidence['uncertainty'] > thresholds['max_clock_error']:
        result.update(clock_health='unsafe', blocking_reason='CLOCK_ERROR')
    else:
        result.update(clock_health='healthy', blocking_reason=None)
    return result


def tm_samples(samples, thresholds):
    """Suggest only after increasing distinct timestamps and sufficient elapsed span."""
    result = dict(validation_status='insufficient', suggested_offset=None, seasonal_change_possible=False)
    if len(samples) < thresholds['min_samples']:
        return result
    ordered = sorted(samples, key=lambda x:x['mono'])
    if (ordered[-1]['mono']-ordered[0]['mono'] < thresholds['min_span']
            or any(b['raw_timestamp_ms'] <= a['raw_timestamp_ms'] or b['mono'] <= a['mono']
                   for a,b in zip(ordered, ordered[1:]))):
        return result
    candidates = [round(-s['raw_tick_age']/60) for s in ordered if s.get('raw_tick_age') is not None]
    if len(candidates) != len(ordered) or len(set(candidates)) != 1 or not -840 <= candidates[0] <= 840:
        return dict(result, validation_status='mismatch')
    candidate = candidates[0]
    if not all(-thresholds['max_future'] <= s['raw_tick_age']+candidate*60 <= thresholds['max_tick_age'] for s in ordered):
        return dict(result, validation_status='mismatch')
    configured = ordered[-1]['effective_offset']
    match = all(s['validation_status']=='valid' for s in ordered)
    return dict(validation_status='validated' if match else 'mismatch', suggested_offset=candidate,
                seasonal_change_possible=not match and abs(candidate-configured)==60)
