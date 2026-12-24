# Ortak / Planlama Gorunumu — bu ekranın / servisin uygulama kodu.
import math
import pandas as pd
import streamlit as st
from ortak.planlama import shortage_summary


def period_banner(state):
    ctx=state.get('plan_ctx') or {}
    if not ctx.get('start') or not ctx.get('end'):
        st.info('Plan Dönem Seçimi ekranında tarih aralığını belirleyin.');return None
    start,end=pd.Timestamp(ctx['start']),pd.Timestamp(ctx['end'])
    st.markdown(f'<div style="display:inline-block;background:#edf6f9;border:1px solid #cbdfe9;border-radius:12px;padding:10px 18px;font-weight:650;color:#244b60;margin:4px 0 16px">{start:%d.%m.%Y} → {end:%d.%m.%Y} · {(end-start).days+1} gün</div>',unsafe_allow_html=True)
    if not state.get('plan_ctx_confirmed'):
        st.warning('Bu dönem henüz onaylı değil. Plan Dönem Seçimi ekranından onaylayın.')
    return ctx


def coverage_controls(state):
    from ortak.calisma_alani_deposu import save_keys
    state['planning_exclude_early_hours']=st.toggle('03:00–08:00 aralığını ihtiyaç sayacından çıkar',value=state.get('planning_exclude_early_hours',False),key='planning_early_toggle')
    save_keys(state)


def _ring(column,label,value,portion,color,note=''):
    from html import escape
    from ortak.modern_kartlar import ring_card,portion_gradient
    column.markdown(ring_card(label,escape(str(value)),portion_gradient(portion,color),color,escape(note),min_height=226),unsafe_allow_html=True)


def coverage_metrics(coverage):
    """Yüzde halkalarının kullandığı tek ve test edilebilir hesap."""
    frame=coverage.copy()
    if 'Sayaca Dahil' in frame:frame=frame[frame['Sayaca Dahil']]
    required=pd.to_numeric(frame.get('İhtiyaç',pd.Series(dtype=float)),errors='coerce').fillna(0).clip(lower=0)
    assigned=pd.to_numeric(frame.get('Atanan',pd.Series(dtype=float)),errors='coerce').fillna(0).clip(lower=0)
    served=float(pd.concat([assigned,required],axis=1).min(axis=1).sum())
    needed=float(required.sum());missing=(required-assigned).clip(lower=0);excess=(assigned-required).clip(lower=0);active=required>1e-8
    return {'needed':needed,'served':served,'left':float(missing.sum()),'excess':float(excess.sum()),
            'missing':missing,'active':active,'missing_slots':int(((missing>1e-8)&active).sum()),
            'excess_slots':int((excess>1e-8).sum()),'covered_slots':int(((missing<=1e-8)&active).sum()),
            'total_slots':int(active.sum()),'rate':served/needed if needed else 1.}


