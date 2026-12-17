"""Yıllık izin hakedişi ve kullanımı.

Hakediş kıdeme göre kademelidir (Mesai Kuralları → Yıllık izin hakedişi). İzin yılı işe giriş yıldönümünde
başlar; kullanım, o izin yılında yayınlanmış plandaki YILLIK_IZIN günlerinin sayısıdır.
"""
from datetime import date
import pandas as pd

# İş Kanunu 53. madde kademeleri: 1–5 yıl 14, 5–15 yıl 20, 15 yıl ve üstü 26 iş günü.
DEFAULT_RULES={'min_service_years':1,'tiers':[{'years':1,'days':14},{'years':5,'days':20},{'years':15,'days':26}]}


def rules(state):
    saved=(state.get('shift_rules') or {}).get('annual_leave') or {}
    merged={**DEFAULT_RULES,**saved}
    merged['tiers']=sorted((dict(t) for t in merged.get('tiers') or DEFAULT_RULES['tiers']),key=lambda t:int(t['years']))
    return merged


def _years(hire,today):
    return today.year-hire.year-((today.month,today.day)<(hire.month,hire.day))


def _anniversary(hire,year):
    try:return hire.replace(year=year)
    except ValueError:return hire.replace(year=year,day=28)  # 29 Şubat girişleri


def entitlement(state,hire,today):
    """Bugünkü izin yılının hakedişi; hak yoksa ilk hakedişin ne zaman ve kaç gün olacağını da verir."""
    parsed=pd.to_datetime(hire,errors='coerce')
    if pd.isna(parsed):return None
    hire=parsed.date();cfg=rules(state);years=_years(hire,today) if today>=hire else -1
    def days_for(y):return max([int(t['days']) for t in cfg['tiers'] if y>=int(t['years'])] or [0])
    earned=days_for(years) if years>=int(cfg['min_service_years']) else 0
    start=_anniversary(hire,hire.year+max(years,0));end=_anniversary(hire,start.year+1)
    first=_anniversary(hire,hire.year+int(cfg['min_service_years']))
    return {'years':max(years,0),'days':earned,'period_start':start,'period_end':end,
            'next_date':first if not earned else end,'next_days':days_for(max(years+1,int(cfg['min_service_years'])))}


def used_days(state,employee_id,start,end):
    from ortak.sabit_demo import history_rows
    return sum(1 for r in history_rows(state,start,end-pd.Timedelta(days=1)) if str(r['employee_id'])==str(employee_id) and r.get('shift_code')=='YILLIK_IZIN')


def summary(state,person,today=None):
    from ortak.demo_zamani import today as active_today
    today=today or active_today(state)
    info=entitlement(state,person.get('employment_start'),today)
    if info is None:return None
    used=used_days(state,person['employee_id'],pd.Timestamp(info['period_start']),pd.Timestamp(info['period_end']))
    return {**info,'used':used,'remaining':max(0,info['days']-used)}
