"""Ajanda için ortak vardiya renkleriyle haftalık shift matrisi."""
import pandas as pd
from ortak.cagri_tahmin_servisi import DAY_NAMES


def weekly_grid(items,start,name):
    days=pd.date_range(pd.Timestamp(start).normalize(),periods=7);columns=[f'{d:%d.%m} {DAY_NAMES[d.weekday()]}' for d in days]
    work={'Personel':name+' · Çalışma',**dict.fromkeys(columns,'OFF')};meetings={}
    for item in items:
        a,b=pd.Timestamp(item['start']),pd.Timestamp(item['end'])
        for day,col in zip(days,columns):
            left,right=max(a,day),min(b,day+pd.Timedelta(days=1))
            if left>=right:continue
            clock=f'{left:%H:%M}–'+('24:00' if right==day+pd.Timedelta(days=1) else f'{right:%H:%M}')
            if item['kind']=='Çalışma':work[col]=(work[col]+'\n' if work[col]!='OFF' else '')+clock
            else:
                key=item.get('name') or item.get('employee_id','Personel');row=meetings.setdefault(key,{'Personel':key+' · Koçluk',**dict.fromkeys(columns,'—')});row[col]=(row[col]+'\n' if row[col]!='—' else '')+'Koçluk '+clock
    return pd.DataFrame([work]+list(meetings.values()))


def opportunity_grid(openings,start,name):
    days=pd.date_range(pd.Timestamp(start).normalize(),periods=7);data={'Personel':name+' · Kontenjan'}
    for day in days:
        groups={}
        for r in openings:
            a,b=pd.Timestamp(r['start']),pd.Timestamp(r['end'])
            if a.date()==day.date():groups[(a,b)]=groups.get((a,b),0)+int(r.get('remaining_capacity',1))
        data[f'{day:%d.%m} {DAY_NAMES[day.weekday()]}']='\n'.join(f'Kontenjan {a:%H:%M}–{b:%H:%M} · {count} kişi' for (a,b),count in sorted(groups.items())) or '—'
    return pd.DataFrame([data])


BLOCK_KIND='Planlı İş'


def agenda_week_html(items,start):
    """Yöneticinin kendi haftası: gün başına çalışma süresi, altında görüşme ve planlı iş kartları."""
    from html import escape
    days=pd.date_range(pd.Timestamp(start).normalize(),periods=7);cols=[]
    for day in days:
        nxt=day+pd.Timedelta(days=1)
        today=[r for r in items if pd.Timestamp(r['start'])<nxt and pd.Timestamp(r['end'])>day]
        work=sorted((r for r in today if r['kind']=='Çalışma'),key=lambda r:r['start'])
        others=sorted((r for r in today if r['kind']!='Çalışma'),key=lambda r:r['start'])
        if work:
            spans='<br>'.join(f"{pd.Timestamp(r['start']):%H:%M}–{pd.Timestamp(r['end']):%H:%M}" for r in work)
            head=f'<div style="background:#e4f2f4;border-radius:10px;padding:9px 6px;color:#1f5f6c"><b style="font-size:var(--wfm-fs-md);white-space:nowrap">{spans}</b></div>'
        else:
            head='<div style="background:#f1f4f6;border-radius:10px;padding:9px 6px;color:#7b8b94"><b style="font-size:var(--wfm-fs-md)">OFF</b></div>'
        cards=''
        for r in others:
            a,b=pd.Timestamp(r['start']),pd.Timestamp(r['end'])
            if r['kind']=='Koçluk':
                color='#c18e44';title='Koçluk';sub=escape(str(r.get('name') or r.get('employee_id','')))
            else:
                color='#7d8a96';title=escape(str(r.get('title') or BLOCK_KIND));sub='Koçluk talebine kapalı'
            cards+=f'<div style="margin-top:6px;border:1px solid {color}40;border-left:4px solid {color};background:{color}10;border-radius:9px;padding:6px 7px;text-align:left"><div style="display:flex;flex-wrap:wrap;align-items:baseline;column-gap:6px;font-size:var(--wfm-fs-xs)"><b style="color:{color}">{title}</b><span style="font-weight:700;color:#2f4c58;white-space:nowrap">{a:%H:%M}–{b:%H:%M}</span></div><div style="font-size:var(--wfm-fs-xs);color:#4d6875;margin-top:3px;line-height:1.25">{sub}</div></div>'
        cols.append(f'<div style="border:1px solid #dae5ee;border-radius:14px;padding:9px;background:#fbfdfe;text-align:center;min-width:0"><div style="font-size:var(--wfm-fs-sm);color:#456877;margin-bottom:7px"><b>{day:%d.%m}</b> {DAY_NAMES[day.weekday()]}</div>{head}{cards}</div>')
    return '<div style="display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:8px;margin-bottom:8px">'+''.join(cols)+'</div>'