def coverage_summary(result,title='Yerleştirmelerin İhtiyaca Etkisi'):
    coverage=result['coverage']
    if 'Sayaca Dahil' in coverage:coverage=coverage[coverage['Sayaca Dahil']]
    summary=coverage
    if 'Aktarılan kişi' in coverage and 'Toplam brüt ihtiyaç' in coverage:
        summary=coverage.assign(Atanan=coverage['Atanan']+coverage['Aktarılan kişi'],İhtiyaç=coverage['Toplam brüt ihtiyaç'])
    metrics=coverage_metrics(summary)
    needed,served,left,excess=metrics['needed'],metrics['served'],metrics['left'],metrics['excess']
    missing=metrics['missing'];slots=metrics['missing_slots'];excess_slots=metrics['excess_slots'];covered_slots=metrics['covered_slots'];total=metrics['total_slots'];rate=metrics['rate']
    st.markdown('### '+title)
    first=st.columns(3);second=st.columns(3)
    _ring(first[0],'İhtiyaç karşılama oranı',f'%{100*rate:.1f}',rate,'#14977f','Tüm yarım saatlerde karşılanan toplam ihtiyaç')
    _ring(first[1],'Karşılanan 30 dk ihtiyacı',f'{served:.0f} kişi',rate,'#287f9c',f'Toplam {served/2:.1f} personel-saat')
    _ring(first[2],'Eksik kalan 30 dk ihtiyacı',f'{left:.0f} kişi',left/needed if needed else 0,'#d86c60',f'Toplam {left/2:.1f} personel-saat')
    _ring(second[0],'Tam karşılanan yarım saat',f'{covered_slots} dilim',covered_slots/total if total else 1,'#5588b0',f'Toplam {total} dilim')
    _ring(second[1],'Eksik yarım saat',f'{slots} dilim',slots/total if total else 0,'#e8a33d',f'En yüksek eksik {missing.max():.0f} kişi' if total else '')
    _ring(second[2],'Fazladan planlanan',f'{excess:.0f} kişi',excess/(needed+excess) if needed+excess else 0,'#3d9a6b',f'{excess_slots} yarım saat · {excess/2:.1f} personel-saat')
    if excess:st.info('Yeşil + hücreler ihtiyacın üzerinde planlanan kapasiteyi gösterir. Yeni otomatik atamalar tanımlı fazla personel sınırını korur.')
    if 'Shrinkage (%)' in coverage and 'Planlanan Agent' in coverage:
        from ortak.erlang_gunluk import render as daily_erlang
        daily_erlang(result['coverage'], title, result.get('breaks'))
    if result.get('breaks') is not None and result.get('staff'):
        from ortak.statu_haklari import balance
        rights=balance(st.session_state,result.get('plan',[]),result['staff'],result['breaks'])
        meal=[r for r in result['breaks'] if r.get('kind')=='Yemek']
        breaks=[r for r in result['breaks'] if r.get('kind')=='Mola']
        coaching=[r for r in result['breaks'] if r.get('kind')=='Koçluk Alanı']
        counted=coverage[coverage['Sayaca Dahil']] if 'Sayaca Dahil' in coverage else coverage
        counted_intervals=set()
        for raw in counted.to_dict('records'):
            begin=pd.Timestamp(raw['Tarih']).normalize()+pd.Timedelta(minutes=(int(raw['Slot'])-1)*30)
            counted_intervals.add(begin)
        def scoped(items):
            output=[]
            for row in items:
                if not row.get('start') or not row.get('end'):continue
                begin,end=pd.Timestamp(row['start']),pd.Timestamp(row['end']);parts={}
                for left in pd.date_range(begin.floor('30min'), end, freq='30min'):
                    if left not in counted_intervals:
                        continue
                    right = left + pd.Timedelta(minutes=30)
                    minutes=max(0.,(min(end,right)-max(begin,left)).total_seconds()/60)
                    if minutes:parts[str(left.date())]=parts.get(str(left.date()),0.)+minutes
                if parts:output.append({**row,'_minutes':sum(parts.values()),'_days':parts})
            return output
        meal= scoped(meal);breaks=scoped(breaks);coaching=scoped(coaching)
        def minutes(items,capacity=False):return sum(r['_minutes']*(int(r.get('remaining_capacity',r.get('capacity',1))) if capacity else 1) for r in items)
        def daily_counts(items,value=lambda rows:len({str(r.get('employee_id')) for r in rows})):
            grouped={}
            for row in items:
                raw_days=row.get('_days') or ({str(row.get('date'))[:10]:1} if row.get('date') else {})
                for raw in raw_days:grouped.setdefault(raw,[]).append(row)
            from ortak.cagri_tahmin_servisi import DAY_NAMES
            return [(DAY_NAMES[pd.Timestamp(day).weekday()],value(rows)) for day,rows in sorted(grouped.items())]
        st.markdown('#### Planlanan Statüler ve Kalan Kapasite')
        missing_items=[{'date':r.get('date'),'value':float(r.get('Eksik (dk)',0))} for r in rights if r.get('date')]
        from ortak.modern_kartlar import breakdown_cards,hms
        meal_days=daily_counts(meal);break_days=daily_counts(breaks);coaching_days=daily_counts(coaching,lambda rows:sum(int(r.get('remaining_capacity',1)) for r in rows))
        missing_days=[(day,hms(value)) for day,value in daily_counts(missing_items,lambda rows:sum(r['value'] for r in rows))]
        # Shrinkage açığında kişi sayısı, dağıtılamayan süresi olan benzersiz personeldir.
        missing_people='—' if any(r.get('Kural hatası') for r in rights) else len({str(r.get('employee_id')) for r in rights if r.get('Eksik (dk)')})
        status_values=[('Yemek planı',sum(value for _,value in meal_days),minutes(meal),'#258f94','kişi',meal_days),('Mola planı',sum(value for _,value in break_days),minutes(breaks),'#7c69b0','kişi',break_days),('Shrinkage açığı',missing_people,sum(r['Eksik (dk)'] for r in rights),'#c07845','kişi · eksik kalan',missing_days),('Açık koçluk',sum(value for _,value in coaching_days),minutes(coaching,True),'#398a60','adet',coaching_days)]
        # Solda üstte kişi/adet, altta toplam süre ayrı iç kartlarda durur.
        breakdown_cards([(label,[(count,unit),(hms(total),'sa : dk : sn')],days) for label,count,total,color,unit,days in status_values],
                        colors=[value[3] for value in status_values])
        missing_rights=[r for r in rights if r['Eksik (dk)'] or r['Fazla (dk)'] or r.get('Kural hatası')]
        if missing_rights:st.dataframe(pd.DataFrame(missing_rights).drop(columns=['employee_id']).rename(columns={'date':'Tarih'}),hide_index=True,use_container_width=True)
    if 'Shrinkage statü bütçesi' in coverage and 'Mola kaybı' in coverage:
        from ortak.modern_kartlar import inset_cards,hms
        # Sütunlar yarım saatlik kişi birimidir; 30 ile çarpınca dakika olur.
        budget_units=float(coverage['Shrinkage statü bütçesi'].sum());planned_units=float(coverage['Mola kaybı'].sum());assigned_units=max(0.,float(pd.to_numeric(coverage.get('Brüt Atanan',coverage['Atanan']),errors='coerce').fillna(0).sum()))
        over=(coverage['Mola kaybı']-coverage['Shrinkage statü bütçesi']).clip(lower=0)
        idle=(coverage['Shrinkage statü bütçesi']-coverage['Mola kaybı']).clip(lower=0)
        st.markdown('#### Statü Planı Ayrılan Kapasiteye Uygun mu?')
        st.caption('Yemek, mola ve koçluk için çalışma süresinden bir pay ayrılır. Kartlar bu payın ne kadarının planlandığını, ne kadarının boşta kaldığını ve nerede aşıldığını gösterir.')
        budget_rate=100*budget_units/assigned_units if assigned_units else 0;use_rate=100*planned_units/budget_units if budget_units else (100 if planned_units else 0)
        idle_rate=100*float(idle.sum())/budget_units if budget_units else 0;over_slots=int((over>1e-8).sum())
        inset_cards([
            ('1 · Statüler için ayrılan süre',[(hms(30*budget_units),'sa : dk : sn'),(f'%{budget_rate:.1f}','planlanan çalışmanın payı')]),
            ('2 · Planlanan statü süresi',[(hms(30*planned_units),'sa : dk : sn'),(f'%{use_rate:.1f}','ayrılan sürenin kullanılan kısmı')]),
            ('3 · Boşta kalan ayrılan süre',[(hms(30*float(idle.sum())),'sa : dk : sn'),(f'%{idle_rate:.1f}','ayrılan sürenin kullanılmayan kısmı')]),
            ('4 · Payı aşan statü süresi',[(hms(30*float(over.sum())),'sa : dk : sn'),(f'{over_slots} / {len(over)}','payı aşan yarım saat')]),
        ],colors=['#258f94','#7c69b0','#398a60','#c07845' if over_slots else '#5878aa'])
        if (over>1e-8).any():st.warning(f'{int((over>1e-8).sum())} yarım saatte planlanan statülerin süresi, o dilime ayrılan süreyi aştı. Bu dilimlerde toplam {30*over.sum():.0f} dakika daha az çağrı karşılama süresi kaldı.')
        else:st.caption('Planlanan statüler seçilen shrinkage bütçesi içinde; kapasiteden ikinci kez düşülmez.')
    workload_efficiency_summary(result)


