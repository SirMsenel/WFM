"""Simülasyon: geçmiş özeti, geçmişten beslenen parametreler ve çağrı × doluluk personel senaryosu."""
import pandas as pd
import streamlit as st
from html import escape

from ortak.simulasyon_gecmisi import (TABLE_COLUMNS,OCCUPANCY_STEPS,daily_frame,period_frame,assumptions,month_label,
                                      scenario_matrix,available_people,call_levels)

CALL_COLOR='#0b87a0'
STAFF_COLOR='#8a55d4'
SL_COLOR='#5a9a1e'
OCC_COLOR='#c18e44'
STATUS_KINDS={'Yemek':'#0b87a0','Mola':'#8a55d4','Koçluk':'#c18e44','Sistemsel sorun':'#5a9a1e'}
INK='#24485a'
MUTED='#6b808b'
MATRIX_CSS='''<style>.simx{width:100%;border-collapse:separate;border-spacing:6px;font-size:13px}.simx th{color:#6b808b;font-weight:650;text-align:center;padding:6px}
.simx tbody th{text-align:left;color:#24485a;white-space:nowrap}.simx tr.mid th{color:#0b87a0}.simx td{border-radius:10px;padding:10px;text-align:center}
.simx td b{font-size:18px;display:block}.simx td span{font-size:11.5px}.simx td.peak{background:#f4f9fb;color:#24485a;font-weight:700}</style>'''


def inverse_erlang(agents,aht=300,target=.8,seconds=20,occupancy=.85):
    from ortak.senaryolar import inverse_erlang_calls
    return inverse_erlang_calls(agents,aht,target,seconds,occupancy)


def _num(value):return f'{value:,.0f}'.replace(',','.')


def _title(text,note=''):
    st.markdown(f'<div style="margin:18px 0 4px;padding-left:11px;border-left:4px solid #8cc7cf"><div style="font-size:17px;font-weight:750;color:{INK}">{escape(text)}</div>'
                +(f'<div style="font-size:12.5px;color:{MUTED};margin-top:3px">{escape(note)}</div>' if note else '')+'</div>',unsafe_allow_html=True)


def _sources(state):
    """Çağrı (günlük + yarım saat) oturumda bir kez okunur; personel listesi her seferinde güncel."""
    from ortak.calisma_alani_deposu import load_calls
    from ortak.personel_deposu import list_people
    path=state['workspace_db_path'];cache=state.get('_sim_sources')
    if not cache or cache[0]!=path:
        cache=(path,load_calls(False,path),load_calls(True,path));state['_sim_sources']=cache
    return cache[1],cache[2],list_people(state,True)


def _layout(fig,height):
    fig.update_layout(height=height,margin=dict(l=10,r=10,t=10,b=10),plot_bgcolor='#fff',paper_bgcolor='rgba(0,0,0,0)',hovermode='x unified',separators=',.',
                      legend=dict(orientation='h',yanchor='bottom',y=1.02,x=0,font=dict(color='#4b6573')))
    fig.update_xaxes(type='category',showgrid=False,tickfont=dict(color=MUTED,size=11))
    fig.update_yaxes(gridcolor='#eef3f6',zeroline=False,tickfont=dict(color=MUTED,size=11))
    return fig


def _line(fig,x,y,name,color,fmt,**where):
    fig.add_scatter(x=x,y=y,name=name,mode='lines+markers',line=dict(color=color,width=2),marker=dict(size=7,color=color,line=dict(color='#fff',width=1.5)),
                    hovertemplate=name+': '+fmt+'<extra></extra>',**where)


