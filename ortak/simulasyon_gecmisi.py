"""Simülasyon: geçmiş günlük özet, geçmişten türetilen varsayımlar ve çağrı × doluluk personel matrisi."""
import math
import pandas as pd

WORK_CODES={'WORK','MESAI','GECE'}
TRAINING_CODES={'EGITIM'}
DAY_NAMES=['Pazartesi','Salı','Çarşamba','Perşembe','Cuma','Cumartesi','Pazar']
MONTH_NAMES=['Oca','Şub','Mar','Nis','May','Haz','Tem','Ağu','Eyl','Eki','Kas','Ara']
OCCUPANCY_STEPS=(75,80,85,90)
CALL_STEPS=(-2,-1,0,1,2)


def _hours(start,end):
    a,b=pd.to_datetime(start,format='%H:%M',errors='coerce'),pd.to_datetime(end,format='%H:%M',errors='coerce')
    return ((b-a).dt.total_seconds()/3600)%24


def daily_frame(calls,interval,roster,people,start,end):
    """Seçili tarih aralığı için günlük satırlar. `_` ile başlayan sütunlar toplama içindir, tabloda gösterilmez."""
    days=pd.date_range(pd.Timestamp(start).normalize(),pd.Timestamp(end).normalize(),freq='D');key=days.strftime('%Y-%m-%d')
    out=pd.DataFrame(index=key)
    c=calls.assign(d=pd.to_datetime(calls.tarih).dt.strftime('%Y-%m-%d')).groupby('d')
    out['Çağrı']=c.cagri_sayisi.sum().reindex(key).fillna(0)
    out['_target']=c.answered_target.sum().reindex(key) if 'answered_target' in calls else float('nan')
    i=interval.assign(d=pd.to_datetime(interval.tarih).dt.strftime('%Y-%m-%d'),w=interval.answered*interval.aht_sec)
    g=i.groupby('d');out['_work_h']=(g.w.sum()/3600).reindex(key);out['_staff_h']=(g.staffed.sum()*.5).reindex(key)
    r=pd.DataFrame(roster)
    if r.empty:r=pd.DataFrame(columns=['date','employee_id','shift_code','start','end'])
    r['h']=_hours(r['start'],r['end']).where(r.shift_code.isin(WORK_CODES),0)
    by=r.groupby('date')
    count=lambda mask:r[mask].groupby('date').size().reindex(key).fillna(0).astype(int)
    out['_sched_h']=by.h.sum().reindex(key)
    out['Çalışan personel']=count(r.shift_code.isin(WORK_CODES))
    out['OFF']=count(r.shift_code=='OFF')
    out['Yıllık izin']=count(r.shift_code=='YILLIK_IZIN')
    out['Rapor']=count(r.shift_code=='RAPOR')
    out['Diğer kullanımlar']=count(~r.shift_code.isin(WORK_CODES|TRAINING_CODES|{'OFF','YILLIK_IZIN','RAPOR'}))
    out['Eğitim']=count(r.shift_code.isin(TRAINING_CODES))
    exits=pd.Series([str(p.get('employment_end'))[:10] for p in people if p.get('position','agent')=='agent' and p.get('employment_end')],dtype=object)
    out['İstifa']=exits.value_counts().reindex(key).fillna(0).astype(int)
    out['Total personel']=by.employee_id.nunique().reindex(key).fillna(0).astype(int)
    out=_ratios(out)
    out.insert(0,'Gün',[DAY_NAMES[d.weekday()] for d in days]);out.insert(0,'Tarih',days)
    return out.reset_index(drop=True)


def _ratios(frame):
    eff=100*frame._staff_h/frame._sched_h.replace(0,float('nan'))
    # Hatta olunan süre planlıyı aşamaz; aşıyorsa o günün vardiya planı eksiktir, oran gösterilmez.
    frame['Verimlilik (%)']=eff.where(eff<=100)
    frame['Doluluk (%)']=100*frame._work_h/frame._staff_h.replace(0,float('nan'))
    frame['Servis seviyesi (%)']=100*frame._target/frame['Çağrı'].replace(0,float('nan'))
    return frame


