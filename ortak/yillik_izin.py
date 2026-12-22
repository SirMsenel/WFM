"""Yıllık izin hakedişi ve kullanımı.

Hakediş kıdeme göre kademelidir (Mesai Kuralları → Yıllık izin hakedişi). İzin yılı işe giriş yıldönümünde
başlar; kullanım, o izin yılında yayınlanmış plandaki YILLIK_IZIN günlerinin sayısıdır.
"""
from datetime import date
import pandas as pd

# İş Kanunu 53. madde kademeleri: 1–5 yıl 14, 5–15 yıl 20, 15 yıl ve üstü 26 iş günü.
DEFAULT_RULES={'min_service_years':1,'tiers':[{'years':1,'days':14},{'years':5,'days':20},{'years':15,'days':26}],
               'min_days_per_request':1,'max_days_per_request':0,'notice_days':0,'allow_advance':True}
GROUPS=('fulltime','akademi','dis_kaynak')
USAGE_KEYS=('min_days_per_request','max_days_per_request','notice_days','allow_advance')


def _clean(cfg):
    merged={**DEFAULT_RULES,**(cfg or {})}
    merged['tiers']=sorted((dict(t) for t in merged.get('tiers') or DEFAULT_RULES['tiers']),key=lambda t:int(t['years']))
    return merged


def all_rules(state):
    """Kaynak grubu başına kurallar. Eski tek tablo kaydı varsa tüm gruplara başlangıç olarak dağıtılır."""
    saved=(state.get('shift_rules') or {}).get('annual_leave') or {}
    base={k:v for k,v in saved.items() if k!='groups'}
    groups=saved.get('groups') or {}
    return {g:_clean({**base,**(groups.get(g) or {})}) for g in GROUPS}


def rules(state,group=None):
    every=all_rules(state)
    return every.get(str(group or '').lower(),every['fulltime'])


def _years(hire,today):
    return today.year-hire.year-((today.month,today.day)<(hire.month,hire.day))


def _anniversary(hire,year):
    try:return hire.replace(year=year)
    except ValueError:return hire.replace(year=year,day=28)  # 29 Şubat girişleri


def entitlement(state,hire,today,group=None):
    """Bugünkü izin yılının hakedişi; hak yoksa ilk hakedişin ne zaman ve kaç gün olacağını da verir."""
    parsed=pd.to_datetime(hire,errors='coerce')
    if pd.isna(parsed):return None
    hire=parsed.date();cfg=rules(state,group);years=_years(hire,today) if today>=hire else -1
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
    info=entitlement(state,person.get('employment_start'),today,person.get('work_type'))
    if info is None:return None
    used=used_days(state,person['employee_id'],pd.Timestamp(info['period_start']),pd.Timestamp(info['period_end']))
    return {**info,'used':used,'remaining':max(0,info['days']-used)}


def request_problem(state,person,start,end,today=None):
    """Yıllık izin talebinin, personelin kaynak grubunun kullanım kriterlerine uymama nedeni; uyuyorsa None."""
    from ortak.demo_zamani import today as active_today
    from ortak.personel import WORK_LABELS
    today=today or active_today(state);group=str(person.get('work_type') or '').lower()
    cfg=rules(state,group);label=WORK_LABELS.get(group,'Bu grup')
    start,end=pd.Timestamp(start).date(),pd.Timestamp(end).date();days=(end-start).days+1
    if days<int(cfg['min_days_per_request']):return f"{label} personeli yıllık izni tek seferde en az {cfg['min_days_per_request']} gün kullanabilir."
    if int(cfg['max_days_per_request']) and days>int(cfg['max_days_per_request']):return f"{label} personeli yıllık izni tek seferde en fazla {cfg['max_days_per_request']} gün kullanabilir."
    if (start-today).days<int(cfg['notice_days']):return f"{label} personeli yıllık izni en az {cfg['notice_days']} gün önceden talep etmelidir."
    if not cfg['allow_advance']:
        info=summary(state,person,today)
        if info is not None and days>info['remaining']:
            return f"Kalan yıllık izin hakkı {info['remaining']} gün; {days} günlük talep hakkı aşıyor." if info['days'] else 'Henüz yıllık izin hakedişi yok; bu grup için avans izin kapalı.'
    return None
