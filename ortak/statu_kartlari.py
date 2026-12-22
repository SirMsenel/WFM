from html import escape
import pandas as pd
import streamlit as st


def render_status_cards(items):
    st.markdown('#### Planlanan Statülerim')
    for offset in range(0,len(items),4):
        for col,r in zip(st.columns(4),items[offset:offset+4]):
            color={'Yemek':'#258f94','Mola':'#7c69b0','Koçluk':'#c18e44','Cuma':'#b46b8a'}.get(r['kind'],'#66869c');a,b=pd.Timestamp(r['start']),pd.Timestamp(r['end']);minutes=(b-a).total_seconds()/60
            col.markdown(f'<div style="border:1px solid {color}44;background:linear-gradient(130deg,{color}12,#fff);border-radius:14px;padding:12px;margin:4px 0;min-height:92px;color:{color}"><b style="font-size:var(--wfm-fs-md)">{escape(r["kind"])}</b><div style="font-size:var(--wfm-fs-xl);font-weight:750;margin:6px 0">{a:%H:%M} → {b:%H:%M}</div><small>{a:%d.%m} · {minutes:.0f} dk</small></div>',unsafe_allow_html=True)


def render_status_panel(items):
    """Dar izleme sütunu için tek satırlık statü kartları."""
    if not items:
        st.info('Bugün için planlı statü yok.');return
    for r in sorted(items,key=lambda value:value['start']):
        color={'Yemek':'#258f94','Mola':'#7c69b0','Koçluk':'#c18e44','Cuma':'#b46b8a'}.get(r['kind'],'#66869c');a,b=pd.Timestamp(r['start']),pd.Timestamp(r['end']);minutes=(b-a).total_seconds()/60
        st.markdown(f'<div style="display:grid;grid-template-columns:1fr auto;gap:5px 10px;align-items:center;border:1px solid {color}35;border-left:4px solid {color};background:{color}0d;border-radius:12px;padding:10px 12px;margin:7px 0"><b style="font-size:var(--wfm-fs-md);color:{color}">{escape(r["kind"])}</b><strong style="font-size:var(--wfm-fs-base)">{a:%H:%M}–{b:%H:%M}</strong><small style="color:#70818b">{a:%d.%m.%Y}</small><small style="color:{color}">{minutes:.0f} dk</small></div>',unsafe_allow_html=True)


def status_chips_html(items):
    """İzleme paneli için sade statü kutucukları: tür, saat aralığı ve süre."""
    cells=[]
    for r in sorted(items,key=lambda value:value['start']):
        color={'Yemek':'#258f94','Mola':'#7c69b0','Koçluk':'#c18e44','Cuma':'#b46b8a'}.get(r['kind'],'#66869c');a,b=pd.Timestamp(r['start']),pd.Timestamp(r['end'])
        cells.append(f'<div style="padding:9px 12px;border-radius:12px;background:{color}0d;border:1px solid {color}26">'
                     f'<div style="display:flex;justify-content:space-between;align-items:center;font-size:var(--wfm-fs-sm)"><span style="color:{color};font-weight:700"><i style="display:inline-block;width:7px;height:7px;border-radius:50%;background:{color};margin-right:6px;vertical-align:1px"></i>{escape(r["kind"])}</span><span style="color:#6b808b">{(b-a).total_seconds()/60:.0f} dk</span></div>'
                     f'<div style="font-size:var(--wfm-fs-lg);font-weight:700;color:#24485a;margin-top:3px">{a:%H:%M} – {b:%H:%M}</div></div>')
    return '<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px">'+''.join(cells)+'</div>'


def render_status_list(items):
    st.divider();st.markdown('### Planlanan Statülerim')
    for r in sorted(items,key=lambda x:x['start']):
        a,b=pd.Timestamp(r['start']),pd.Timestamp(r['end']);color={'Yemek':'#258f94','Mola':'#7c69b0','Koçluk':'#c18e44'}.get(r['kind'],'#66869c')
        st.markdown(f'<div style="padding:14px 18px;margin:8px 0;border-left:5px solid {color};border-radius:12px;background:{color}12;display:flex;justify-content:space-between;gap:16px"><b style="color:{color}">{escape(r["kind"])}</b><span>{a:%d.%m.%Y} · {a:%H:%M} – {b:%H:%M}</span><b>{(b-a).total_seconds()/60:.0f} dk</b></div>',unsafe_allow_html=True)


