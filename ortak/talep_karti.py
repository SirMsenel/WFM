# Ortak / Talep Kartı — vardiya içeren taleplerde öncesi/sonrası kartı.
"""Vardiya değişimi, vardiya, gece, OFF ve izin taleplerinde kişi bazında talep edilen vardiyayı gösterir.
Talepler kural setinden geçerek geldiği için mevcut planla karşılaştırma gösterilmez."""
from html import escape
import pandas as pd

CODE_LABELS={'OFF':'OFF','GECE':'Gece','WORK':'Vardiya','MESAI':'Mesai','YILLIK_IZIN':'Yıllık izin','RAPOR':'Rapor',
             'MAZERET_IZNI':'Mazeret izni','EVLILIK_IZNI':'Evlilik izni','UCRETSIZ_IZIN':'Ücretsiz izin','DOGUM_IZNI':'Doğum izni','BAYRAM':'Bayram'}
DAYS=['Pzt','Sal','Çar','Per','Cum','Cmt','Paz']
# Tek tek gün kartı göstermek için en fazla bu kadar gün; daha uzun izinlerde özet gösterilir.
MAX_DAYS=14


def label(row):
    """Bir plan satırını okunur metne çevirir: (başlık, alt satır)."""
    if not row:return 'Plan yok','Bu gün için yayınlanmış vardiya yok'
    code=row.get('shift_code') or 'WORK';start,end=row.get('start'),row.get('end')
    if code in {'WORK','MESAI','GECE'} and start and end:
        a,b=pd.Timestamp(str(start)),pd.Timestamp(str(end))
        hours=((b-a).total_seconds()/3600)%24 or 24
        prefix='Gece · ' if code=='GECE' else ('Mesai · ' if code=='MESAI' else '')
        return f"{prefix}{a:%H:%M} – {b:%H:%M}",f"{hours:g} saat"
    return CODE_LABELS.get(code,code.replace('_',' ').title()),'Çalışma yok'


def _requested_rows(req):
    """Talep türüne göre talep edilen gün satırları; bilinmeyen tür için boş."""
    from ortak.planlama import REQUEST_CODES
    after=req.get('resolved_assignments') or req.get('proposed_assignments')
    if after:return list(after)
    code=REQUEST_CODES.get(req.get('type'))
    if not code or code=='MESAI' or not req.get('start_date') or not req.get('employee_id'):return []
    days=pd.date_range(req['start_date'],req.get('end_date') or req['start_date'])[:MAX_DAYS]
    eid=str(req['employee_id']);timed=code in {'WORK','GECE'}
    return [{'employee_id':eid,'date':str(d.date()),'shift_code':code,'start':req.get('overtime_start') if timed else None,
             'end':req.get('overtime_end') if timed else None} for d in days]


def changes(req):
    """Kişi bazında gruplanmış gün listesi: [(employee_id, [(date, row), ...]), ...]."""
    grouped={}
    for row in _requested_rows(req):
        grouped.setdefault(str(row['employee_id']),[]).append((str(row['date']),row))
    order=[str(req.get('employee_id'))]+[str(t.get('employee_id')) for t in req.get('targets',[])]
    return sorted(((eid,sorted(days,key=lambda x:x[0])) for eid,days in grouped.items()),key=lambda x:order.index(x[0]) if x[0] in order else len(order))


def _cell(title,sub):
    """Talep edilen vardiyanın tek günlük hücresi."""
    return (f'<div style="font-size:var(--wfm-fs-lg);font-weight:650;color:#0f5c51">{escape(title)}</div>'
            f'<div style="font-size:var(--wfm-fs-sm);color:#6b8798;margin-top:2px">{escape(sub)}</div>')


def html(state,req):
    """Tek kart: Personel | Tarih | Talep edilen vardiya. Gösterilecek bir şey yoksa boş metin."""
    groups=changes(req)
    if not groups:return ''
    people={str(e['employee_id']):e for e in state.get('employees_cache',[])}
    names={str(req.get('employee_id')):req.get('created_by_name') or req.get('created_by','')}
    names.update({str(t.get('employee_id')):t.get('full_name','') for t in req.get('targets',[])})
    accent='#16786a';line='#e3ebf0'
    grid='display:grid;grid-template-columns:minmax(0,1fr) 7.5rem minmax(0,1.4fr)'
    head=lambda text,extra='':f'<div style="padding:8px 14px;font-size:var(--wfm-fs-sm);font-weight:700;color:#6b8798;{extra}">{text}</div>'
    body=[f'<div style="{grid};border-bottom:1px solid {line}">'+head('Personel')+head('Tarih')
          +head('Talep edilen vardiya',f'background:#e9f6f2;color:{accent}')+'</div>']
    total=0
    for index,(eid,days) in enumerate(groups):
        name=names.get(eid) or people.get(eid,{}).get('full_name',eid)
        role='Talep eden' if eid==str(req.get('employee_id')) else 'Karşı taraf'
        border='' if index==len(groups)-1 else f'border-bottom:1px solid {line};'
        person=(f'<div style="grid-row:span {len(days)};padding:12px 14px;display:flex;flex-direction:column;justify-content:center;border-right:1px solid {line}">'
                f'<div style="font-weight:700;color:#203b4b;font-size:var(--wfm-fs-lg)">{escape(name)}</div>'
                f'<div style="font-size:var(--wfm-fs-sm);color:#5d56a8;margin-top:3px">{role}</div></div>')
        cells=[person]
        for n,(day,after) in enumerate(days):
            stamp=pd.Timestamp(day);total+=1
            sep='' if n==len(days)-1 else f'border-bottom:1px dashed {line};'
            pad='padding:10px 14px;'+sep
            cells.append(f'<div style="{pad}"><div style="font-size:var(--wfm-fs-lg);font-weight:700;color:#203b4b">{stamp:%d.%m}</div><div style="font-size:var(--wfm-fs-sm);color:#6b8798">{DAYS[stamp.weekday()]}</div></div>')
            cells.append(f'<div style="{pad}background:#e9f6f2">'+_cell(*label(after))+'</div>')
        body.append(f'<div style="{grid};{border}">'+''.join(cells)+'</div>')
    extra=''
    if req.get('start_date') and not (req.get('resolved_assignments') or req.get('proposed_assignments')):
        shown=sum(len(d) for _,d in groups);count=len(pd.date_range(req['start_date'],req.get('end_date') or req['start_date']))
        if count>shown:extra=f'<div style="padding:8px 14px;font-size:var(--wfm-fs-sm);color:#6b8798;border-top:1px solid {line}">İlk {shown} gün gösteriliyor; talep toplam {count} gün.</div>'
    title='Onaylanan vardiya' if req.get('resolved_assignments') else 'Talep edilen vardiya'
    summary=f'{len(groups)} kişi · {total} gün'
    return (f'<div style="border:1px solid #dce6ed;border-top:4px solid {accent};border-radius:16px;background:#f9fbfd;overflow:hidden;margin:10px 0 6px">'
            f'<div style="display:flex;justify-content:space-between;align-items:baseline;gap:10px;padding:14px 15px 10px">'
            f'<div style="color:{accent};font-weight:700;font-size:var(--wfm-fs-md)">{title}</div><div style="font-size:var(--wfm-fs-sm);color:#6b8798">{summary}</div></div>'
            f'<div style="background:#fff;border-top:1px solid {line}">{"".join(body)}{extra}</div></div>')
