"""Planlama/yönetim için hak sahibi kişi, dağıtım ve 15 dk koçluk kapasitesi."""
import pandas as pd
from ortak.calisma_alani_deposu import connect,loads
from modules.vardiya_plani.vardiya_motoru import bounds

CAPACITY_ROLES={'wfm','planning_manager','manager','assistant_manager','moderator'}

def capacity_visible(profile):return profile.get('position') in CAPACITY_ROLES


def entitlement_snapshot(state,rows,people):
    from ortak.statu_haklari import entitlements
    from ortak.statu_planlayici import MolaKuralHatasi
    lookup={str(p['employee_id']):p for p in people};result=[]
    for row in rows:
        if not bounds(row):continue
        eid=str(row['employee_id']);person=lookup.get(eid,{});error=''
        try:rights=entitlements(state,row,person)
        except MolaKuralHatasi as exc:rights={'Yemek':None,'Mola':None};error=str(exc)
        for kind,minutes in rights.items():result.append({'employee_id':eid,'date':str(row['date']),'kind':kind,'required_minutes':minutes,'name':person.get('full_name',eid),'error':error})
    return result


def published_entitlements(state,rows,people):
    """Yeni yayınların hakları kendi sürümünden; eski kayıtlar açıkça yaklaşık."""
    path=state.get('workspace_db_path');snapshots={}
    if path:
        with connect(path) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='publication_batches'").fetchone():
                for entry in db.execute("SELECT payload FROM publication_batches WHERE status='active' ORDER BY created_at"):
                    batch=loads(entry[0]);rights=list(batch.get('status_rights',[]))
                    for update in batch.get('status_rights_updates',[]):rights.extend(update['rights'])
                    for r in rights:snapshots[(str(r['employee_id']),r['date'],r['kind'])]=r
    fallback=entitlement_snapshot(state,rows,people);approximate=0;result=[]
    for r in fallback:
        saved=snapshots.get((r['employee_id'],r['date'],r['kind']))
        if saved is None:approximate+=1
        result.append(saved if saved is not None else r)
    return result,approximate


def capacity_openings(state,start,end,ids):
    if not capacity_visible(state.get('profile',{})):return []
    path=state.get('workspace_db_path');ids=set(map(str,ids));result=[]
    if not path:return result
    with connect(path) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='coaching_openings'").fetchone():return result
        for row in db.execute("SELECT * FROM coaching_openings WHERE status IN ('Açık','Atandı','İptal')"):
            item=loads(row['payload'])
            if row['status']=='İptal' and not item.get('operation_cancelled'):continue
            if item.get('superseded_by'):continue
            eligible=set(map(str,item.get('eligible_employee_ids',[item['employee_id']])))
            if not eligible&ids or not str(start)<=item['start'][:10]<=str(end):continue
            result.append(dict(item,remaining_capacity=int(item.get('remaining_capacity',1)) if row['status']=='Açık' else 0,capacity=int(item.get('capacity',1)),cancelled_capacity=int(item.get('cancelled_capacity',0))))
    return result


def person_headcounts(items,start,end):
    index=pd.date_range(start,pd.Timestamp(end)+pd.Timedelta(days=1)-pd.Timedelta(minutes=30),freq='30min');sets={kind:{t:set() for t in index} for kind in ['Yemek','Mola','Koçluk','Cuma']}
    for r in items:
        kind=r.get('kind')
        if kind not in sets or r.get('status')=='İptal':continue
        a,b=pd.Timestamp(r['start']),pd.Timestamp(r['end'])
        if b<=a:continue
        first=max(a.floor('30min'),index[0]);last=min((b-pd.Timedelta(microseconds=1)).floor('30min'),index[-1])
        for t in pd.date_range(first,last,freq='30min'):sets[kind][t].add(str(r['employee_id']))
    return pd.DataFrame({kind:[len(values[t]) for t in index] for kind,values in sets.items()},index=index)