def workload_efficiency_summary(result,title='Planlanan Süre, Çağrı Kapasitesi ve Verimlilik'):
    """Taslak ve onay ekranlarında aynı, insan-okur süre özetini göster."""
    from modules.vardiya_plani.vardiya_motoru import bounds
    plan=result.get('plan',[]);items=[r for r in result.get('breaks',[]) if r.get('status')!='İptal']
    work_minutes=sum((span[1]-span[0]).total_seconds()/60 for row in plan if (span:=bounds(row)))
    def item_minutes(kind):
        return sum((pd.Timestamp(row['end'])-pd.Timestamp(row['start'])).total_seconds()/60 for row in items if row.get('kind')==kind and row.get('start') and row.get('end'))
    meal_minutes=item_minutes('Yemek');break_minutes=item_minutes('Mola')
    coaching_minutes=item_minutes('Koçluk')
    open_coaching=sum((pd.Timestamp(row['end'])-pd.Timestamp(row['start'])).total_seconds()/60*int(row.get('remaining_capacity',row.get('capacity',1))) for row in items if row.get('kind')=='Koçluk Alanı' and row.get('start') and row.get('end'))
    rules=result.get('rules',{}).get('work_type',{});people={str(p['employee_id']):p for p in result.get('staff',[])}
    report_minutes=0.
    for row in plan:
        if row.get('shift_code')!='RAPOR':continue
        group=people.get(str(row.get('employee_id')),{ }).get('work_type');rule=rules.get(group,{})
        report_minutes+=60*float(rule.get('shift_total_hours',rule.get('shift_total_hours_max',0)) or 0)
    coverage=result.get('coverage',pd.DataFrame());net_minutes=0.
    if not coverage.empty:
        counted=coverage[coverage['Sayaca Dahil']] if 'Sayaca Dahil' in coverage else coverage
        source='Net Agent' if 'Net Agent' in counted else 'İhtiyaç';net_minutes=float(pd.to_numeric(counted[source],errors='coerce').fillna(0).clip(lower=0).sum())*30
    planned_loss=meal_minutes+break_minutes+coaching_minutes+report_minutes
    outside=sum((span[1]-span[0]).total_seconds()/60 for row in plan
                if (row.get('support') or not row.get('call_capacity',True)) and (span:=bounds(row)))
    outside_status=sum((pd.Timestamp(r['end'])-pd.Timestamp(r['start'])).total_seconds()/60 for r in items
                       if not r.get('call_capacity',True) and r.get('kind') in ('Mola','Yemek','Koçluk'))
    call_minutes=max(0.,work_minutes-outside-planned_loss+outside_status)
    utilization=100*min(call_minutes,net_minutes)/call_minutes if call_minutes else 0.
    from ortak.modern_kartlar import hms as duration,inset_cards
    st.markdown('#### '+title)
    unit='sa : dk : sn'
    cards=[('Planlanan toplam çalışma',[(duration(work_minutes),unit)]),('Net çağrı ihtiyacı',[(duration(net_minutes),unit)]),('Yemek',[(duration(meal_minutes),unit)]),('Mola',[(duration(break_minutes),unit)]),('Koçluk',[(duration(coaching_minutes),unit)]),('Rapor',[(duration(report_minutes),unit)]),('Çağrıya ayrılabilir süre',[(duration(call_minutes),unit)]),('Ortalama kapasite kullanımı',[(f'%{utilization:.1f}','net ihtiyaca giden pay')])]
    inset_cards(cards,min_width=170,per_row=4)
    st.caption(f'Koçluk için ayrılabilecek süre {duration(open_coaching)} (sa : dk : sn). Kapasite kullanımı, çağrıya ayrılabilir sürenin net ihtiyacı karşılamak için kullanılan payını gösterir.')