def status_cells(items,people,start,end):
    """Statüyü başladığı geceye değil bağlı olduğu vardiya tarihine yerleştir."""
    from ortak.cagri_tahmin_servisi import DAY_NAMES
    lookup={str(p['employee_id']):i for i,p in enumerate(people)};result={};left,right=pd.Timestamp(start).date(),pd.Timestamp(end).date()
    for item in items:
        if item.get('status')=='İptal' or str(item['employee_id']) not in lookup:continue
        day=pd.Timestamp(item.get('date') or item['start'][:10]).date()
        if not left<=day<=right:continue
        col=f'{day:%d.%m} '+DAY_NAMES[day.weekday()];key=(lookup[str(item['employee_id'])],col);result.setdefault(key,[]).append(item)
    for key in result:result[key].sort(key=lambda x:x['start'])
    return result


def compact_status_html(items,label=''):
    parts=[]
    for item in items:
        a,b=pd.Timestamp(item['start']),pd.Timestamp(item['end']);color={'Yemek':'#258f94','Mola':'#7c69b0','Koçluk':'#b17c2c','Cuma':'#ad658a'}.get(item['kind'],'#66869c');minutes=(b-a).total_seconds()/60
        clock=f'{a:%H:%M}–{b:%H:%M}'
        if str(item.get('date') or a.date())!=str(a.date()):clock=f'{a:%d.%m} '+clock
        parts.append(f'<div class="tracking-status-mini" style="margin-top:5px;padding:7px 8px;border-radius:8px;border-left:3px solid {color};background:{color}13;color:{color};text-align:left;white-space:normal;line-height:1.4;font-size:var(--wfm-fs-xs)"><b>{escape(item["kind"])}</b><span style="float:right;margin-left:5px">{minutes:.0f} dk</span><div style="white-space:nowrap">{escape(clock)}</div></div>')
    return ''.join(parts)


STATUS_COLORS={'Yemek':'#258f94','Mola':'#7c69b0','Koçluk':'#c18e44','Cuma':'#b46b8a','Planlı İş':'#7d8a96'}
WORK_COLOR='#cfe6ea'


def shift_interval(row):
    """Vardiya satırını (başlangıç, bitiş) zaman damgalarına çevir; gece yarısını geçerse ertesi güne taşı."""
    if not row or not row.get('start') or not row.get('end'):return None
    day=pd.Timestamp(str(row['date'])[:10]);a=day+pd.Timedelta(str(row['start'])+':00');b=day+pd.Timedelta(str(row['end'])+':00')
    if b<=a:b+=pd.Timedelta(days=1)
    return a,b


def timeline_segments(interval,items):
    """Mesai aralığını çalışma ve statü parçalarına böl (yüzde konumlarıyla)."""
    a,b=interval;total=(b-a).total_seconds();parts=[]
    for r in sorted(items,key=lambda x:x['start']):
        if r.get('status')=='İptal':continue
        s,e=max(a,pd.Timestamp(r['start'])),min(b,pd.Timestamp(r['end']))
        if e<=s:continue
        parts.append({'kind':r['kind'],'start':s,'end':e,'left':100*(s-a).total_seconds()/total,'width':100*(e-s).total_seconds()/total})
    return parts


