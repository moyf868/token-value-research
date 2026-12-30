"""Frozen v1 rules. Inputs available at issue only. Integers are UTC seconds."""
from statistics import median
from decimal import Decimal

DAY = 86400
SYMBOLS = ('SKY','OLY','AVNT')
VERSION = 'v1.0-primary'

def build(symbol, observations, params, issued, primary, changed=False, daily=False):
    """One independent 24h schedule. Do not roll the clock past missing events."""
    rows = [r for r in observations if r['ts'] < issued]
    times = sorted({r['ts'] for r in rows})
    if not times:
        return dict(targets=[], reason='no recent attributed order')
    last = times[-1]
    # The daily rule uses a trailing day. A revision is anchored to the latest
    # transaction; include the anchor for next-event forecasts.
    sample = [t for t in times if t >= last-DAY] if not daily else [t for t in times if t >= issued-DAY]
    gaps = [b-a for a,b in zip(sample,sample[1:])]
    empirical = int(median(gaps)+.5) if gaps else None
    cooldown = params.get('cooldown')
    floor = ((cooldown+11)//12)*12 if cooldown else None
    if symbol == 'AVNT':
        # Predictions concern the historical main pool. Timing follows all
        # confirmed program orders; a diversion is retained and penalized.
        gap = empirical
        rule = 'wallet interval'
    else:
        if not params.get('route_ok') or params.get('last')!=last or not floor:
            return dict(targets=[],reason='contract state and verified event disagree')
        # Never schedule ahead of eligibility. Reset on a changed parameter,
        # even when the old interval dominates the median.
        reset = changed is True or not empirical or abs(empirical-floor)>max(60,.10*floor)
        gap = floor if reset else max(floor,empirical)
        rule = 'parameter' if reset else 'median with cooldown'
    record = dict(gap_s=gap, empirical_s=empirical, floor_s=floor, rule=rule,
                  last_ts=last, n_history=len(sample), pool=primary,
                  targets=[], reason=None, reference=None)
    if not gap or gap<=120 or gap>DAY:
        record['reason']='no reliable period'
        return record
    legs = sorted([r for r in rows if r['pool']==primary and r['paid']],key=lambda r:r['ts'])
    if legs:
        unit=legs[-1]['unit']
        if symbol=='SKY' and params.get('expected_paid'):
            amount=params['expected_paid'];method='contract'
        elif symbol=='AVNT':
            values=[Decimal(r['paid']) for r in legs if r['ts']>=issued-DAY and r['unit']==unit]
            amount=str(median(values)) if values else None
            method='recent median, descriptive only'
        else:
            amount=legs[-1]['paid'];method='last payment'
        record['reference']=dict(amount=amount,unit=unit,method=method)
    if issued-last>=2*gap:
        record['reason']='overdue by more than one full interval'
        return record
    # Keep the last confirmed anchor. Do not create a retroactive prediction.
    first = last+gap
    if first<=issued:
        record['overdue']=True
        first+=gap
    record['targets']=list(range(first,issued+DAY,gap))
    return record