def headcount(result):
    """Personeli, ihtiyaca sayılan en az bir vardiyası olup olmadığına göre ayır.

    Döner: (dahil kimlikleri, {dahil olmayan kimlik: neden}); ikisinin toplamı plandaki personeldir.
    """
    from modules.vardiya_plani.vardiya_motoru import bounds
    included,working,outside={},set(),set()
    ids=[str(p['employee_id']) for p in result.get('staff',[])]
    for row in result.get('plan',[]):
        eid=str(row['employee_id'])
        if row.get('manual_required') or row.get('call_capacity') is False:outside.add(eid)
        if not bounds(row):continue
        working.add(eid)
        if not row.get('support') and row.get('call_capacity',True):included[eid]=True
    excluded={eid:'Çağrı kapasitesine sayılmıyor' if eid in working|outside else 'Vardiya yazılmadı' for eid in ids if eid not in included}
    return [eid for eid in ids if eid in included],excluded


def roster_summary(result,title='Grup Bazlı Plan Özeti'):
    """Taslak ve onay ekranlarında aynı sayım tanımını kullan."""
    from ortak.personel import WORK_LABELS
    staff=result.get('staff',[]);rows=result.get('plan',[]);people={str(p['employee_id']):p for p in staff}
    if not rows:return
    st.markdown('### '+title)
    from ortak.modern_kartlar import breakdown_cards
    from ortak.cagri_tahmin_servisi import DAY_NAMES
    from ortak.planlama import LEAVE_LABELS
    labels={'OFF':'OFF','GECE':'Gece','YILLIK_IZIN':'Yıllık izin','RAPOR':'Rapor','UCRETSIZ_IZIN':'Ücretsiz izin','WORK':'Çalışma','MESAI':'Çalışma'}
    statuses=['Çalışma','OFF','Gece','Yıllık izin','Rapor','Ücretli izin','Ücretsiz izin','Diğer']
    frame=pd.DataFrame([{'Tarih':str(r['date'])[:10],'Personel':str(r['employee_id']),'Grup':people.get(str(r['employee_id']),{}).get('work_type',r.get('group')),'Statü':labels.get(r['shift_code'],'Ücretli izin' if r['shift_code'] in LEAVE_LABELS else 'Diğer')} for r in rows]).drop_duplicates(['Tarih','Personel'],keep='last')
    cards=[]
    for label in ['Toplam personel',*statuses[1:]]:
        subset=frame if label=='Toplam personel' else frame[frame['Statü']==label]
        def count(part):return part.Personel.nunique() if label=='Toplam personel' else len(part)
        cards.append((label,count(subset),[(name,count(subset[subset.Grup==group])) for group,name in WORK_LABELS.items()]))
    included,excluded=headcount(result)
    for label,ids in [('Vardiya sayısına dahil',included),('Vardiya sayısına dahil değil',excluded)]:
        cards.append((label,len(ids),[(name,sum(people[i].get('work_type')==group for i in ids)) for group,name in WORK_LABELS.items()]))
    breakdown_cards(cards)
    if excluded:
        off=sum(1 for i in excluded.values() if i=='Vardiya yazılmadı')
        st.caption(f'Dahil olmayan {len(excluded)} personelin {len(excluded)-off} kişisi çağrı kapasitesine sayılmıyor (hariç tutulan veya destek), {off} kişisine bu dönemde çalışma vardiyası yazılmadı.')
        with st.expander('Vardiya sayısına dahil olmayan personel'):
            st.dataframe(pd.DataFrame([{'Personel':people[i].get('full_name',i),'Sicil no':people[i].get('sicil_no') or i,'Grup':WORK_LABELS.get(people[i].get('work_type'),people[i].get('work_type')),'Neden':why} for i,why in excluded.items()]),hide_index=True,use_container_width=True)
    st.caption('Toplam personel benzersiz kişileri, statüler kişi-günleri gösterir. Ücretli izin; evlilik, doğum, taşınma, mazeret ve bayram izinlerini kapsar. Yıllık izin ayrı gösterilir.')
    matrix=pd.crosstab(frame['Statü'],frame.Tarih).reindex(statuses,fill_value=0)
    matrix.columns=[pd.Timestamp(d).strftime('%d.%m.%Y')+' '+DAY_NAMES[pd.Timestamp(d).weekday()] for d in matrix.columns]
    tones=dict(zip(statuses,['#e7f5ef','#e8f1fb','#eeeafb','#f8e9ee','#f9eee4','#f7edf4','#f2edf5','#eef2f4']))
    # Streamlit displays a DataFrame index with its own fixed theme. Render
    # the status as a data column so its colour also appears in the grid.
    matrix=matrix.reset_index()
    ink=dict(zip(statuses,['#216c50','#295c87','#60428a','#974b6c','#9a542d','#8d4c86','#654b86','#495d6b']))
    def row_style(row):
        name=row['Statü']
        background=f'background-color:{tones[name]};'
        return [background+f'color:{ink[name]};font-weight:bold']+[background+'color:#263e4b;text-align:center']*(len(row)-1)
    st.dataframe(matrix.style.apply(row_style,axis=1),hide_index=True,use_container_width=True)


