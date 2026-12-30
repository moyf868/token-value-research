"""Offline timing scores. Times are Unix seconds, with no implicit wall clock."""


def _pair(predicted, actual, status):
    error = None if predicted is None or actual is None else actual - predicted
    return dict(predicted=predicted, actual=actual, error_s=error, status=status)


def _daily(targets, trades, end, watermark, tol):
    # Earliest compatible pair gives maximum one-to-one cardinality for a fixed
    # tolerance, as in study.py. A point never carries across the day boundary.
    final = watermark >= end - 1
    pairs = []
    j = 0

    def unmatched(t, is_target):
        closed = final or t + tol <= watermark
        if is_target:
            return _pair(t, None, 'false_alarm' if closed else 'pending')
        return _pair(None, t, 'miss' if closed else 'pending')

    for t in targets:
        while j < len(trades) and trades[j] < t - tol:
            pairs.append(unmatched(trades[j], False))
            j += 1
        if j < len(trades) and trades[j] <= t + tol:
            pairs.append(_pair(t, trades[j], 'hit'))
            j += 1
        else:
            pairs.append(unmatched(t, True))
    pairs.extend(unmatched(t, False) for t in trades[j:])
    return pairs, final


def score(model, issued, end, targets, observed, watermark, tol=60):
    """Score a saved prediction against data complete through watermark.

    Daily schedules use [issued, end). The next-event horizon instead ends at
    the first later trade or target + tol. The caller supplies observations for
    one path and an inclusive contiguous watermark. Until final, rates are
    undefined; calls and actual count all forecasts and covered observations.
    """
    if tol < 0:
        raise ValueError('Negative tolerance')
    if watermark is None:
        watermark = issued - 1
    targets = sorted(targets)
    if model == 'daily':
        if issued >= end or any(t < issued or t >= end for t in targets):
            raise ValueError('Daily targets must be in [issued, end)')
        trades = sorted({t for t in observed if issued <= t < end and t <= watermark})
        pairs, final = _daily(targets, trades, end, watermark, tol)
    elif model == 'next':
        if len(targets) != 1 or targets[0] <= issued:
            raise ValueError('Expected one next target strictly after issuance')
        t = targets[0]
        first = min((x for x in observed if issued < x <= watermark), default=None)
        if first is None:
            final = watermark >= t + tol
            pairs = [_pair(t, None, 'false_alarm' if final else 'pending')]
        else:
            final = True
            pairs = [_pair(t, first, 'hit' if abs(first - t) <= tol else 'wrong')]
    else:
        raise ValueError('Unknown forecast model: ' + str(model))

    calls = len(targets)
    actual = sum(p['actual'] is not None for p in pairs)
    hits = sum(p['status'] == 'hit' for p in pairs)
    # A wrong next prediction is both an unmatched call and an unmatched trade.
    return dict(
        calls=calls, actual=actual, hits=hits,
        false_alarms=sum(p['status'] in ('false_alarm', 'wrong') for p in pairs),
        misses=sum(p['status'] in ('miss', 'wrong') for p in pairs),
        precision=hits / calls if final and calls else None,
        recall=hits / actual if final and actual else None,
        f1=2 * hits / (calls + actual) if final and calls + actual else None,
        status='final' if final else 'pending',
        matches=pairs,
    )