def slot_capacity(items,openings,day):
    counts=person_headcounts(items,day,day).rename(columns={'Yemek':'Yemek kullanan kişi','Mola':'Mola kullanan kişi','Koçluk':'Koçluk atanan kişi','Cuma':'Cuma statüsü kullanan kişi'})
    counts['Toplam koçluk kontenjanı']=0;counts['Açık koçluk kontenjanı']=0;counts['İptal koçluk kontenjanı']=0
    for item in openings:
        a,b=pd.Timestamp(item['start']),pd.Timestamp(item['end'])
        if b-a!=pd.Timedelta(minutes=15) or a.normalize()!=pd.Timestamp(day).normalize():continue
        t=a.floor('30min');counts.at[t,'Toplam koçluk kontenjanı']+=int(item.get('capacity',1));counts.at[t,'Açık koçluk kontenjanı']+=int(item.get('remaining_capacity',item.get('capacity',1)));counts.at[t,'İptal koçluk kontenjanı']+=int(item.get('cancelled_capacity',0))
    counts['Atanmış koçluk kontenjanı']=counts['Toplam koçluk kontenjanı']-counts['Açık koçluk kontenjanı']-counts['İptal koçluk kontenjanı']
    return counts


def associate_items(items,rows):
    from bisect import bisect_right
    lookup={}
    for row in rows:
        span=bounds(row)
        if span:lookup.setdefault(str(row['employee_id']),[]).append((pd.Timestamp(span[0]),pd.Timestamp(span[1]),str(row['date'])))
    for eid in lookup:lookup[eid].sort()
    starts={eid:[r[0] for r in values] for eid,values in lookup.items()};result=[]
    for item in items:
        if item.get('date'):result.append(item);continue
        values=lookup.get(str(item['employee_id']),[]);a,b=pd.Timestamp(item['start']),pd.Timestamp(item['end']);pos=bisect_right(starts.get(str(item['employee_id']),[]),a)-1
        day=values[pos][2] if pos>=0 and b<=values[pos][1] else item['start'][:10]
        result.append(dict(item,date=day))
    return result


def fulfillment(rights,items,start,end):
    intervals={}
    for item in items:
        if item.get('status')=='İptal':continue
        key=(str(item['employee_id']),str(item.get('date') or item['start'][:10]),item['kind']);intervals.setdefault(key,[]).append((pd.Timestamp(item['start']),pd.Timestamp(item['end'])))
    totals={}
    for key,values in intervals.items():
        merged=[]
        for a,b in sorted(values):
            if b<=a:continue
            if merged and a<=merged[-1][1]:merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
            else:merged.append((a,b))
        totals[key]=sum((b-a).total_seconds()/60 for a,b in merged)
    result={kind:{'required_people':0,'given_people':0,'complete_people':0,'required_minutes':0.,'given_minutes':0.,'missing_minutes':0.,'excess_minutes':0.,'unknown_people':0} for kind in ['Yemek','Mola']};seen=set()
    for r in rights:
        key=(str(r['employee_id']),r['date'],r['kind'])
        if key in seen or r['kind'] not in result or not str(start)<=r['date']<=str(end):continue
        seen.add(key);s=result[r['kind']];required=r.get('required_minutes');actual=max(0,totals.get(key,0));s['given_minutes']+=actual;s['given_people']+=actual>0
        if required is None:s['unknown_people']+=1;continue
        required=float(required);s['required_minutes']+=required;s['missing_minutes']+=max(0,required-actual);s['excess_minutes']+=max(0,actual-required)
        if required>0:
            s['required_people']+=1;s['complete_people']+=actual+1e-8>=required
    return result