def erlang_summary_values(result):
    coverage=result.get('coverage',pd.DataFrame())
    if coverage.empty:return []
    if 'Sayaca Dahil' in coverage:coverage=coverage[coverage['Sayaca Dahil']]
    specs=[('AHT','AHT (sn)',' sn'),('Hedef servis seviyesi','Hedef SL (%)','%'),('Beklenen servis seviyesi','SL (model) (%)','%'),('Hedef yanıt süresi','Hedef süre (sn)',' sn'),('Ortalama doluluk','Doluluk (%)','%'),('Ortalama shrinkage','Shrinkage (%)','%')]
    values=[]
    for label,column,suffix in specs:
        if column not in coverage:continue
        series=pd.to_numeric(coverage[column],errors='coerce').dropna()
        if series.empty:continue
        value=float(series.mean());shown=f'{value:.0f}' if abs(value-round(value))<.05 else f'{value:.1f}'
        values.append((label,shown+suffix))
    return values


def erlang_summary_cards(result):
    values=erlang_summary_values(result)
    if not values:return
    st.markdown('### Erlang C · Planlama Parametreleri')
    from ortak.modern_kartlar import metric_cards
    metric_cards(values,equal_height=True)


def daily_coverage_summary(result,title='Günlük İhtiyaç Karşılama'):
    """Taslak ve onay ekranlarında aynı günlük karşılama halkalarını göster."""
    coverage=result.get('coverage',pd.DataFrame())
    if coverage.empty:return
    st.markdown('### '+title)
    days=sorted(pd.to_datetime(coverage['Tarih']).dt.normalize().unique())
    from html import escape
    from ortak.cagri_tahmin_servisi import DAY_NAMES
    from ortak.modern_kartlar import ring_card,ring_grid,portion_gradient
    cards=[]
    for day in days:
        frame=coverage[pd.to_datetime(coverage.Tarih).dt.normalize()==pd.Timestamp(day)]
        rate=coverage_metrics(frame)['rate']
        cards.append(ring_card(DAY_NAMES[pd.Timestamp(day).weekday()],f'%{100*rate:.0f}',portion_gradient(rate,'#278b83'),'#278b83',pd.Timestamp(day).strftime('%d.%m')))
    ring_grid(cards)


def daily_gap_summary(result,title='Günlük Eksik ve Fazla Özeti'):
    """Onay ekranlarında her günün eksik ve fazla 30 dk kapasitesini göster."""
    from html import escape
    from ortak.cagri_tahmin_servisi import DAY_NAMES
    coverage=result.get('coverage',pd.DataFrame()).copy()
    if coverage.empty:return
    coverage=comparison_slots(coverage)
    coverage=coverage[coverage['Sayaca Dahil']]
    st.markdown('### '+title)
    days=sorted(coverage['Tarih'].unique())
    from ortak.modern_kartlar import ring_card,ring_grid
    cards=[]
    for raw_day in days:
        day=pd.Timestamp(raw_day);frame=coverage[coverage['Tarih']==day]
        need=pd.to_numeric(frame['İhtiyaç'],errors='coerce').fillna(0);assigned=frame['Karşılaştırılan personel']
        missing=float((need-assigned).clip(lower=0).sum());excess=float((assigned-need).clip(lower=0).sum());scale=max(1.,float(need.sum())+excess)
        missing_deg=min(360.,360*missing/scale);excess_deg=min(360.-missing_deg,360*excess/scale);end=missing_deg+excess_deg
        value=f'<span><span style="color:#b9524b">−{math.ceil(missing)}</span><br><span style="color:#2d8659">+{math.ceil(excess)}</span></span>'
        gradient=f'#d66c63 0deg {missing_deg:.1f}deg,#3d9a6b {missing_deg:.1f}deg {end:.1f}deg,#e9eef2 {end:.1f}deg 360deg'
        cards.append(ring_card(DAY_NAMES[day.weekday()],value,gradient,'#5f7f8c','Kırmızı eksik · Yeşil fazla<br>30 dakikalık personel toplamı',f'{day:%d.%m.%Y}'))
    ring_grid(cards)