def _volume_chart(frame,target):
    """Üstte servis seviyesi şeridi; altta çağrı sütunu + çalışan personel çizgisi."""
    from plotly.subplots import make_subplots
    fig=make_subplots(rows=2,cols=1,shared_xaxes=True,row_heights=[.28,.72],vertical_spacing=.06,specs=[[{}],[{'secondary_y':True}]])
    x=frame.Etiket
    _line(fig,x,frame['Servis seviyesi (%)'],'Servis seviyesi',SL_COLOR,'%{y:.1f}%',row=1,col=1)
    fig.add_hline(y=target,line=dict(color=SL_COLOR,dash='dot',width=1),opacity=.7,row=1,col=1)
    fig.add_bar(x=x,y=frame['Çağrı'],name='Çağrı',marker=dict(color=CALL_COLOR,opacity=.55,cornerradius=4),hovertemplate='Çağrı: %{y:,.0f}<extra></extra>',row=2,col=1)
    _line(fig,x,frame['Çalışan personel'],'Çalışan personel',STAFF_COLOR,'%{y:.0f} kişi',row=2,col=1,secondary_y=True)
    _layout(fig,470);fig.update_layout(bargap=.3)
    sl=frame['Servis seviyesi (%)'].dropna()
    low=max(0,min(sl.min(),target)-5) if not sl.empty else 0;high=min(100,max(sl.max(),target)+3) if not sl.empty else 100
    fig.update_yaxes(title=dict(text='SL (%)',font=dict(color=SL_COLOR,size=12)),range=[low,high],ticksuffix='%',row=1,col=1)
    fig.update_yaxes(title=dict(text='Çağrı',font=dict(color=CALL_COLOR,size=12)),tickformat=',.0f',row=2,col=1,secondary_y=False)
    fig.update_yaxes(title=dict(text='Personel',font=dict(color=STAFF_COLOR,size=12)),showgrid=False,rangemode='tozero',tickformat=',d',row=2,col=1,secondary_y=True)
    return fig


def _ratio_chart(frame,target):
    import plotly.graph_objects as go
    fig=go.Figure()
    for name,column,color in [('Doluluk','Doluluk (%)',OCC_COLOR),('Verimlilik','Verimlilik (%)',STAFF_COLOR),('Servis seviyesi','Servis seviyesi (%)',SL_COLOR)]:
        _line(fig,frame.Etiket,frame[column],name,color,'%{y:.1f}%')
    fig.add_hline(y=target,line=dict(color=SL_COLOR,dash='dot',width=1),opacity=.7)
    _layout(fig,330);fig.update_yaxes(ticksuffix='%',rangemode='tozero')
    return fig


def _status_section(state,start,end,ids):
    import plotly.graph_objects as go
    from ortak.statu_gecmisi import actuals
    from ortak.modern_kartlar import metric_cards
    data=actuals(state,start,end,ids)
    data=data[data.kind.isin(STATUS_KINDS)] if not data.empty else data
    if data.empty:st.info('Seçilen dönemde statü kaydı yok.');return
    data=data.assign(minutes=(pd.to_datetime(data.end)-pd.to_datetime(data.start)).dt.total_seconds()/60,day=pd.to_datetime(data.start).dt.normalize())
    data=data[(data.day>=pd.Timestamp(start))&(data.day<=pd.Timestamp(end))]
    cards=[]
    for kind in STATUS_KINDS:
        part=data[data.kind==kind]
        cards.append((f'{kind} · {_num(len(part))} kullanım'+(f' · ort. {part.minutes.mean():.0f} dk' if len(part) else ''),f'{_num(part.minutes.sum()/60)} saat'))
    metric_cards(cards)
    daily=data.pivot_table(index='day',columns='kind',values='minutes',aggfunc='sum').reindex(columns=list(STATUS_KINDS)).fillna(0)/60
    fig=go.Figure()
    for kind,color in STATUS_KINDS.items():
        fig.add_bar(x=daily.index.strftime('%d.%m'),y=daily[kind],name=kind,marker=dict(color=color,opacity=.75),hovertemplate=kind+': %{y:,.1f} saat<extra></extra>')
    _layout(fig,300);fig.update_layout(barmode='stack',bargap=.3);fig.update_yaxes(title=dict(text='Saat',font=dict(color=MUTED,size=12)))
    st.plotly_chart(fig,use_container_width=True)