def render_shift_timeline(row,items,shift_labels=None):
    """Mesai süresini yatay çubukta, içindeki statüleri renkli bloklarla göster."""
    interval=shift_interval(row)
    if interval is None:
        code=(row or {}).get('shift_code');label=(shift_labels or {}).get(code,code) if code else 'Vardiya kaydı yok'
        st.markdown(f'<div style="margin:10px 0 4px;padding:14px 18px;border:1px dashed #c9d7de;border-radius:14px;color:#647985;background:#f8fbfc">Mesai planlayıcı · <b>{escape(str(label))}</b> — bu gün için çalışma saati yok.</div>',unsafe_allow_html=True);return
    a,b=interval;hours=(b-a).total_seconds()/3600;parts=timeline_segments(interval,items)
    # Üzerine gelince saat aralığını gösteren balon; dar dilimler için tıklama alanı genişletilir.
    def tip(p):
        align='left:0' if p['left']<12 else ('right:0' if p['left']+p['width']>88 else 'left:50%;transform:translateX(-50%)')
        minutes=(p['end']-p['start']).total_seconds()/60
        return (f'<div class="wfm-slot" style="left:{p["left"]:.3f}%;width:max({p["width"]:.3f}%,3px);background:{STATUS_COLORS.get(p["kind"],"#66869c")}">'
                f'<span class="wfm-tip" style="{align}"><b>{escape(p["kind"])}</b> · {p["start"]:%H:%M} – {p["end"]:%H:%M}<small>{minutes:.0f} dk</small></span></div>')
    blocks=''.join(tip(p) for p in parts)
    ticks=''
    first=a.ceil('h')
    for t in pd.date_range(first,b,freq='h'):
        pos=100*(t-a).total_seconds()/(b-a).total_seconds()
        align='translateX(0)' if pos<3 else 'translateX(-100%)' if pos>97 else 'translateX(-50%)'
        ticks+=f'<div style="position:absolute;left:{pos:.3f}%;top:0;height:6px;border-left:1px solid #b5c6ce"></div><span style="position:absolute;left:{pos:.3f}%;top:8px;transform:{align};font-size:var(--wfm-fs-2xs);color:#6f838d">{t:%H:%M}</span>'
    used={}
    for p in parts:used[p['kind']]=used.get(p['kind'],0)+(p['end']-p['start']).total_seconds()/60
    work=hours*60-sum(used.values())
    legend=f'<span style="display:inline-flex;align-items:center;gap:6px"><i style="width:12px;height:12px;border-radius:3px;background:{WORK_COLOR};display:inline-block"></i>Çalışma <b>{work:.0f} dk</b></span>'
    legend+=''.join(f'<span style="display:inline-flex;align-items:center;gap:6px"><i style="width:12px;height:12px;border-radius:3px;background:{STATUS_COLORS.get(k,"#66869c")};display:inline-block"></i>{escape(k)} <b>{m:.0f} dk</b></span>' for k,m in used.items())
    st.markdown(f'''<div style="margin:10px 0 6px;padding:14px 18px 12px;border:1px solid #dce7ec;border-radius:16px;background:#fbfdfe">
<div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:10px;color:#2f5464"><b style="font-size:var(--wfm-fs-base)">Mesai Planlayıcı</b><span style="font-size:var(--wfm-fs-md)"><b>{a:%H:%M} – {b:%H:%M}</b> · {hours:g} saat</span></div>
<style>.wfm-slot{{position:absolute;top:0;bottom:0;cursor:default}}.wfm-slot::before{{content:"";position:absolute;top:-4px;bottom:-4px;left:-4px;right:-4px}}.wfm-slot:hover{{filter:brightness(1.12);box-shadow:0 0 0 2px #ffffff,0 0 0 3px #24485a33}}
.wfm-tip{{visibility:hidden;opacity:0;position:absolute;bottom:calc(100% + 8px);white-space:nowrap;background:#24485a;color:#fff;font-size:var(--wfm-fs-sm);padding:6px 10px;border-radius:8px;box-shadow:0 6px 18px #24485a33;transition:opacity .12s;z-index:5;pointer-events:none}}
.wfm-tip small{{margin-left:8px;opacity:.75}}.wfm-slot:hover .wfm-tip{{visibility:visible;opacity:1}}</style>
<div style="position:relative;height:26px;border-radius:7px;background:{WORK_COLOR}">{blocks}</div>
<div style="position:relative;height:24px;margin-top:2px">{ticks}</div>
<div style="display:flex;flex-wrap:wrap;gap:8px 18px;font-size:var(--wfm-fs-sm);color:#4d6875;margin-top:2px">{legend}</div></div>''',unsafe_allow_html=True)


def render_person_day_timeline(state,eid,day,roster_rows):
    """Bir personelin seçili gündeki vardiyasını ve vardiya içindeki statüleri çubukta göster."""
    from ortak.mola_servisi import records
    from ortak.planlama import LEAVE_LABELS
    day=pd.Timestamp(day).date();eid=str(eid)
    shift=next((r for r in roster_rows if str(r.get('employee_id'))==eid and str(r.get('date'))[:10]==str(day)),None);span=shift_interval(shift)
    items=[] if span is None else [r for r in records(state,start=day,end=day+pd.Timedelta(days=1)) if str(r['employee_id'])==eid and r.get('status')!='İptal' and pd.Timestamp(r['start'])<span[1] and span[0]<pd.Timestamp(r['end'])]
    render_shift_timeline(shift,items,{'OFF':'OFF','RAPOR':'Rapor',**LEAVE_LABELS})


def render_agenda_day_timeline(agenda_rows,day):
    """Yöneticinin ajandasındaki çalışma aralığını ve görüşmelerini çubukta göster."""
    day=pd.Timestamp(day).normalize();next_day=day+pd.Timedelta(days=1)
    work=[r for r in agenda_rows if r['kind']=='Çalışma' and day<=pd.Timestamp(r['start'])<next_day]
    if not work:
        render_shift_timeline(None,[],{});return
    a=min(pd.Timestamp(r['start']) for r in work);b=max(pd.Timestamp(r['end']) for r in work)
    row={'date':str(day.date()),'start':f'{a:%H:%M}','end':f'{b:%H:%M}','shift_code':'WORK'}
    items=[{'kind':r['kind'],'start':r['start'],'end':r['end']} for r in agenda_rows if r['kind']!='Çalışma' and pd.Timestamp(r['start'])<b and a<pd.Timestamp(r['end'])]
    render_shift_timeline(row,items)
