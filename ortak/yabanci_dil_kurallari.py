"""Yabancı dil planlarının kendi kuralları (shift_rules['foreign_language'])."""
import pandas as pd

# exact_off_groups: OFF sayısı "en az" değil, tam olarak uygulanan çalışma grupları.
DEFAULTS = {'min_active':2, 'min_start':'08:00', 'min_end':'00:00', 'exact_off_groups':['fulltime','dis_kaynak']}


def foreign_rules(rules):
    return {**DEFAULTS, **((rules or {}).get('foreign_language') or {})}


def _minute(clock):
    hour, minute = map(int, str(clock)[:5].split(':'))
    return hour*60+minute


def min_active_mask(frame, cfg):
    """En az aktif personel kuralının geçerli olduğu yarım saatler."""
    begin, end = _minute(cfg['min_start']), _minute(cfg['min_end'])
    slot = (pd.to_numeric(frame['Slot'])-1)*30
    if begin == end:
        return pd.Series(True, index=frame.index)
    if begin < end:
        return (slot>=begin) & (slot<end)
    return (slot>=begin) | (slot<end)


def with_min_active(frame, rules):
    """Dil ihtiyacını, kural saatlerinde en az aktif personel sayısına yükselt."""
    cfg = foreign_rules(rules)
    minimum = int(cfg['min_active'] or 0)
    if not minimum:
        return frame
    result = frame.copy()
    mask = min_active_mask(result, cfg)
    result['Taban'] = mask.astype(int)*minimum
    result.loc[mask,'Planlanan Agent'] = result.loc[mask,'Planlanan Agent'].clip(lower=minimum)
    return result


def min_active_issues(coverage, rules):
    """Kuralın sağlanmadığı günleri kesin kural uyarısı olarak döndür."""
    cfg = foreign_rules(rules)
    minimum = int(cfg['min_active'] or 0)
    if not minimum or coverage.empty:
        return []
    short = coverage[min_active_mask(coverage,cfg) & (coverage['Atanan']<minimum)]
    if 'Sayaca Dahil' in short:
        short = short[short['Sayaca Dahil']]
    return [{'employee_id':'', 'date':str(pd.Timestamp(day).date()), 'severity':'error',
             'Sorun':f"Yabancı dil kuralı: {cfg['min_start']}–{cfg['min_end']} arasında en az {minimum} aktif personel gerekli; {len(part)} yarım saatte sağlanmıyor"}
            for day, part in short.groupby('Tarih')]
