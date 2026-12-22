"""Statü kuralları, yarım saat shrinkage ve planlı yemeklerin kapasite etkisi."""
import pandas as pd
from modules.vardiya_plani.vardiya_motoru import bounds


# Çalışma süresine göre toplam mola hakkı. Her sınırın dahil olup olmadığı
# ayrı tutulur (min_inclusive / max_inclusive). Alan yoksa eski sözleşme geçerlidir:
# alt sınır hariç, üst sınır dahil.
#   0 ≤ çalışma < 3 : 20 dk · 3 ≤ çalışma ≤ 5 : 30 dk · 5 < çalışma < 7 : 35 dk
#   7 ≤ çalışma ≤ 9 : 40 dk · 9 < çalışma : 50 dk
BREAK_RULES=({'min_hours':0,'min_inclusive':True,'max_hours':3,'max_inclusive':False,'minutes':20},
             {'min_hours':3,'min_inclusive':True,'max_hours':5,'max_inclusive':True,'minutes':30},
             {'min_hours':5,'min_inclusive':False,'max_hours':7,'max_inclusive':False,'minutes':35},
             {'min_hours':7,'min_inclusive':True,'max_hours':9,'max_inclusive':True,'minutes':40},
             {'min_hours':9,'min_inclusive':False,'max_hours':24,'max_inclusive':True,'minutes':50})


def lower_inclusive(rule):
    return bool(rule.get('min_inclusive',False))


def upper_inclusive(rule):
    return bool(rule.get('max_inclusive',True))


def rule_covers(rule,hours):
    """Mola satırı bu çalışma süresini kapsıyor mu? Sınırlar satırdaki dahil/hariç bilgisine göre."""
    low,high=float(rule['min_hours']),float(rule['max_hours'])
    above=hours>=low if lower_inclusive(rule) else hours>low
    below=hours<=high if upper_inclusive(rule) else hours<high
    return above and below


def range_label(rule):
    """Örn. '3 ≤ çalışma ≤ 5' · '9 < çalışma'."""
    low,high=float(rule['min_hours']),float(rule['max_hours'])
    left=f"{low:g} {'≤' if lower_inclusive(rule) else '<'} çalışma"
    return left if high>=24 and upper_inclusive(rule) else f"{left} {'≤' if upper_inclusive(rule) else '<'} {high:g}"


def break_rule_problems(rules):
    """Aralıkların boşluksuz ve çakışmasız olduğunu denetler; sorunları Türkçe döndürür."""
    rows=sorted(rules,key=lambda r:(float(r['min_hours']),not lower_inclusive(r)))
    problems=[]
    for row in rows:
        low,high=float(row['min_hours']),float(row['max_hours'])
        if not 0<=low<=high<=24 or (low==high and not (lower_inclusive(row) and upper_inclusive(row))):
            problems.append(f'{range_label(row)}: alt sınır üst sınırdan küçük olmalı.')
    for prev,row in zip(rows,rows[1:]):
        end,start=float(prev['max_hours']),float(row['min_hours'])
        if end<start or (end==start and not upper_inclusive(prev) and not lower_inclusive(row)):
            problems.append(f'{range_label(prev)} ile {range_label(row)} arasında boşluk var: {end:g} saatlik vardiya hiçbir satıra girmiyor.')
        elif end>start or (upper_inclusive(prev) and lower_inclusive(row)):
            problems.append(f'{range_label(prev)} ile {range_label(row)} çakışıyor: {start:g} saat iki satırda birden dahil.')
    if rows and float(rows[-1]['max_hours'])<24:
        problems.append(f"{float(rows[-1]['max_hours']):g} saatten uzun vardiyalar için mola hakkı tanımsız; son satırı 24 saate kadar uzat.")
    return problems


# Yemek: Full Time 60 dk (Cuma 90), Dış kaynak 30 dk (Cuma 75), Akademi yemek hakkı yok. 4 = Cuma.
MEAL_DEFAULTS={'fulltime':{'meal_disabled':False,'meal_minutes':60,'meal_day_overrides':[{'weekdays':[4],'minutes':90}]},
               'dis_kaynak':{'meal_disabled':False,'meal_minutes':30,'meal_day_overrides':[{'weekdays':[4],'minutes':75}]},
               'akademi':{'meal_disabled':True,'meal_minutes':0,'min_shift_hours':0,'meal_day_overrides':[]}}


def defaults():
    # Aralıklar alt sınır hariç/üst sınır dahil çalışır. Yarım saatli vardiya
    # yapısında 4 saatlik vardiyanın tam 30 dakikalık hakkı olmalıdır.
    return {'coaching_share_rate':.05,'coaching_slot_minutes':15,'groups':{g:{'meal_minutes':30,'meal_start':'12:00','meal_end':'15:00','break_first_minutes':60,'break_last_minutes':60,'break_minutes':15,'break_preferred_minutes':10,'break_total_minutes':30,'break_per_hour_max':15,'break_min_gap_minutes':15,'coaching_multiple_per_week':False,'coaching_monthly_minutes':60,'coaching_chunk_minutes':15,'break_rules':[dict(row) for row in BREAK_RULES],'min_shift_hours':4,'relative':True,'after_start':3,'before_start':6,**MEAL_DEFAULTS[g]} for g in ('fulltime','akademi','dis_kaynak')},'friday':{'enabled':False,'male_only':False,'start':'12:00','end':'14:00','minutes':60}}


def shrinkage_for(state,day,slot,fallback=.30):
    value=float(fallback)
    for rule in state.get('slot_shrinkage',[]):
        if (not rule.get('weekdays') or pd.Timestamp(day).weekday() in rule['weekdays']) and int(rule['start_slot'])<=slot<=int(rule['end_slot']):value=float(rule['rate'])
    if not 0<=value<1:raise ValueError('Shrinkage %0–%99 arasında olmalı.')
    return value


def meal_plan(state,rows,coverage,people):
    from ortak.statu_planlayici import plan,coaching_used
    import hashlib,json,copy
    cfg=state.get('status_rules') or {}
    if not cfg.get('enabled'):return [],coverage,[]
    used=coaching_used(state) if cfg.get('automatic') else {}
    source=state.get('sp_staffing_result_df')
    material=['mola-kurali-2026-11-29',state.get('_foreign_line_floor',False),rows,people,cfg,state.get('shift_rules',{}).get('night',{}),state.get('slot_shrinkage',[]),state.get('staffing_parameters',{}),[(str(k),v) for k,v in sorted(used.items())],coverage.to_json(date_format='iso',orient='split'),None if source is None else source.to_json(date_format='iso',orient='split')]
    signature=hashlib.sha256(json.dumps(material,default=str,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    cached=state.get('_status_plan_cache')
    if cached and cached['signature']==signature:return copy.deepcopy(cached['result'])
    result=plan(state,rows,coverage,people,used)
    state['_status_plan_cache']={'signature':signature,'result':copy.deepcopy(result)}
    return result