def shortage_matrix(coverage,start,signed=False):
    from ortak.cagri_tahmin_servisi import DAY_NAMES
    week=pd.Timestamp(start).normalize()
    days=pd.date_range(week,periods=7)
    df=coverage.copy()
    if signed:df['Eksik']=df['Eksik']-df['Fazla']
    if 'Sayaca Dahil' in df:df.loc[~df['Sayaca Dahil'],'Eksik']=float('nan')
    df['Tarih']=pd.to_datetime(df.Tarih).dt.normalize()
    table=df.pivot_table(index='Slot',columns='Tarih',values='Eksik',aggfunc=lambda v:v.sum(min_count=1)).reindex(index=range(1,49),columns=days)
    table.columns=[d.strftime('%d.%m')+' '+DAY_NAMES[d.weekday()] for d in days]
    table.index=[f'{(s-1)//2:02d}:{((s-1)%2)*30:02d}–{s//2:02d}:{(s%2)*30:02d}' for s in range(1,49)]
    table.index.name='Yarım saat';return table


def styled_shortage_matrix(matrix,excess=False,human=False):
    positive=float(matrix.where(matrix>0).max().max()) if (matrix>0).any().any() else 0
    negative=abs(float(matrix.where(matrix<0).min().min())) if (matrix<0).any().any() else 0
    def color(value):
        if pd.isna(value):return 'background-color:#eef2f6;color:#64748b;text-align:center'
        if abs(float(value))<1e-9:return 'background-color:#f4f6f8;color:#657681;text-align:center;font-weight:600'
        if excess and value>0:
            intensity=min(1.,float(value)/max(1.,positive));return f'background-color:rgb({int(235-205*intensity)},{int(250-120*intensity)},{int(240-150*intensity)});color:{"white" if intensity>.5 else "#17533d"};text-align:center'
        if value<0:
            intensity=min(1.,abs(float(value))/max(1.,negative));return f'background-color:rgb({int(228-190*intensity)},{int(248-115*intensity)},{int(232-135*intensity)});color:{"white" if intensity>.5 else "#17533d"};text-align:center;font-weight:650'
        ratio=min(1,float(value)/positive) if positive else 0
        red=255;green=int(247-120*ratio);blue=int(245-120*ratio)
        return f'background-color:rgb({red},{green},{blue});color:{"white" if ratio>.58 else "#6d2424"};text-align:center;font-weight:650'
    styles=matrix.map(color)
    # Staffing is shown as whole people in screens. The optional legacy format
    # stays available for exports/tests that explicitly rely on raw decimals.
    if human:
        display=matrix.map(lambda v:'—' if pd.isna(v) else ('+'+str(math.ceil(abs(float(v)))) if v<0 else str(math.ceil(float(v)))))
    else:
        display=matrix.map(lambda v:'—' if pd.isna(v) else ('+'+f'{abs(v):.2f}' if v<0 else f'{v:.2f}'))
    return display.style.apply(lambda _:styles,axis=None)


def comparison_slots(coverage):
    df=coverage.copy()
    df['Tarih']=pd.to_datetime(df['Tarih']).dt.normalize();assigned='Brüt Atanan' if 'Brüt Atanan' in df else 'Atanan'
    if 'Aktarılan kişi' in df and 'Toplam brüt ihtiyaç' in df:
        df[assigned] = df[assigned] + df['Aktarılan kişi']
        df['İhtiyaç'] = df['Toplam brüt ihtiyaç']
    if 'Sayaca Dahil' not in df:df['Sayaca Dahil']=True
    df['Karşılaştırılan personel']=df[assigned]
    return df.groupby(['Slot','Tarih'],as_index=False).agg({'İhtiyaç':'sum','Karşılaştırılan personel':'sum','Sayaca Dahil':'all'})


def coverage_comparison_matrix(coverage,start):
    """Brüt atanan/ihtiyaç ve farkı aynı hücrede gösteren haftalık matris."""
    from ortak.cagri_tahmin_servisi import DAY_NAMES
    days=pd.date_range(pd.Timestamp(start).normalize(),periods=7)
    grouped=comparison_slots(coverage)
    values={(int(r['Slot']),pd.Timestamp(r['Tarih'])):(float(r['Karşılaştırılan personel']),float(r['İhtiyaç'])) for r in grouped.to_dict('records') if bool(r['Sayaca Dahil'])}
    table=pd.DataFrame(index=range(1,49),columns=days,dtype=object)
    for slot in table.index:
        for day in days:table.at[slot,day]=values.get((slot,pd.Timestamp(day)))
    table.columns=[d.strftime('%d.%m')+' '+DAY_NAMES[d.weekday()] for d in days]
    table.index=[f'{(s-1)//2:02d}:{((s-1)%2)*30:02d}–{s//2:02d}:{(s%2)*30:02d}' for s in range(1,49)];table.index.name='Yarım saat'
    return table


