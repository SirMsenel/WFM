"""Aylık kapasite senaryosu, ters Erlang C ve yönetim aksiyonları."""
import math
import pandas as pd
import streamlit as st

from modules.mesai_plani.personel_ihtiyaci import erlang_c_metrics_for_m,erlang_c_required_agents
from ortak.personel import get_people,WORK_LABELS


def inverse_erlang(agents,aht=300,target=.8,seconds=20,occupancy=.85):
    from ortak.senaryolar import inverse_erlang_calls
    return inverse_erlang_calls(agents,aht,target,seconds,occupancy)


def _variation_cards(first,seconds,aht,shrink,sl):
    from ortak.modern_kartlar import metric_cards
    for scenario in ('İyi','Normal','Kötü'):
        peak=float(first.loc[first.Senaryo==scenario,'Tepe yarım saat çağrı'].iloc[0])
        st.markdown('#### '+scenario)
        cards=[]
        for delta in (-10,0,10):
            duration=max(1,aht+delta)
            net=erlang_c_required_agents(peak,duration,1800,sl/100,seconds,.85)['m']
            cards.append((f'AHT {duration} sn · SL %{sl}',f'{math.ceil(net/(1-shrink/100))} kişi'))
        metric_cards(cards)


def _history(state):
    import plotly.graph_objects as go
    from ortak.calisma_alani_deposu import load_calls
    from ortak.sabit_demo import history_rows
    from ortak.modern_kartlar import metric_cards
    daily=load_calls(False,state['workspace_db_path'])
    if daily.empty:
        st.info('Henüz aylık çağrı geçmişi yok.');return
    months=pd.to_datetime(daily.tarih).dt.strftime('%Y-%m')
    monthly=daily.groupby(months).cagri_sayisi.sum().to_frame('Çağrı')
    if 'answered_target' in daily:
        valid=daily.answered_target.notna()
        monthly['SL (%)']=100*daily[valid].groupby(months[valid]).answered_target.sum()/daily[valid].groupby(months[valid]).cagri_sayisi.sum().replace(0,float('nan'))
    rows=pd.DataFrame(history_rows(state,str(daily.tarih.min())[:10],str(daily.tarih.max())[:10]))
    if not rows.empty:
        rows['Ay']=pd.to_datetime(rows.date).dt.strftime('%Y-%m')
        monthly['Personel']=rows.groupby('Ay').employee_id.nunique()
    fig=go.Figure()
    for name,axis in [('Çağrı','y'),('Personel','y2'),('SL (%)','y3')]:
        if name in monthly:fig.add_scatter(x=monthly.index,y=monthly[name],name=name,mode='lines+markers',yaxis=axis)
    fig.update_layout(xaxis=dict(domain=[0,.84]),yaxis=dict(title='Çağrı'),yaxis2=dict(title='Personel',overlaying='y',side='right'),yaxis3=dict(title='SL (%)',overlaying='y',side='right',anchor='free',position=.97,range=[0,100]),legend=dict(orientation='h'))
    st.plotly_chart(fig,use_container_width=True)
    month=st.selectbox('İncelenecek ay',list(reversed(monthly.index)))
    if rows.empty:return
    selected=rows[rows.Ay==month]
    night=(selected.shift_code=='GECE')|((selected.start=='00:00') & selected.shift_code.isin(['WORK','MESAI']))
    metric_cards([('Çalışılan vardiya',selected.shift_code.isin(['WORK','MESAI','GECE']).sum()),('OFF',(selected.shift_code=='OFF').sum()),('Gece',night.sum()),('Yıllık izin',(selected.shift_code=='YILLIK_IZIN').sum()),('Rapor',(selected.shift_code=='RAPOR').sum())])