TABLE_COLUMNS=['Tarih','Gün','Verimlilik (%)','Doluluk (%)','Çağrı','Servis seviyesi (%)','Çalışan personel','OFF','Yıllık izin','Rapor','Diğer kullanımlar','Eğitim','İstifa','Total personel']


def period_frame(daily,monthly):
    """Grafik verisi: kısa aralıkta günlük, uzun aralıkta aylık (oranlar toplamlardan yeniden hesaplanır)."""
    if not monthly:
        result=daily.copy();result['Etiket']=result.Tarih.dt.strftime('%d.%m');return result
    month=daily.Tarih.dt.strftime('%Y-%m')
    sums=daily.groupby(month)[['Çağrı','_target','_work_h','_staff_h','_sched_h','İstifa']].sum(min_count=1)
    sums['Çalışan personel']=daily.groupby(month)['Çalışan personel'].mean().round(0)
    sums=_ratios(sums)
    sums['Etiket']=[f"{MONTH_NAMES[int(m[5:7])-1]} {m[:4]}" for m in sums.index]
    return sums.reset_index(drop=True)


def full_months(calls,count=3):
    dates=pd.to_datetime(calls.tarih);first,last=dates.min(),dates.max()
    months=pd.period_range(first,last,freq='M')
    full=[m for m in months if m.start_time>=first.normalize() and m.end_time.normalize()<=last.normalize()]
    return full[-count:]


def assumptions(calls,interval,roster,people,today):
    """Parametre ekranının varsayılanları: son tam ayların gerçekleşmesinden."""
    months=full_months(calls)
    if not months:return None
    start,end=months[0].start_time,months[-1].end_time.normalize()
    daily=daily_frame(calls,interval,roster,people,start,end)
    monthly_calls=daily.groupby(daily.Tarih.dt.to_period('M'))['Çağrı'].sum()
    c=calls[(pd.to_datetime(calls.tarih)>=start)&(pd.to_datetime(calls.tarih)<=end)]
    aht=float((c.aht_sec*c.answered).sum()/max(1,c.answered.sum()))
    i=interval[(pd.to_datetime(interval.tarih)>=start)&(pd.to_datetime(interval.tarih)<end+pd.Timedelta(days=1))]
    peak_share=float((i.groupby(pd.to_datetime(i.tarih).dt.to_period('M')).cagri_sayisi.max()/monthly_calls).mean())
    r=pd.DataFrame(roster);people_by={str(p['employee_id']):p for p in people}
    r['group']=r.employee_id.astype(str).map(lambda e:people_by.get(e,{}).get('work_type'))
    work=r[r.shift_code.isin(WORK_CODES)].copy();work['h']=_hours(work.start,work.end);work['m']=pd.to_datetime(work.date).dt.to_period('M')
    active=[p for p in people if p.get('position','agent')=='agent' and (not p.get('employment_end') or str(p['employment_end'])[:10]>str(today))]
    groups=[]
    from ortak.personel import WORK_LABELS
    for code,label in WORK_LABELS.items():
        g=work[work.group==code]
        days=g.groupby(['employee_id','m']).size().mean() if not g.empty else 22.
        groups.append({'Grup':label,'code':code,'Mevcut personel':sum(p.get('work_type')==code for p in active),
                       'Günlük çalışma (saat)':round(float(g.h.mean()),1) if not g.empty else 8.,'Aylık çalışma günü':round(float(days),1)})
    sums=daily[['_target','Çağrı','_work_h','_staff_h','_sched_h']].sum()
    year=pd.to_datetime(calls.tarih).dt.to_period('M');year_calls=calls.groupby(year).cagri_sayisi.sum().loc[full_months(calls,12)]
    headcount=daily['Total personel'].mean()
    return {'months':[str(m) for m in months],'calls':float(monthly_calls.mean()),'cv':float(100*year_calls.std(ddof=0)/year_calls.mean()) if len(year_calls)>1 else 3.,
            'aht':round(aht),'sl':float(100*sums._target/sums['Çağrı']),'occupancy':float(100*sums._work_h/sums._staff_h),
            'efficiency':float(100*sums._staff_h/sums._sched_h),'attrition':float(100*daily['İstifa'].sum()/len(months)/headcount) if headcount else 0.,
            'peak_share':peak_share,'groups':groups}