def render_capacity_report(state,rights,items,openings,start,end,key,actual=False,reference_items=None,include_cancellations=True):
    if not capacity_visible(state.get('profile',{})):return
    import streamlit as st
    from html import escape
    from ortak.statu_iptalleri import events
    cancellations=[]
    if include_cancellations and state.get('workspace_db_path'):
        with connect(state['workspace_db_path']) as db:cancellations=events(state,db)
    valid_ids={str(r['employee_id']) for r in rights}
    cancellations=[r for r in cancellations if str(r.get('employee_id')) in valid_ids and str(start)<=str(r.get('before',{}).get('date') or r['start'][:10])<=str(end)]
    report=fulfillment(rights,items,start,end);st.markdown('### Hak ve Dağıtım Özeti')
    if actual:st.caption('Gerçekleşen, gözlenen statü kayıtlarıdır. Henüz iletilmemiş veya gün içinde daha sonra kullanılacak süreler kesin kayıp sayılmaz.')
    if actual and not items:st.warning('Gerçekleşen statü verisi yok; dağıtım başarısı henüz ölçülemiyor.')
    st.caption('Kişi sayıları kişi-vardiya bazındadır: aynı kişi farklı günlerde ayrı sayılır. Eksik süre, kişinin o vardiyadaki yemek veya mola hakkının tamamlanıp tamamlanmadığını gösterir.')
    cols=st.columns(3)
    for col,kind,color in zip(cols[:2],['Yemek','Mola'],['#258f94','#7c69b0']):
        r=report[kind];canceled=[x for x in cancellations if x['kind']==kind];cancel_minutes=sum(x['cancelled_minutes'] for x in canceled);cancel_people=len({(x['employee_id'],x.get('before',{}).get('date') or x['start'][:10]) for x in canceled});text='Gerçekleşen' if actual else 'Dağıtılan'
        col.markdown(f'<div style="padding:18px;border:1px solid {color}44;border-top:4px solid {color};border-radius:16px;background:{color}0c;min-height:230px"><b style="color:{color};font-size:var(--wfm-fs-2xl)">{kind}</b><div style="font-size:var(--wfm-fs-base);line-height:2;margin-top:12px">Hak sahibi: <b>{r["required_people"]} kişi-vardiya</b><br>{text}: <b>{r['given_people'] if not (actual and not items) else 'Veri yok'}</b> · Hakkı tamamlanan: <b>{r['complete_people'] if not (actual and not items) else '—'}</b><br>Hak: <b>{r["required_minutes"]:.0f} dk</b> · {text}: <b>{format(r['given_minutes'],'.0f') if not (actual and not items) else '—'} dk</b><br>Eksik: <b>{format(r['missing_minutes'],'.0f') if not (actual and not items) else '—'} dk</b> · Fazla: <b>{r["excess_minutes"]:.0f} dk</b><br>Operasyonel iptal: <b>{cancel_people} kişi-vardiya · {cancel_minutes:.0f} dk</b></div></div>',unsafe_allow_html=True)
    valid=[r for r in openings if pd.Timestamp(r['end'])-pd.Timestamp(r['start'])==pd.Timedelta(minutes=15) and str(start)<=r['start'][:10]<=str(end)]
    total=sum(int(r.get('capacity',1)) for r in valid);available=sum(int(r.get('remaining_capacity',r.get('capacity',1))) for r in valid);canceled_count=sum(int(r.get('cancelled_capacity',0)) for r in valid)
    cols[2].markdown(f'<div style="padding:18px;border:1px solid #b6dfc3;border-top:4px solid #38895a;border-radius:16px;background:#eff8f1;min-height:230px"><b style="color:#38895a;font-size:var(--wfm-fs-2xl)">Koçluk · 15 dk</b><div style="font-size:var(--wfm-fs-base);line-height:2;margin-top:12px">Toplam kayıtlı kontenjan: <b>{total}</b><br>Atanan kontenjan: <b>{total-available-canceled_count}</b><br>Açık kontenjan: <b>{available}</b><br>İptal kontenjan: <b>{canceled_count}</b><br>Açık süre: <b>{available*15} dk</b></div></div>',unsafe_allow_html=True)
    if any(r['unknown_people'] for r in report.values()):st.warning('Bazı vardiyaların hak kuralı belirlenemiyor; bunlar sıfır hak sayılmadı. Statü kurallarını kontrol edin.')
    days=list(pd.date_range(start,end));day=st.selectbox('Yarım saatlik kapasite günü',days,format_func=lambda t:t.strftime('%d.%m.%Y'),key=key+'_day') if len(days)>1 else pd.Timestamp(start)
    table=slot_capacity(items,openings,day)
    if reference_items is not None:
        planned=person_headcounts(reference_items,day,day);table.insert(0,'Planlanan yemek kişi',planned['Yemek']);table.insert(1,'Planlanan mola kişi',planned['Mola'])
    st.markdown('#### 30 Dakikalık Statü ve Koçluk Adetleri')
    st.caption('Yemek/mola sütunları o yarım saatte statü kullanan tekil kişilerdir; 10 dakika mola kullanan kişi 1 sayılır. Koçluk sütunları bu yarım saatte başlayan 15 dakikalık görüşme adetleridir; aynı kişi farklı dilimlerde tekrar görünebilir. Açık, henüz atanmamış kapasitedir; geçmiş saatler yeniden seçilemez.')
    st.bar_chart(table[['Yemek kullanan kişi','Mola kullanan kişi','Koçluk atanan kişi','Açık koçluk kontenjanı']],stack=False,color=['#258f94','#7c69b0','#c18e44','#38895a'])
    table.index=[f'{t:%H:%M}–{t+pd.Timedelta(minutes=30):%H:%M}' for t in table.index];table.index.name='Saat aralığı'
    styles={'Yemek kullanan kişi':('#258f94','#0e5c61'),'Mola kullanan kişi':('#7c69b0','#493b72'),'Koçluk atanan kişi':('#c18e44','#6d4513'),'Açık koçluk kontenjanı':('#38895a','#145a32'),'İptal koçluk kontenjanı':('#c95a5a','#721c24')}
    styled=table.style.format('{:.0f}')
    for column,(background,foreground) in styles.items():
        if column in table:
            styled=styled.map(lambda _value,bg=background,fg=foreground:f'background-color:{bg}20;color:{fg};font-weight:600',subset=[column])
    st.dataframe(styled,use_container_width=True,height=420)