def _history(state):
    from ortak.sabit_demo import history_rows
    calls,interval,people=_sources(state)
    if calls.empty:st.info('Henüz çağrı geçmişi yok.');return
    first,last=pd.to_datetime(calls.tarih).min().date(),pd.to_datetime(calls.tarih).max().date()
    with st.container(border=True):
        a,b=st.columns([1.3,2],vertical_alignment='bottom')
        picked=a.date_input('İncelenecek dönem',value=(max(first,(pd.Timestamp(last)-pd.Timedelta(days=29)).date()),last),min_value=first,max_value=last,format='DD.MM.YYYY',key='sim_history_range')
        b.markdown(f'<div style="font-size:12.5px;color:{MUTED};padding-bottom:10px">Grafikler, statü dağılımı ve günlük liste bu döneme göre hesaplanır. Çağrı verisi {first:%d.%m.%Y} – {last:%d.%m.%Y} arasında; 62 günden uzun dönemlerde grafikler aylık toplanır.</div>',unsafe_allow_html=True)
    if not isinstance(picked,(tuple,list)) or len(picked)!=2:st.info('Dönemin bitiş tarihini de seçin.');return
    start,end=picked
    daily=daily_frame(calls,interval,history_rows(state,str(start),str(end)),people,start,end)
    target=float(state.get('sim_params',{}).get('sl',80))
    monthly=(end-start).days>62;frame=period_frame(daily,monthly)
    _title('Çağrı, çalışan personel ve servis seviyesi',f"Üst şerit: servis seviyesi (noktalı çizgi %{target:g} hedef) · Sütun: {'aylık' if monthly else 'günlük'} çağrı (sol eksen) · Çizgi: {'günlük ortalama ' if monthly else ''}çalışan personel (sağ eksen)")
    st.plotly_chart(_volume_chart(frame,target),use_container_width=True)
    _title('Doluluk, verimlilik ve servis seviyesi','Doluluk: konuşma süresi ÷ hatta olunan süre · Verimlilik: hatta olunan süre ÷ planlı çalışma süresi')
    st.plotly_chart(_ratio_chart(frame,target),use_container_width=True)
    missing=daily[daily['Verimlilik (%)'].isna()&(daily['Çağrı']>0)]
    if not missing.empty:st.caption('Verimlilik hesaplanamayan günler (çağrı var ama vardiya planında yeterli çalışan yok): '+', '.join(missing.Tarih.dt.strftime('%d.%m.%Y')))
    _title('Statü dağılımları','Gerçekleşen yemek, mola, koçluk ve sistemsel sorun süreleri · günlük toplam saat')
    _status_section(state,start,end,{str(p['employee_id']) for p in people})
    _title('Günlük özet',f'{start:%d.%m.%Y} – {end:%d.%m.%Y} · {len(daily)} gün')
    table=daily[TABLE_COLUMNS]
    pct=lambda label:st.column_config.NumberColumn(label,format='%.1f%%')
    st.dataframe(table,hide_index=True,width='stretch',height=min(38+35*len(table),560),
                 column_config={'Tarih':st.column_config.DateColumn('Tarih',format='DD.MM.YYYY'),'Verimlilik (%)':pct('Verimlilik'),'Doluluk (%)':pct('Doluluk'),
                                'Servis seviyesi (%)':pct('Servis seviyesi'),'Çağrı':st.column_config.NumberColumn('Çağrı',format='localized')})
    st.download_button('Günlük özeti CSV indir',table.to_csv(index=False).encode('utf-8-sig'),f'simulasyon_gecmis_{start:%Y%m%d}_{end:%Y%m%d}.csv','text/csv',key='sim_history_csv')


def _assumptions(state):
    from ortak.sabit_demo import history_rows
    from ortak.simulasyon_gecmisi import full_months
    from ortak.demo_zamani import today as active_today
    calls,interval,people=_sources(state);today=active_today(state)
    key=(state['workspace_db_path'],str(today),len(people))
    cached=state.get('_sim_assumptions')
    if cached and cached[0]==key:return cached[1]
    months=full_months(calls)
    if not months:return None
    roster=history_rows(state,str(months[0].start_time.date()),str(months[-1].end_time.date()))
    result=assumptions(calls,interval,roster,people,today);state['_sim_assumptions']=(key,result)
    return result