def month_label(period):
    p=pd.Period(period,'M');return f"{MONTH_NAMES[p.month-1]} {p.year}"


def call_levels(calls,cv):
    """Beklenen çağrının geçmiş aylık sapmasına göre 5 basamağı (bine yuvarlı)."""
    return [max(0,round(calls*(1+k*cv/100)/1000)*1000) for k in CALL_STEPS]


def person_hours(groups):
    total=sum(g['Mevcut personel'] for g in groups)
    if not total:return sum(g['Günlük çalışma (saat)']*g['Aylık çalışma günü'] for g in groups)/max(1,len(groups))
    return sum(g['Mevcut personel']*g['Günlük çalışma (saat)']*g['Aylık çalışma günü'] for g in groups)/total


def required_people(calls,aht,occupancy,shrink,hours):
    """Aylık iş yükü / hedef doluluk / (1-shrinkage) / kişi başı aylık saat."""
    if hours<=0 or occupancy<=0 or shrink>=100:return 0
    return math.ceil(calls*aht/3600/(occupancy/100)/(1-shrink/100)/hours)


def peak_agents(calls,peak_share,aht,sl,seconds):
    from modules.mesai_plani.personel_ihtiyaci import erlang_c_required_agents
    peak=calls*peak_share
    return int(erlang_c_required_agents(peak,aht,1800,sl/100,seconds,.85)['m']) if peak>0 else 0


def scenario_matrix(p):
    hours=person_hours(p['groups'])
    rows=[]
    for k,level in zip(CALL_STEPS,call_levels(p['calls'],p['cv'])):
        row={'Çağrı':level,'Basamak':k}
        for occ in OCCUPANCY_STEPS:row[occ]=required_people(level,p['aht'],occ,p['shrink'],hours)
        row['Tepe']=peak_agents(level,p['peak_share'],p['aht'],p['sl'],p['seconds'])
        rows.append(row)
    return pd.DataFrame(rows),hours


def available_people(p,today):
    ahead=max(0,(pd.Period(p['month'],'M')-pd.Period(pd.Timestamp(today),'M')).n)
    return sum(g['Mevcut personel'] for g in p['groups'])*(1-p['attrition']/100)**ahead,ahead


def action_report(p,matrix,available,ahead,occupancy):
    """Onaya giden aksiyonun kısa gerekçe raporu: seçili dolulukta ihtiyaç, kapasite ve kötü senaryo."""
    row=lambda step:matrix[matrix['Basamak']==step].iloc[0]
    expected,worst=row(0),row(max(CALL_STEPS))
    need=int(expected[occupancy]);worst_need=int(worst[occupancy]);capacity=int(round(available))
    total=sum(int(g['Mevcut personel']) for g in p['groups'])
    hours=person_hours(p['groups'])
    return {'month':p['month'],'occupancy':occupancy,'calls':int(expected['Çağrı']),'worst_calls':int(worst['Çağrı']),'cv':float(p['cv']),
            'need':need,'worst_need':worst_need,'range':[int(matrix[occupancy].min()),int(matrix[occupancy].max())],'current':total,'available':capacity,'ahead':ahead,
            'gap':capacity-need,'worst_gap':capacity-worst_need,'hire':max(0,need-capacity),'worst_hire':max(0,worst_need-capacity),
            'aht':int(p['aht']),'shrink':float(p['shrink']),'hours':round(hours),'attrition':float(p['attrition']),'sl':int(p['sl']),'seconds':int(p['seconds']),
            'peak':int(expected['Tepe']),'history_calls':p.get('history_calls'),'history_span':p.get('history_span')}


def _n(value):return f'{value:,.0f}'.replace(',','.')


