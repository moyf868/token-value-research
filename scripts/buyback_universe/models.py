"""Independent timing baselines for a single attributed channel (Python 3.9+).

Supply only verified observations in one contiguous coverage interval and use
the actual issue time, not the latest chain timestamp. Targets are seconds in
[issued, issued+DAY). A reason means abstention, not a prediction of zero.
M5 models the 24 hourly binary outcomes, never a list of point targets.
"""
from collections import defaultdict
from statistics import median

DAY = 86400
HOUR = 3600
MAX_DAYS = 14
MIN_GAP = 120  # don't tile the whole horizon with +/- 60 s forecasts


def _skip(reason):
    return dict(targets=[], reason=reason)


def _gaps(times):
    return [t - s for s, t in zip(times, times[1:])]


def _repeat(last, gap, issued):
    if gap <= MIN_GAP:
        return _skip('间隔过密，保留小时概率')
    if gap > DAY:
        return _skip('间隔超过一天')
    first = last + gap
    if first < issued:
        return _skip('已错过预期的下一笔，等待实测后重新定位')
    return dict(targets=list(range(first, issued + DAY, gap)), reason=None, gap_s=gap)


def _weighted(hist, issued):
    """Robust weighted median, using linear recency weights 1..9."""
    recent = [t for t in hist[-10:] if t >= issued - 7 * DAY]
    if len(recent) < 4:
        return _skip('近七天不足三个间隔')
    gaps = list(enumerate(_gaps(recent), 1))
    total = sum(w for w, _ in gaps)
    running = 0
    for weight, gap in sorted(gaps, key=lambda item: item[1]):
        running += weight
        if 2 * running >= total:
            break
    support = sum(w for w, g in gaps if abs(g - gap) <= max(60, gap / 10))
    if support < 0.6 * total:
        return _skip('近期周期不稳定')
    return _repeat(recent[-1], gap, issued)


def _clock(hist, issued):
    """An operator's recurring UTC 5-minute slot. Also return a point proxy
    inside the slot, so point scores can be compared at a fixed tolerance.
    """
    # Only full UTC days after the earliest observation are defensible.
    first = (hist[0] + DAY - 1) // DAY
    end = issued // DAY
    days = end - first
    if days < 5:
        return _skip('不足五个可观察的完整 UTC 日')
    buckets = defaultdict(lambda: defaultdict(list))
    count = 0
    for t in hist:
        d, offset = divmod(t, DAY)
        if first <= d < end:
            buckets[offset // 300][d].append(offset)
            count += 1
    if not buckets:
        return _skip('完整日内没有成交')
    bucket = min(buckets, key=lambda slot: (-len(buckets[slot]), slot))
    samples = buckets[bucket]
    if len(samples) < 0.6 * days or len(samples) < 0.6 * count:
        return _skip('未发现单一稳定时段')
    # Equal weight per day. The clock is applied once in the next 24 hours.
    offset = int(median([median(v) for v in samples.values()]))
    target = issued + ((offset - issued) % DAY)
    start = target // 300 * 300
    return dict(targets=[target], reason=None, gap_s=DAY,
                window_start=max(start, issued), window_end=min(start + 300, issued + DAY),
                active_days=len(samples), history_days=days)


def _contract(hist, issued, cooldown):
    """Use only a known current cooldown. Estimate small systematic execution
    delays from recent observations, never round a cooldown down or presume
    a block time specific to an unverified chain.
    """
    if isinstance(cooldown, bool) or not isinstance(cooldown, int) or cooldown <= 0:
        return _skip('无已核实的当前冷却秒数')
    gap = cooldown
    recent = _gaps(hist[-10:])
    if len(recent) >= 3:
        observed = int(median(recent) + 0.5)
        if cooldown <= observed <= cooldown + min(60, cooldown * .1):
            gap = observed
    return _repeat(hist[-1], gap, issued)


def _hourly(hist, issued):
    """Probability of at least one event per hour relative to issuance.

    Use up to 14 preceding 24h periods. No assumed zero days before the first
    event. Shrink each frequency by one virtual day at the pooled base rate.
    """
    days = min(MAX_DAYS, (issued - hist[0]) // DAY)
    if days < 3:
        return _skip('不足三个完整的 24 小时窗口')
    seen = {divmod(t - issued, DAY) for t in hist if t >= issued - days * DAY}
    occupied = {(d, offset // HOUR) for d, offset in seen}
    if len({d for d, _ in occupied}) < 2:
        return _skip('不足两个有成交的观测日')
    counts = [0] * 24
    for _, h in occupied:
        counts[h] += 1
    base = (len(occupied) + .5) / (24 * days + 1)
    return dict(targets=[], reason=None, history_days=days,
                probs=[(count + base) / (days + 1) for count in counts])


def predict(times, issued, mechanism, cooldown=None):
    """Predict one channel; Unix times in integer seconds, strict past only.

    M0 repeats the preceding day. M1 estimates a one-day median interval.
    M2 uses the recurring clock slot for operators or weighted intervals for
    repeatable paths. M3 is contract-aware. M5 is available for any mechanism.
    Balance, auction, discretionary and unsplit multi-entry streams do not
    get a fitted periodic point model. There is no balance proxy here.
    """
    if not isinstance(issued, int):
        raise TypeError('issued must use integer Unix seconds')
    hist = sorted({t for t in times if issued - MAX_DAYS * DAY <= t < issued})
    keys = ('M0', 'M1', 'M2', 'M3', 'M5')
    if not hist or issued - hist[-1] > 3 * DAY:
        return {k: _skip('最近三天无可用记录') for k in keys}
    if any(not isinstance(t, int) for t in hist):
        raise TypeError('timestamps must use integer Unix seconds')
    yesterday = [t for t in hist if t >= issued - DAY]
    gaps = _gaps(yesterday)
    periodic = mechanism in ('scheduled', 'cooldown', 'twap', 'operator')
    m0 = _skip('前一天无成交或观察时间不足一天')
    if yesterday and hist[0] <= issued - DAY:
        if any(g <= MIN_GAP for g in gaps):
            m0 = _skip('前一天包含重叠的一分钟容差区间')
        else:
            m0 = dict(targets=[t + DAY for t in yesterday], reason=None)
    m1 = _skip('机制未支持按周期外推')
    m2 = _skip('机制未支持按周期外推')
    if periodic:
        m1 = (_repeat(hist[-1], int(median(gaps) + .5), issued) if gaps
              else _skip('前一天不足两个成交时点'))
        m2 = (_clock(hist, issued) if mechanism == 'operator'
              else _weighted(hist, issued))
    m3 = (_contract(hist, issued, cooldown) if mechanism == 'cooldown'
          else _skip('无适用的冷却机制'))
    return dict(M0=m0, M1=m1, M2=m2, M3=m3, M5=_hourly(hist, issued))


def brier(probs, issued, actual_times):
    """Mean squared hourly probability error. Call only after full coverage."""
    if len(probs) != 24 or any(not 0 <= p <= 1 for p in probs):
        raise ValueError('24 finite probabilities in [0, 1] required')
    occupied = {(t - issued) // HOUR for t in actual_times if issued <= t < issued + DAY}
    return sum((p - int(h in occupied)) ** 2 for h, p in enumerate(probs)) / 24