def _chips(items):
    st.markdown('<div style="display:flex;flex-wrap:wrap;gap:8px;margin:6px 0">'+''.join(
        f'<span style="background:#f4f9fb;border:1px solid #dbe9ef;border-radius:10px;padding:7px 12px;font-size:12.5px;color:{MUTED}">{escape(label)} <b style="color:{INK};margin-left:6px">{escape(value)}</b></span>' for label,value in items)+'</div>',unsafe_allow_html=True)


def _parameters(state):
    from ortak.demo_zamani import today as active_today
    base=_assumptions(state)
    if base is None:st.info('Varsayımlar için en az bir tam aylık çağrı geçmişi gerekli.');return
    saved=state.get('sim_params',{});today=pd.Timestamp(active_today(state))
    span=f"{month_label(base['months'][0])} – {month_label(base['months'][-1])}"
    _title('Geçmişten gelen varsayımlar',f'{span} gerçekleşmesi. Aşağıdaki alanların başlangıç değerleri buradan gelir; istediğin gibi değiştirebilirsin.')
    _chips([('Aylık ort. çağrı',_num(base['calls'])),('Aylık çağrı sapması',f"±%{base['cv']:.1f}"),('AHT',f"{base['aht']} sn"),('Servis seviyesi',f"%{base['sl']:.1f}"),
            ('Doluluk',f"%{base['occupancy']:.1f}"),('Verimlilik',f"%{base['efficiency']:.1f}"),('Aylık istifa',f"%{base['attrition']:.2f}")])
    months=[str(pd.Period(today,'M')+i) for i in range(1,13)]
    _title('Senaryo ayı ve çağrı')
    with st.container(border=True):
        a,b,c=st.columns(3)
        month=a.selectbox('Senaryo ayı',months,index=months.index(saved['month']) if saved.get('month') in months else 0,format_func=month_label,key='sim_p_month')
        calls=b.number_input('Beklenen aylık çağrı',0,10_000_000,int(saved.get('calls',round(base['calls'],-3))),1000,key='sim_p_calls')
        cv=c.number_input('Aylık çağrı sapması (%)',0.,50.,float(saved.get('cv',round(base['cv'],1))),.5,key='sim_p_cv',help='Senaryo satırları beklenen çağrının ±1 ve ±2 sapma basamaklarıdır.')
        st.caption('Senaryo satırları: '+' · '.join(_num(v) for v in call_levels(calls,cv)))
    _title('Çalışma grupları','Mevcut personel bugünkü aktif kadrodan; günlük çalışma süresi ve aylık gün sayısı geçmiş vardiyalardan gelir.')
    with st.container(border=True):
        groups=saved.get('groups') or base['groups']
        edited=st.data_editor(pd.DataFrame(groups)[['Grup','Mevcut personel','Günlük çalışma (saat)','Aylık çalışma günü']],hide_index=True,width='stretch',key='sim_p_groups',disabled=['Grup'],
                              column_config={'Mevcut personel':st.column_config.NumberColumn(min_value=0,step=1),'Günlük çalışma (saat)':st.column_config.NumberColumn(min_value=1.,max_value=12.,step=.5,format='%.1f'),
                                             'Aylık çalışma günü':st.column_config.NumberColumn('Kişi başı aylık çalışma günü',min_value=1.,max_value=31.,step=.5,format='%.1f')})
        a,b=st.columns(2,vertical_alignment='bottom')
        attrition=a.number_input('Aylık beklenen istifa oranı (%)',0.,50.,float(saved.get('attrition',round(base['attrition'],2))),.1,key='sim_p_attrition')
        b.markdown(f'<div style="padding-bottom:10px;font-size:13px;color:{MUTED}">Toplam mevcut personel <b style="color:{INK}">{int(edited["Mevcut personel"].sum())}</b></div>',unsafe_allow_html=True)
    _title('Servis hedefleri','Hedefleri sen belirlersin; AHT ve shrinkage geçmişten önerilir.')
    with st.container(border=True):
        a,b,c,d=st.columns(4)
        sl=a.number_input('Hedef servis seviyesi (%)',50,99,int(saved.get('sl',80)),key='sim_p_sl')
        seconds=b.number_input('Hedef cevap süresi (sn)',5,120,int(saved.get('seconds',20)),5,key='sim_p_seconds')
        aht=c.number_input('AHT (sn)',30,3600,int(saved.get('aht',base['aht'])),key='sim_p_aht')
        shrink=d.number_input('Shrinkage (%)',0.,90.,float(saved.get('shrink',round(100-base['efficiency'],1))),.5,key='sim_p_shrink',help='Geçmiş önerisi: 100 − verimlilik.')
    if st.button('Senaryoyu Hesapla',type='primary',key='sim_p_run'):
        rows=edited.to_dict('records')
        for row,orig in zip(rows,groups):row['code']=orig.get('code')
        state['sim_params']=dict(history_calls=base['calls'],history_span=span,month=month,calls=calls,cv=cv,groups=rows,attrition=attrition,sl=sl,seconds=seconds,aht=aht,shrink=shrink,peak_share=base['peak_share'])
        st.success('Senaryo hazır. Senaryo Özeti bölümünden inceleyebilirsin.')