def render_approval_capacity(rights,items,openings,start,end,key,plan=(),coverage=None):
    """Yayın kararı için yalnızca üç kritik kapasiteyi gösterir."""
    import streamlit as st
    days=list(pd.date_range(start,end));day=st.selectbox('Dağılım günü',days,format_func=lambda t:t.strftime('%d.%m.%Y'),key=key+'_day')
    selected=str(day.date())
    report=fulfillment(rights,items,selected,selected)
    valid=[r for r in openings if pd.Timestamp(r['start']).date()==day.date() and pd.Timestamp(r['end'])-pd.Timestamp(r['start'])==pd.Timedelta(minutes=15)]
    open_count=sum(int(r.get('remaining_capacity',r.get('capacity',1))) for r in valid)
    cards=[('Yemek',report['Yemek']['complete_people'],report['Yemek']['required_people'],report['Yemek']['missing_minutes'],STATUS_COLORS['Yemek kullanan kişi']),
           ('Mola',report['Mola']['complete_people'],report['Mola']['required_people'],report['Mola']['missing_minutes'],STATUS_COLORS['Mola kullanan kişi'])]
    cols=st.columns(3)
    for col,(label,done,total,missing,color) in zip(cols[:2],cards):
        rate=100*done/total if total else 100
        col.markdown(f'<div style="padding:17px;border-radius:16px;border:1px solid {color}3d;border-top:4px solid {color};background:{color}0d;min-height:145px"><b style="color:{color}">{label.upper()}</b><div style="font-size:var(--wfm-fs-3xl);font-weight:800;margin:10px 0">{done} / {total}</div><div style="height:7px;background:{color}22;border-radius:7px"><div style="height:7px;width:{min(100,rate):.1f}%;background:{color};border-radius:7px"></div></div><small style="display:block;margin-top:9px">Tamamlanma %{rate:.1f} · Eksik {missing:.0f} dk</small></div>',unsafe_allow_html=True)
    green=STATUS_COLORS['Açık koçluk kontenjanı']
    cols[2].markdown(f'<div style="padding:17px;border-radius:16px;border:1px solid {green}40;border-top:4px solid {green};background:{green}0d;min-height:145px"><b style="color:{green}">AÇIK KOÇLUK</b><div style="font-size:var(--wfm-fs-3xl);font-weight:800;margin:10px 0">{open_count} adet</div><div style="font-size:var(--wfm-fs-md);color:#506d5b">15 dakikalık atanabilir alan</div><small>{open_count*15} dakika açık kapasite</small></div>',unsafe_allow_html=True)
    table=slot_capacity(items,openings,day)[['Yemek kullanan kişi','Mola kullanan kişi','Açık koçluk kontenjanı']]
    try:
        st.plotly_chart(status_timeline(table),use_container_width=True,key=key+'_status_lines',config={'displayModeBar':False})
    except Exception:
        st.line_chart(table,color=list(STATUS_COLORS.values()))
    staffing=line_staff(plan,items,day)
    if coverage is not None and 'Aktarılan kişi' in coverage:
        local=coverage[pd.to_datetime(coverage.Tarih).dt.normalize()==day].set_index('Slot')
        transferred=local['Aktarılan kişi'].reindex(range(1,49),fill_value=0).to_numpy()
        staffing=staffing.add(transferred,axis=0)
    table=staffing.drop(columns=["Hatta kalan en az kişi"]).join(table)
    only_active=st.toggle('Yalnızca personel veya statü olan yarım saatleri göster',value=True,key=key+'_status_table_active')
    st.markdown(status_table_html(table,only_active),unsafe_allow_html=True)