def styled_coverage_comparison(matrix):
    deltas=[value[0]-value[1] for value in matrix.to_numpy().ravel() if isinstance(value,tuple)]
    scale=max([abs(value) for value in deltas],default=1.) or 1.
    def style(value):
        if not isinstance(value,tuple):return 'background-color:#eef2f6;color:#64748b;text-align:center'
        delta=value[0]-value[1];strength=min(1.,abs(delta)/scale)
        if delta<-.001:return f'background-color:rgba(218,91,82,{.12+.68*strength});color:#762d29;text-align:center;font-weight:700'
        if delta>.001:return f'background-color:rgba(48,151,102,{.12+.68*strength});color:#195c3d;text-align:center;font-weight:700'
        return 'background-color:#f3f6f8;color:#536873;text-align:center;font-weight:650'
    def label(value):
        if not isinstance(value,tuple):return '—'
        assigned,need=value;delta=assigned-need;sign='+' if delta>0 else '−' if delta<0 else ''
        return f'{math.ceil(assigned)}/{math.ceil(need)} · {sign}{math.ceil(abs(delta)) if abs(delta)>.001 else 0}'
    styles=matrix.map(style);display=matrix.map(label)
    return display.style.apply(lambda _:styles,axis=None)


def render_shortages(result,key='gap',actions=True):
    coverage=result['coverage'];missing,daily=shortage_summary(coverage)
    st.markdown('### Haftalık Eksik Personel')
    if coverage.empty:st.info('İhtiyaç verisi bulunamadı.');return
    dates=pd.to_datetime(coverage.Tarih)
    first=dates.min().normalize()-pd.Timedelta(days=dates.min().weekday())
    weeks=list(pd.date_range(first,dates.max(),freq='7D'))
    week=st.selectbox('Gösterilecek hafta',weeks,format_func=lambda d:f'{d:%d.%m.%Y} – {d+pd.Timedelta(days=6):%d.%m.%Y}',key=key+'_week') if len(weeks)>1 else first
    selected_days=pd.date_range(week,periods=7)
    daily_coverage_summary({'coverage':coverage[coverage['Tarih'].astype(str).str[:10].isin({str(d.date()) for d in selected_days})]},'Günlük İhtiyaç Karşılama')
    matrix=coverage_comparison_matrix(coverage,week)
    if 'Aktarılan kişi' in coverage:
        counted = dates.dt.normalize().isin(selected_days)
        if 'Sayaca Dahil' in coverage:
            counted &= coverage['Sayaca Dahil']
        hours = coverage.loc[counted,'Aktarılan kişi'].sum()/2
        st.caption(f'Bu haftanın sayacına giren yabancı dil katkısı {hours:g} saat. Hücrelerde Türkçe vardiyalar ve aktarılan kişiler birlikte gösterilir.')
    st.caption('Hücre biçimi: atanan/ihtiyaç · fark. Kırmızı eksik, yeşil fazla, gri tam karşılanan dilimdir; — sayaca dahil değildir veya veri yoktur.')
    st.dataframe(styled_coverage_comparison(matrix),height=540,use_container_width=True)
    if missing.empty:st.success('Seçili dönemde tüm yarım saatlik ihtiyaç karşılanmış.');return
    if 'Aralık' not in missing:
        missing['Aralık']=missing.Slot.map(lambda s:f'{(s-1)//2:02d}:{((s-1)%2)*30:02d}–{s//2:02d}:{(s%2)*30:02d}')
    cols=[c for c in ['Tarih','Gün','Aralık','İhtiyaç','Atanan','Eksik'] if c in missing]
    view=missing[cols].rename(columns={'İhtiyaç':'Gereken personel','Atanan':'Yerleştirilen','Eksik':'Eksik personel'})
    if actions and (st.session_state.get('profile') or {}).get('position') in {'wfm','manager','assistant_manager','moderator','planning_manager'}:
        from ortak.eksik_aksiyonlari import render_actions
        render_actions(st.session_state,result,key)
    st.download_button('Eksik Dilimleri CSV İndir',view.to_csv(index=False).encode('utf-8-sig'),'eksik_dilimler.csv','text/csv',key=key+'_csv')


def blocking_issues(result):
    return [r for r in result.get('issues',[]) if r.get('severity')!='warning' and not (str(r.get('Sorun','')).startswith('Gece ') and 'kesin kayıt var' in str(r.get('Sorun','')))]


