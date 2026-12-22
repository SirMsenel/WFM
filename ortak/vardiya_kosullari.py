"""Kişi, gün ve saat bazlı planlama kararları."""
from datetime import date, datetime, time, timedelta
import operator

OPS = {'>':operator.gt, '<':operator.lt, '≥':operator.ge, '≤':operator.le, '=':operator.eq}
PERIODS = {'Sabah':('08:00','13:00'), 'Öğlen':('13:00','17:00'), 'Akşam':('17:00','00:00')}
TIME_REQUEST = 'Saat Koşulu Talebi'


def support(person, day, rules):
    return day is not None and str(person['employee_id']) in rules.get('support_days', {}).get(str(day), [])


def counts(person, day, rules):
    if support(person, day, rules):
        return False
    policy = rules.get('call_capacity', {})
    for scope, field in [('people','employee_id'), ('locations','location'), ('languages','language')]:
        value = str(person.get(field) or ('tr' if field == 'language' else ''))
        if policy.get(scope, {}).get(value) is False:
            return False  # dil, lokasyon veya kişi listelerinden birinde hariç tutulan sayılmaz
    return True


def manual_pending(rows):
    """Çağrı kapasitesinden hariç tutulup henüz elle vardiyası girilmemiş günler."""
    return sorted((r for r in rows if r.get('manual_required')), key=lambda r:(str(r.get('employee_id')),str(r.get('date'))))


def annual_off(rows, staff):
    """Aynı haftadaki yıllık izinleri say, diğer kesin kayıtları koru."""
    groups = {str(p['employee_id']):p['work_type'] for p in staff if p.get('work_type') in ('fulltime','akademi','dis_kaynak')}
    leaves = {(str(r['employee_id']), str(r['date'])[:10]):r for r in rows
              if r.get('shift_code') == 'YILLIK_IZIN' and str(r['employee_id']) in groups}
    occupied = {(str(r['employee_id']),str(r['date'])[:10]) for r in rows if r.get('shift_code') != 'YILLIK_IZIN'}
    change = {}
    for (eid, day), row in leaves.items():
        monday = date.fromisoformat(day)
        if monday.weekday():
            continue
        week = [(eid,str(monday+timedelta(days=i))) for i in range(7)]
        n = 6 if groups[eid] == 'dis_kaynak' else 5
        if all(k in leaves and k not in occupied for k in week[:n]):
            for key in week[n:]:
                if key not in occupied:
                    change[key] = dict(leaves.get(key,row), date=key[1], shift_code='OFF',
                                       start=None, end=None, annual_off=True)
    return [r for r in rows if (str(r['employee_id']),str(r['date'])[:10]) not in change] + list(change.values())


def condition_label(cond):
    if not isinstance(cond,dict) or not (set(cond) in ({'avoid'},{'period'}) or set(cond)<={'start','end'}):
        raise ValueError('Tek bir saat koşulu türü seçin.')
    try:
        if cond.get('period') in PERIODS:
            a,b = PERIODS[cond['period']]
            return f"{cond['period']} vardiyası · {a}–{b}"
        if 'avoid' in cond:
            a,b = cond['avoid']
            if time.fromisoformat(a) == time.fromisoformat(b):
                raise ValueError
            return f'{a}–{b} arasında vardiya yazılmasın'
        labels = []
        for field, label in [('start','Başlangıç'),('end','Bitiş')]:
            if field in cond:
                op, value = cond[field]
                if op not in OPS:
                    raise ValueError
                time.fromisoformat(value)
                labels.append(f'{label} {op} {value}')
        if labels:
            return ' · '.join(labels)
    except (TypeError, ValueError, AttributeError):
        pass
    raise ValueError('Geçerli bir saat aralığı veya karşılaştırma seçin.')


def respects(req, row, span):
    cond = req['time_condition']
    first = date.fromisoformat(req['start_date'])
    last = date.fromisoformat(req['end_date'])
    day = date.fromisoformat(str(row['date'])[:10])
    if 'avoid' in cond:
        if not span:
            return True
        a,b = map(time.fromisoformat,cond['avoid'])
        d = max(first,span[0].date()-timedelta(days=1))
        while d <= min(last,span[1].date()):
            if span[0] < datetime.combine(d,b)+timedelta(days=b<a) and span[1] > datetime.combine(d,a):
                return False
            d += timedelta(days=1)
        return True
    if not first <= day <= last:
        return True
    if not span:
        return False
    if 'period' in cond:
        a,b = map(time.fromisoformat,PERIODS[cond['period']])
        return a <= span[0].time() and (not b.hour or span[0].time() < b)
    for field, moment in zip(('start','end'), span):
        if field in cond:
            op,value = cond[field]
            if not OPS[op](moment.time(),time.fromisoformat(value)):
                return False
    return True


def night_block(day):
    """Çıkış pazartesisi önceki cuma başlayan bloğa aittir."""
    anchor = day-timedelta(days=day.weekday() or 7)
    early = day.weekday() in (1,2,3)
    shifts = range(1,4) if early else range(4,8)
    rest = (4,5,6) if early else (0,1,2,3,8)
    return (tuple(anchor+timedelta(days=i) for i in shifts),
            tuple(anchor+timedelta(days=i) for i in rest))