def status_table_html(table,only_active=True):
    """Yarım saatlik vardiya ve statü tablosu: yapışkan başlık, satır içi çubuklar, sıfırlar soluk."""
    from html import escape
    cols=[c for c in STATUS_COLORS if c in table]
    frame=table.fillna(0)
    if only_active:frame=frame[(frame>0).any(axis=1)]
    if frame.empty:return '<div style="padding:14px;color:#526a76">Bu gün için gösterilecek kayıt yok.</div>'
    peaks={c:max(1.,float(frame[c].max())) for c in cols}
    head=''.join(f'<th style="text-align:left;padding:10px 12px"><span style="display:inline-block;width:9px;height:9px;border-radius:3px;background:{STATUS_COLORS[c]};margin-right:6px"></span>{escape(STATUS_NAMES[c])}</th>' for c in cols)
    body=[]
    for i,(stamp,row) in enumerate(frame.iterrows()):
        hour=stamp.minute==0
        cells=[]
        for c in cols:
            value=float(row[c]);color=STATUS_COLORS[c]
            if value<=0:
                cells.append('<td style="padding:7px 12px;color:#b5c4ca">–</td>');continue
            width=max(6,100*value/peaks[c])
            cells.append(f'<td style="padding:7px 12px"><div style="display:flex;align-items:center;gap:8px">'
                         f'<div style="flex:1;height:8px;background:{color}14;border-radius:4px;max-width:140px"><div style="width:{width:.0f}%;height:8px;background:{color};border-radius:4px"></div></div>'
                         f'<b style="min-width:26px;text-align:right;color:#294c5b">{value:.0f}</b></div></td>')
        staff=float(row.get('Vardiyadaki kişi',0))
        border='border-top:1px solid #dbe6ea' if hour and i else 'border-top:1px solid #f1f5f7'
        body.append(f'<tr style="{border};background:{"#fbfdfe" if i%2 else "#ffffff"}">'
                    f'<td style="padding:7px 12px;white-space:nowrap;color:{"#294c5b" if hour else "#6b8590"};font-weight:{700 if hour else 500}">{stamp:%H:%M}–{stamp+pd.Timedelta(minutes=30):%H:%M}</td>'
                    f'<td style="padding:7px 12px;text-align:right;font-weight:700;color:{"#294c5b" if staff else "#b5c4ca"}">{staff:.0f}</td>{"".join(cells)}</tr>')
    return ('<div style="max-height:440px;overflow:auto;border:1px solid #dbe6ea;border-radius:14px;background:#fff">'
            '<table style="width:100%;border-collapse:collapse;font-size:var(--wfm-fs-md);font-variant-numeric:tabular-nums">'
            '<thead style="position:sticky;top:0;z-index:1;background:#f4f8f9;color:#526a76;font-size:var(--wfm-fs-sm);font-weight:700">'
            '<tr><th style="text-align:left;padding:10px 12px">Saat aralığı</th><th style="text-align:right;padding:10px 12px">Vardiyadaki kişi</th>'+head+'</tr></thead>'
            '<tbody>'+''.join(body)+'</tbody></table></div>')


# Renk körlüğü kontrolünden geçmiş sabit sıra: yemek, mola, açık koçluk.
STATUS_COLORS={'Yemek kullanan kişi':'#0b87a0','Mola kullanan kişi':'#8a55d4','Açık koçluk kontenjanı':'#5a9a1e'}
STATUS_NAMES={'Yemek kullanan kişi':'Yemek','Mola kullanan kişi':'Mola','Açık koçluk kontenjanı':'Açık koçluk'}