def _scenario(state):
    from ortak.demo_zamani import today as active_today
    from ortak.modern_kartlar import metric_cards
    p=state.get('sim_params')
    if not p:st.info('Önce Parametreler bölümünde senaryoyu hesapla.');return
    matrix,hours=scenario_matrix(p);available,ahead=available_people(p,active_today(state))
    metric_cards([('Senaryo ayı',month_label(p['month'])),('Beklenen çağrı',_num(p['calls'])),('Kişi başı aylık saat',f'{hours:.0f} saat'),
                  ('Kullanılabilir personel',f'{available:.0f} kişi'),('Servis hedefi',f"%{p['sl']} / {p['seconds']} sn")])
    _title('Personel ihtiyacı · çağrı × doluluk',f"Satır: geçmiş sapmaya göre çağrı basamakları (±%{p['cv']:.1f}) · Sütun: hedef doluluk · Hücre: gereken toplam personel ve kullanılabilir {available:.0f} kişiye göre fark "
           f"({ahead} aylık istifa düşüldü, aylık %{p['attrition']:.2f}). Yeşil: yetiyor · Kırmızı: açık var.")
    head=''.join(f'<th>%{occ} doluluk</th>' for occ in OCCUPANCY_STEPS)
    body=''
    for _,row in matrix.iterrows():
        step=int(row['Basamak']);mid=step==0;cells=''
        for occ in OCCUPANCY_STEPS:
            need=int(row[occ]);gap=round(available)-need;color='#2f8b69' if gap>=0 else '#bd6262'
            cells+=f'<td style="background:{color}{"22" if mid else "10"}"><b style="color:{INK}">{need}</b><span style="color:{color}">{"+" if gap>=0 else "−"}{abs(gap)} kişi</span></td>'
        label=('Beklenen' if mid else f"{'+' if step>0 else '−'}{abs(step)} sapma")+f' · {_num(row["Çağrı"])}'
        body+=f'<tr class="{"mid" if mid else ""}"><th>{label}</th>{cells}<td class="peak">{int(row["Tepe"])}</td></tr>'
    st.markdown(MATRIX_CSS+f'<table class="simx"><thead><tr><th style="text-align:left">Aylık çağrı</th>{head}<th>Tepe yarım saat<br><small>net ekip (SL hedefi)</small></th></tr></thead><tbody>{body}</tbody></table>',unsafe_allow_html=True)
    st.caption('Gereken personel = çağrı × AHT ÷ doluluk ÷ (1 − shrinkage) ÷ kişi başı aylık saat. Tepe yarım saat sütunu, en yoğun yarım saatte servis hedefini tutmak için hatta olması gereken kişi sayısıdır (Erlang C).')
    table=matrix.rename(columns={**{occ:f'%{occ} doluluk' for occ in OCCUPANCY_STEPS},'Tepe':'Tepe yarım saat net ekip'}).assign(Ay=p['month'])
    st.download_button('Senaryo tablosunu CSV indir',table.to_csv(index=False).encode('utf-8-sig'),f"simulasyon_{p['month']}.csv",'text/csv',key='sim_scenario_csv')