def _action_page(state,table):
    from ortak.simulasyon_aksiyonlari import submit,list_actions
    from html import escape
    month=st.selectbox('Aksiyon ayı',sorted(table.Ay.unique()),key='sim_action_month');kind=st.selectbox('Aksiyon',['Personel alım önerisi','Olağan dışı durum aksiyonu'],key='sim_action_kind');note=st.text_area('Aksiyon gerekçesi',key='sim_action_note')
    if st.button('Yönetim Onayına Gönder',disabled=not note.strip(),type='primary',key='sim_action_submit'):
        try:
            ident=submit(state,month,kind,note,table.to_dict('records'));st.success(f'Aksiyon #{ident} yönetici ve planlama onay merkezine gönderildi.')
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
    from ortak.senaryolar import simulate
    from ortak.calisma_alani_deposu import load_calls
    from ortak.modern_kartlar import metric_cards
    import plotly.express as px
    s=st.session_state;st.title('🧮 Similasyon')
    # Diğer ekranlarla aynı bölüm görünümü: düz yazı başlıklar, aktif olanın altı çizili.
    with st.container(key='sim_section_tabs'):
        st.markdown('<div class="wfm-section-label">Bu ekranın bölümleri</div><div class="wfm-section-rule"></div>',unsafe_allow_html=True)
        view=st.segmented_control('Simülasyon bölümü',['Geçmiş Özeti','Parametreler','Senaryo Özeti','Aksiyonlar'],default='Geçmiş Özeti',key='sim_section',label_visibility='collapsed') or 'Geçmiş Özeti'
    if view=='Geçmiş Özeti':_history(s);return
    if view!='Parametreler':
        saved=s.get('sim_calculated')
        if saved is None:st.info('Önce Parametreler ekranında senaryoyu hesaplayın.');return
        table,meta,sl,seconds,aht,shrink=saved
        if view=='Aksiyonlar':_action_page(s,table);return
        from ortak.senaryo_kartlari import render_scenarios
        render_scenarios(table,sl)
        with st.expander('Hesaplama yöntemi'):
            st.write('İleri Erlang C tepe yarım saatte gereken net ekibi, ters Erlang C mevcut ekibin hedef servis seviyesinde taşıyabileceği çağrı sayısını hesaplar. Varyasyonlar aynı ayın çağrı tahminini üç farklı AHT ile karşılaştırır.')
        month=st.selectbox('Varyasyon ayı',sorted(table.Ay.unique()))
        _variation_cards(table[table.Ay==month],seconds,aht,shrink,sl)
        st.plotly_chart(px.line(table,x='Ay',y='Gerekli personel',color='Senaryo',markers=True),use_container_width=True)
        fig=px.line(table,x='Ay',y='Simüle SL (%)',color='Senaryo',markers=True);fig.add_hline(y=sl,line_dash='dash');st.plotly_chart(fig,use_container_width=True)
        metric_cards([('Geçmiş gün',meta['history_days']),('Geçmiş hata',f"%{meta['wape']:.1f}"),('Senaryo farkı',f"±%{meta['spread']:.1f}")])
        st.download_button('Tüm Senaryo Aylarını CSV İndir',table.to_csv(index=False).encode('utf-8-sig'),'simulasyon_senaryolari.csv','text/csv');return
    st.subheader('Personel ve dönem')
    from ortak.demo_zamani import today as active_today
    from ortak.gunluk_tahmin_deposu import saved_daily,daily_label
    saved=s.get('sim_inputs',{})
    people=[p for p in get_people(s) if p.get('position')=='agent']
    with st.container(border=True):
        a,b,c=st.columns(3)
        groups=a.multiselect('Çalışma grupları',list(WORK_LABELS),default=saved.get('groups',list(WORK_LABELS)),format_func=WORK_LABELS.get)
        months=b.slider('Gelecek ay sayısı',1,24,saved.get('months',12))
        start=c.date_input('Senaryo başlangıcı',value=saved.get('start',(pd.Timestamp(active_today(s))+pd.offsets.MonthBegin(1)).date()))
        staff=sum(p['work_type'] in groups for p in people)
        a,b,c=st.columns(3)
        headcount=a.number_input('Başlangıç personel',0,100000,saved.get('headcount',staff) if groups==saved.get('groups') else staff)
        growth=b.number_input('Aylık çağrı büyümesi (%)',-50.,100.,saved.get('growth',2.))
        attrition=c.number_input('Aylık ayrılma (%)',0.,50.,saved.get('attrition',2.))
    st.subheader('Servis hedefleri ve çalışma süreleri')
    with st.container(border=True):
        a,b,c,d=st.columns(4)
        sl=a.slider('Hedef servis seviyesi (%)',50,99,saved.get('sl',80))
        aht=b.number_input('AHT (sn)',30,3600,saved.get('aht',300))
        shrink=c.slider('Toplam shrinkage (%)',0,90,saved.get('shrink',30))
        seconds=d.number_input('Hedef cevap süresi (sn)',5,120,saved.get('seconds',20),5)
        a,b=st.columns(2)
        days=a.slider('Kişi başına haftalık gün',1,6,saved.get('days',5))
        hours=b.number_input('Günlük çalışma (saat)',1.,12.,saved.get('hours',8.))
    records=saved_daily(s['workspace_db_path']);byid={r['id']:r for r in records}
    sources=['history',*byid]
    selected=st.selectbox('Tahmin kaynağı',sources,index=sources.index(saved['selected']) if saved.get('selected') in sources else 0,format_func=lambda i:'Son 12 ay geçmiş + gün/mevsim örüntüsü' if i=='history' else daily_label(byid[i],s['workspace_db_path']),key='sim_daily')
    profile=s.get('sp_active_ratio_profile_df')
    peak_share=float(profile['Oran(%)'].max())/100 if profile is not None and not profile.empty else 1/32
    if not st.button('Senaryoları Hesapla',type='primary'):return
    try:table,meta=simulate(load_calls(False,s['workspace_db_path']),start,months,headcount,aht,shrink/100,sl/100,seconds,growth=growth/100,attrition=attrition/100,days=days,hours=hours,peak_share=peak_share,forecast=byid[selected]['frame'] if selected!='history' else None)
    except ValueError as exc:st.info(str(exc));return
    s['sim_inputs']=dict(groups=groups,months=months,start=start,headcount=headcount,growth=growth,attrition=attrition,sl=sl,aht=aht,shrink=shrink,seconds=seconds,days=days,hours=hours,selected=selected)
    s['sim_calculated']=(table,meta,sl,seconds,aht,shrink)
    st.success('Senaryolar hazır. Senaryo Özeti bölümünden inceleyebilirsiniz.')