def status_timeline(table):
    """Yarım saatlik yemek, mola ve açık koçluk sayıları için yumuşak alanlı çizgi grafik."""
    import plotly.graph_objects as go
    frame=table[[c for c in STATUS_COLORS if c in table]].fillna(0)
    used=frame[(frame>0).any(axis=1)].index
    # Boş gece/sabah saatlerini kırp; veri yoksa günün tamamını göster.
    left,right=(used.min()-pd.Timedelta(hours=1),used.max()+pd.Timedelta(hours=1)) if len(used) else (frame.index.min(),frame.index.max())
    frame=frame[(frame.index>=left)&(frame.index<=right)]
    labels=[f'{t:%H:%M}' for t in frame.index]
    fig=go.Figure()
    for column,color in STATUS_COLORS.items():
        if column not in frame:continue
        rgb=tuple(int(color[i:i+2],16) for i in (1,3,5))
        fig.add_trace(go.Scatter(
            x=labels,y=frame[column],name=STATUS_NAMES[column],mode='lines',
            line=dict(color=color,width=2.5,shape='spline',smoothing=.6),
            fill='tozeroy',fillcolor=f'rgba({rgb[0]},{rgb[1]},{rgb[2]},0.10)',
            hovertemplate='%{y:.0f}<extra>'+STATUS_NAMES[column]+'</extra>'))
        peak=frame[column].idxmax() if frame[column].max()>0 else None
        if peak is not None:
            # Yalnızca zirve noktası etiketlenir; her noktaya sayı yazılmaz.
            fig.add_trace(go.Scatter(x=[f'{peak:%H:%M}'],y=[frame[column].max()],mode='markers+text',showlegend=False,hoverinfo='skip',
                                     marker=dict(size=9,color=color,line=dict(color='#ffffff',width=2)),
                                     text=[f'{frame[column].max():.0f}'],textposition='top center',textfont=dict(color='#294c5b',size=12)))
    fig.update_layout(
        height=330,margin=dict(l=8,r=8,t=36,b=8),paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='#ffffff',
        font=dict(family='Inter, system-ui, sans-serif',color='#526a76',size=12),
        hovermode='x unified',hoverlabel=dict(bgcolor='#ffffff',bordercolor='#d6e3e8',font=dict(color='#294c5b')),
        legend=dict(orientation='h',x=0,y=1.12,xanchor='left',font=dict(color='#294c5b',size=12),itemclick='toggle'))
    fig.update_xaxes(showgrid=False,showline=True,linecolor='#d6e3e8',tickcolor='#d6e3e8',ticks='outside',
                     tickvals=[l for l in labels if l.endswith(':00')],showspikes=True,spikemode='across',spikethickness=1,spikecolor='#9bb3bd',spikedash='dot')
    fig.update_yaxes(title=None,rangemode='tozero',gridcolor='#eef3f5',zeroline=True,zerolinecolor='#d6e3e8',tickformat='d')
    return fig


def line_staff(rows,items,day):
    """Her yarım saatte vardiyadaki kişi sayısı ve hatta kalan en az kişi."""
    from collections import defaultdict
    day=pd.Timestamp(day).normalize()
    end=day+pd.Timedelta(days=1)
    events=defaultdict(list)
    def add(eid,span,kind):
        a,b=max(day,pd.Timestamp(span[0])),min(end,pd.Timestamp(span[1]))
        if a<b:
            events[a].append((eid,kind,1));events[b].append((eid,kind,-1))
    for row in rows:
        span=bounds(row)
        if span:add(str(row['employee_id']),span,0)
    for item in items:
        if item.get('kind') in {'Mola','Yemek','Koçluk','Cuma'} and item.get('status')!='İptal':
            add(str(item['employee_id']),(item['start'],item['end']),1)
    ticks=pd.date_range(day,periods=48,freq='30min')
    on={};busy={};peak=[0]*48;floor=[None]*48
    for stamp in sorted(set(ticks)|set(events)):
        if stamp>=end:break
        for eid,kind,change in events[stamp]:
            counts=busy if kind else on
            counts[eid]=counts.get(eid,0)+change
            if counts[eid]==0:del counts[eid]
        slot=int((stamp-day).total_seconds()//1800)
        n=len(on.keys()-busy.keys())
        peak[slot]=max(peak[slot],len(on))
        floor[slot]=n if floor[slot] is None else min(floor[slot],n)
    return pd.DataFrame({'Vardiyadaki kişi':peak,'Hatta kalan en az kişi':floor},index=ticks)


def empty_foreign_slots(result):
    staff=result.get('staff',[])
    if not staff or any((p.get('language') or 'tr') not in {'en','ar'} for p in staff):return []
    frame=result.get('coverage',pd.DataFrame())
    if frame.empty:return []
    required=frame.loc[frame['İhtiyaç']>0]
    if 'Sayaca Dahil' in required:required=required[required['Sayaca Dahil']]
    empty=[]
    for day,part in required.groupby(pd.to_datetime(required.Tarih).dt.normalize()):
        counts=line_staff(result['plan'],result.get('breaks',[]),day)
        for slot in part.Slot:
            stamp=day+pd.Timedelta(minutes=(int(slot)-1)*30)
            if counts.at[stamp,'Hatta kalan en az kişi']==0:empty.append(stamp)
    return empty