def issue_help(reason):
    if reason.startswith('Gece ') and 'kesin kayıt var' in reason:return ('Gece personel sayısı','O gün için dil bazında tanımlanan gece sayısı ile kayıtlı kişi sayısı farklı.','Gece Kontrolü ekranında kayıtları tamamlayın veya Mesai Kuralları içindeki dil sayısını düzeltin.')
    if 'dinlenme' in reason:return ('11 saat dinlenme','Personelin iki vardiyası arasında yeterli dinlenme yok.','Vardiyalardan birinin başlangıç/bitişini değiştirin; her kişi için en az 11 saat bırakın.')
    if 'Ders/sınav' in reason:return ('Okul takvimiyle çakışma','Çalışma saati ders veya sınav kaydına denk geliyor.','Vardiyayı uygun bir saate/güne taşıyın.')
    if 'süre sınırı' in reason:return ('Vardiya süresi','Kayıt, kişinin grubuna tanımlanan günlük süreyi aşıyor.','Vardiya süresini veya Mesai Kuralları içindeki ilgili süreyi kontrol edin.')
    if 'günü sınırı' in reason:return ('Haftalık gün sınırı','Personel haftalık izin verilen gün sayısından fazla çalışıyor.','İlgili hafta içindeki çalışma günlerini azaltın.')
    if 'çakış' in reason or 'aynı' in reason.casefold():return ('Çakışan kayıt','Aynı personelin kayıtları birbiriyle çakışıyor.','Vardiya Saatleri ve talep kaynaklarında aynı günün kayıtlarını kontrol edin.')
    return ('Kayıt/kural kontrolü',reason,'İlgili personel ve tarihin kaydını Vardiya Saatleri veya Mesai Kuralları ekranında düzeltin.')


def issue_table(result):
    from ortak.personel import WORK_LABELS
    from ortak.planlama import SHIFT_LABELS
    from modules.vardiya_plani.vardiya_motoru import bounds
    staff={str(e['employee_id']):e for e in result.get('staff',[])}
    by_key={(str(r['employee_id']),str(r['date'])):r for r in result.get('plan',[])}
    rows=[];rules=result.get('rules',{})
    for r in result.get('issues',[]):
        eid=str(r.get('employee_id',''));person=staff.get(eid,{})
        group=person.get('work_type','');rule=rules.get('work_type',{}).get(group,{})
        record={**by_key.get((eid,str(r.get('date'))),{}),**{k:v for k,v in r.items() if v is not None}}
        code=record.get('shift_code','');shift=SHIFT_LABELS.get(code,code) or 'Kayıt bulunamadı'
        if record.get('start') and record.get('end'):shift+=f" {record['start']}–{record['end']}"
        reason=str(r.get('Sorun',''));_,_,expected=issue_help(reason)
        if 'dinlenme' in reason:expected=f"İki vardiya arasında en az {max(11,rule.get('min_rest_hours',11)):g} saat dinlenme."
        elif 'Üst üste' in reason:expected=f"En fazla {rule.get('max_consecutive_days',rule.get('max_days_per_week',rule.get('max_days_per_week_default',6)))} gün üst üste çalışma; ardından izin günü."
        elif 'günü sınırı' in reason:expected=f"Pazartesi–Pazar içinde en fazla {rule.get('max_days_per_week',rule.get('max_days_per_week_default',5))} çalışma günü."
        elif 'Günlük süre' in reason:
            hours=rule.get('shift_total_hours',rule.get('shift_total_hours_max'))
            if code=='GECE':expected='Gece aralığı: '+rules.get('general',{}).get('night_window_start','00:00')+'–'+rules.get('general',{}).get('night_window_end','08:00')
            else:expected=f'Günlük en fazla {hours} saat.'
        elif 'Sabit vardiya süresi' in reason:expected=f"Tam vardiya {rule.get('shift_total_hours')} saat olmalı."
        elif 'Gece ' in reason and 'kesin kayıt var' in reason:
            expected=reason.split(':',1)[-1].strip();shift='Gece personel sayısı'
        elif 'Genel başlangıç' in reason:expected='En erken giriş: '+rules.get('general',{}).get('weekday_general_start','08:00')
        elif 'bitiş sınırı' in reason:expected='En geç çıkış: '+str(rule.get('max_end_time') or rules.get('general',{}).get('global_latest_end','03:00'))
        rows.append({'Personel':person.get('full_name',eid or reason.split(':')[0]),'Sicil no':person.get('sicil_no') or eid or '—','Kullanıcı adı':person.get('username','—'),'Grup':WORK_LABELS.get(group,group) or '—',
                     'Tarih':r.get('date'),'Mevcut vardiya':shift,'Uygunsuzluk':reason,'Olması gereken':expected})
    return pd.DataFrame(rows)


def render_issues(result):
    if not result.get('issues'):return
    hard=blocking_issues(result);warning=len(result['issues'])-len(hard)
    st.warning(f'{len(hard)} kayıt düzeltilmeli · {warning} esnek kural / gece sayısı uyarısı. Her satırda mevcut vardiya ve karşılaması gereken kural gösterilir.')
    st.dataframe(issue_table(result),hide_index=True,use_container_width=True)