def _action_page(state):
    from ortak.simulasyon_aksiyonlari import submit,list_actions
    from ortak.demo_zamani import today as active_today
    from ortak.simulasyon_gecmisi import action_report,report_html,OCCUPANCY_STEPS
    p=state.get('sim_params')
    if not p:st.info('Önce Parametreler bölümünde senaryoyu hesapla.');return
    matrix,_=scenario_matrix(p);available,ahead=available_people(p,active_today(state))
    _title('Aksiyon talebi',f"{month_label(p['month'])} senaryosuna bağlı. Onaya giden talebe aşağıdaki ihtiyaç raporu eklenir.")
    with st.container(border=True):
        a,b=st.columns(2)
        kind=a.selectbox('Aksiyon',['Personel alım önerisi','Olağan dışı durum aksiyonu'],key='sim_action_kind')
        occupancy=b.segmented_control('Planlanan doluluk',list(OCCUPANCY_STEPS),default=85,format_func=lambda v:f'%{v}',key='sim_action_occupancy') or 85
        report=action_report(p,matrix,available,ahead,occupancy)
        st.markdown(report_html(report,kind),unsafe_allow_html=True)
        note=st.text_area('Aksiyon gerekçesi',key='sim_action_note',placeholder='Yöneticiye iletmek istediğin ek açıklama')
        if st.button('Yönetim Onayına Gönder',disabled=not note.strip(),type='primary',key='sim_action_submit'):
            records=matrix.rename(columns={occ:f'%{occ} doluluk' for occ in OCCUPANCY_STEPS}).assign(Ay=p['month']).to_dict('records')
            try:
                ident=submit(state,p['month'],kind,note,records,report=report);st.success(f'Aksiyon #{ident} ihtiyaç raporuyla birlikte yönetici ve planlama onay merkezine gönderildi.')
            except ValueError as exc:st.warning(str(exc))
    items=list_actions(state)
    if not items:return
    st.markdown('### Aksiyon Takibi')
    colors={'Onay bekliyor':'#c18735','Onaylandı':'#2d8b68','Reddedildi':'#bd6262','Tamamlandı':'#65768a'}
    for offset in range(0,len(items),3):
        for col,item in zip(st.columns(3),items[offset:offset+3]):
            color=colors.get(item.get('status'),'#65768a')
            col.markdown(f'<div style="min-height:150px;padding:16px;border-radius:16px;border-left:5px solid {color};background:{color}0e"><small style="color:{color}">{escape(item.get("status","—").upper())}</small><h4>{escape(item.get("kind","Aksiyon"))}</h4><b>{escape(item.get("month","—"))}</b><p style="font-size:12px">{escape(item.get("reason",""))}</p></div>',unsafe_allow_html=True)


def render():
    s=st.session_state;st.title('🧮 Similasyon')
    with st.container(key='sim_section_tabs'):
        st.markdown('<div class="wfm-section-label">Bu ekranın bölümleri</div><div class="wfm-section-rule"></div>',unsafe_allow_html=True)
        view=st.segmented_control('Simülasyon bölümü',['Geçmiş Özeti','Parametreler','Senaryo Özeti','Aksiyonlar'],default='Geçmiş Özeti',key='sim_section',label_visibility='collapsed') or 'Geçmiş Özeti'
    if view=='Geçmiş Özeti':_history(s)
    elif view=='Parametreler':_parameters(s)
    elif view=='Senaryo Özeti':_scenario(s)
    else:
        _action_page(s)