def report_lines(r):
    """Raporun başlığı ve maddeleri (yalın metin)."""
    month=month_label(r['month'])
    if r['hire']:headline=f"{month} için %{r['occupancy']} dolulukta {r['need']} kişi gerekiyor; kullanılabilir {r['available']} kişi ile {r['hire']} kişi açık var."
    elif r['worst_hire']:headline=f"{month} beklenen çağrıda kadro yetiyor (+{r['gap']}), ancak çağrı +2 sapmaya çıkarsa {r['worst_hire']} kişi açık oluşuyor."
    else:headline=f"{month} için kadro beklenen ve kötü senaryoda yetiyor (beklenen +{r['gap']}, kötü senaryo +{r['worst_gap']} kişi)."
    history=f" · geçmiş ortalama {_n(r['history_calls'])}" + (f" ({r['history_span']})" if r.get('history_span') else '') if r.get('history_calls') else ''
    lines=[('Çağrı beklentisi',f"{_n(r['calls'])} çağrı{history} · aylık sapma ±%{r['cv']:.1f}"),
           ('İhtiyaç',f"%{r['occupancy']} dolulukta {r['need']} kişi · çağrı aralığına göre {r['range'][0]}–{r['range'][1]} kişi"),
           ('Kapasite',f"Bugün {r['current']} kişi · {r['ahead']} aylık istifa (aylık %{r['attrition']:.2f}) sonrası {r['available']} kişi"),
           ('Kötü senaryo',f"+2 sapma {_n(r['worst_calls'])} çağrı → {r['worst_need']} kişi · fark {'+' if r['worst_gap']>=0 else '−'}{abs(r['worst_gap'])}"),
           ('Servis hedefi',f"%{r['sl']} / {r['seconds']} sn · en yoğun yarım saatte {r['peak']} kişi hatta olmalı"),
           ('Varsayımlar',f"AHT {r['aht']} sn · shrinkage %{r['shrink']:.1f} · kişi başı {r['hours']} saat/ay")]
    if r['hire']:advice=f"{r['hire']} kişilik alım ({r['worst_hire']} kişiye kadar kötü senaryo payı)."
    elif r['worst_hire']:advice=f"Şimdilik alım gerekmiyor; kötü senaryo için {r['worst_hire']} kişilik yedek alım planı."
    else:advice='Ek alım gerekmiyor.'
    return headline,lines,advice


def report_html(r,kind='',reason=''):
    from html import escape
    headline,lines,advice=report_lines(r)
    color='#bd6262' if r['hire'] else ('#c18e44' if r['worst_hire'] else '#2f8b69')
    rows=''.join(f'<div style="display:grid;grid-template-columns:8.5rem minmax(0,1fr);gap:10px;padding:6px 0;border-top:1px solid #edf3f6"><span style="color:#6b808b;font-size:var(--wfm-fs-sm)">{escape(a)}</span><span style="color:#24485a;font-size:var(--wfm-fs-md)">{escape(b)}</span></div>' for a,b in lines)
    note=f'<div style="margin-top:8px;font-size:var(--wfm-fs-sm);color:#4b6573"><b>Talep eden notu:</b> {escape(reason)}</div>' if reason else ''
    title=escape((kind+' · ' if kind else '')+month_label(r['month']))
    return (f'<div style="border:1px solid #dce7ed;border-left:5px solid {color};border-radius:14px;padding:14px 16px;background:#fff">'
            f'<div style="font-size:var(--wfm-fs-xs);letter-spacing:.06em;color:{color};font-weight:700">İHTİYAÇ RAPORU · {title}</div>'
            f'<div style="font-size:var(--wfm-fs-lg);font-weight:700;color:#24485a;margin:6px 0 8px">{escape(headline)}</div>{rows}'
            f'<div style="margin-top:8px;padding:8px 10px;border-radius:10px;background:{color}12;color:{color};font-size:var(--wfm-fs-md)"><b>Öneri:</b> {escape(advice)}</div>{note}</div>')
