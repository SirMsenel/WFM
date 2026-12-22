import pandas as pd
import streamlit as st
from ortak.statu_degisimleri import candidates,submit,requests,decide
from ortak.mola_servisi import records
from ortak.personel import get_people


def render_personal(state,day,inline=False):
    p=state['profile'];eid=str(p.get('employee_id'));all_rows=records(state);own={r['id']:r for r in all_rows if str(r['employee_id'])==eid and r['kind'] in {'Yemek','Mola'} and r['start'][:10]==str(day) and r['status']=='Planlı'}
    with (st.container() if inline else st.expander('Yemek / Mola Değişimi İste',expanded=False)):
        if not own:st.info('Bu gün için değiştirilebilir planlı yemek/mola yok.');return
        label=lambda r:f"{r['kind']} · {pd.Timestamp(r['start']):%H:%M}–{pd.Timestamp(r['end']):%H:%M}"
        # Satır içi kullanımda seçimler yan yana durur; alan kısa ve dengeli kalır.
        first,second=st.columns(2) if inline else (st.container(),st.container())
        ident=first.selectbox('Değiştireceğim statü',list(own),format_func=lambda i:label(own[i]),key='swap_status_own');others=candidates(state,ident);byid={r['id']:r for r in others};people={str(x['employee_id']):x for x in get_people(state)}
        if not byid:second.info('Aynı ekip, grup ve dilde vardiyaya uygun eş süreli değişim yok.');return
        other=second.selectbox('Uygun karşı personel ve statüsü',list(byid),format_func=lambda i:people.get(str(byid[i]['employee_id']),{}).get('full_name','')+' · '+label(byid[i]),key='swap_status_peer')
        reason_col,send_col=st.columns([3,1],vertical_alignment='bottom') if inline else (st.container(),st.container())
        reason=reason_col.text_input('Değişim gerekçesi',key='swap_status_reason')
        if send_col.button('Değişim Talebi Gönder',key='swap_status_send',type='primary' if inline else 'secondary',use_container_width=inline):
            try:submit(state,ident,other,reason);st.success('Değişim karşı personelin onayına gönderildi.')
            except ValueError as e:st.warning(str(e))
        st.caption('Önce karşı personel, ardından takım lideri onaylar. Onaylanana kadar mevcut saatler korunur.')


def render_requests(state,compact=False):
    items=requests(state)
    if compact:
        _compact_requests(state,items);return
    _request_list(state,items)


SWAP_COLORS={'Karşı personel onayı':'#b98434','Takım Lideri onayı':'#6578b1','Uygulandı':'#2f8b69','Reddedildi':'#bd6262','İptal':'#7d8790'}


def _compact_requests(state,items):
    """İzleme paneli için sade, tek satırlık statü değişim talepleri."""
    from html import escape
    people={str(item['employee_id']):item for item in get_people(state)}
    for r in items[:6]:
        a,b=r['before'];color=SWAP_COLORS.get(r['status'],'#66869c')
        peer=people.get(str(b['employee_id']),{}).get('full_name',b['employee_id'])
        st.markdown(f'<div style="display:grid;grid-template-columns:auto 1fr auto;gap:4px 10px;align-items:center;padding:9px 12px;margin:6px 0;border-radius:12px;background:#f7fafb;border:1px solid #e3ebef">'
                    f'<span style="font-size:var(--wfm-fs-xs);font-weight:700;color:{color};background:{color}14;border-radius:999px;padding:2px 9px">{escape(r["status"])}</span>'
                    f'<span style="font-size:var(--wfm-fs-md);color:#24485a">{escape(a["kind"])} {pd.Timestamp(a["start"]):%H:%M} ⇄ {escape(b["kind"])} {pd.Timestamp(b["start"]):%H:%M}</span>'
                    f'<small style="color:#6b808b">{pd.Timestamp(a["start"]):%d.%m}</small>'
                    f'<small style="grid-column:2 / 4;color:#6b808b">Karşı personel: {escape(str(peer))}</small></div>',unsafe_allow_html=True)
        if r['status'] in {'Karşı personel onayı','Takım Lideri onayı'}:
            x,y=st.columns(2)
            for col,label,value in [(x,'Onayla',True),(y,'Reddet',False)]:
                if col.button(label,key='status_decide_'+r['id']+str(value),use_container_width=True):
                    try:decide(state,r,value);st.rerun()
                    except ValueError as e:st.warning(str(e))


TERMINAL={'Uygulandı','Reddedildi','İptal'}
COACH_COLORS={'Bekliyor':'#c18e44','Onaylandı':'#2f8b69','Reddedildi':'#bd6262'}


def _request_list(state,items):
    """Onay Merkezi · Statü ve Koçluk Talepleri: talepler ekranıyla aynı listeli yapı; seçilen satırın durumu altta açılır."""
    from ortak.talep_durumu import steps_html,swap_steps,when
    from ortak.kocluk_talepleri import requests as coaching_requests,decide as decide_coaching,can_approve
    key='status_swap_center'
    people={str(item['employee_id']):item for item in get_people(state)}
    name=lambda eid:people.get(str(eid),{}).get('full_name',str(eid))
    span=lambda x:f"{pd.Timestamp(x['start']):%H:%M}–{pd.Timestamp(x['end']):%H:%M}"
    entries=[]
    for r in items:
        a,b=r['before']
        entries.append({'kind':'swap','raw':r,'id':r['id'],'created':r.get('created_at',''),'day':pd.Timestamp(a['start']),'type':a['kind']+' değişimi','owner':name(a['employee_id']),'own':span(a),
                        'peer':name(b['employee_id']),'other':span(b),'status':r['status'],'done':r['status'] in TERMINAL,'color':SWAP_COLORS.get(r['status'],'#66869c'),
                        'title':f"{pd.Timestamp(a['start']):%H:%M} ⇄ {pd.Timestamp(b['start']):%H:%M}",'steps':swap_steps(r,name(b['employee_id'])),'detail':r.get('reason')})
    for r in coaching_requests(state):
        done=r['status']!='Bekliyor';steps=[('Talep gönderildi',True,when(r.get('created_at'))),('Takım lideri kararı',done,(r['status']+(' · '+when(r.get('decided_at')) if r.get('decided_at') else '')) if done else 'Bekleniyor')]
        if r['status']=='Onaylandı':steps.append(('Ajandaya işlendi',True,'Takım liderinin ve personelin ajandasında'))
        entries.append({'kind':'coach','raw':r,'id':r['id'],'created':r.get('created_at',''),'day':pd.Timestamp(r['start']),'type':'Koçluk','owner':r.get('employee_name') or name(r['employee_id']),'own':span(r),
                        'peer':r.get('team_lead') or '—','other':'—','status':r['status'],'done':done,'color':COACH_COLORS.get(r['status'],'#66869c'),
                        'title':span(r),'steps':steps,'detail':r.get('reason')})
    stats=[('Bekleyen',sum(not e['done'] for e in entries),'#b6812c'),('Onaylanan',sum(e['status'] in {'Uygulandı','Onaylandı'} for e in entries),'#19856f'),('Reddedilen',sum(e['status']=='Reddedildi' for e in entries),'#ba626c')]
    st.markdown('<div style="display:flex;flex-wrap:wrap;gap:9px;margin:10px 0">'+''.join(f'<span style="background:{color}0d;color:{color};border:1px solid {color}33;border-radius:30px;padding:8px 16px;font-size:var(--wfm-fs-md)">{label} <b style="margin-left:12px">{count}</b></span>' for label,count,color in stats)+'</div>',unsafe_allow_html=True)
    filter_col,type_col,search_col=st.columns([1.5,1.1,1])
    category=filter_col.segmented_control('Göster',['Bekleyen kayıtlar','Sonuçlanan kayıtlar','Tüm kayıtlar'],default='Bekleyen kayıtlar',key=key+'_category') or 'Bekleyen kayıtlar'
    kind=type_col.segmented_control('Talep türü',['Tümü','Statü değişimi','Koçluk'],default='Tümü',key=key+'_kind') or 'Tümü'
    search=search_col.text_input('Kayıt ara',placeholder='Personel, talep türü veya kayıt numarası',key=key+'_search')
    shown=[e for e in entries if (category=='Tüm kayıtlar' or e['done']==(category=='Sonuçlanan kayıtlar'))
           and (kind=='Tümü' or (e['kind']=='coach')==(kind=='Koçluk'))
           and (not search or search.casefold() in ' '.join([e['id'],e['owner'],e['peer'],e['type'],e['detail'] or '']).casefold())]
    shown.sort(key=lambda e:e['created'],reverse=True)
    if not shown:st.info('Bu görünümde talep yok.');return
    rows=[{'Kayıt':e['id'],'Tür':e['type'],'Tarih':f"{e['day']:%d.%m.%Y}",'Personel':e['owner'],'Saat':e['own'],'Karşı personel / Onaylayan':e['peer'],'Karşı personelin saati':e['other'],'Durum':e['status']} for e in shown]
    st.caption('Durumunu görmek istediğin talebin satırına tıkla. Başlangıçta ilk kayıt gösterilir.')
    colors={**SWAP_COLORS,**COACH_COLORS};style=lambda v:f"color:{colors.get(v,'#66869c')};font-weight:700"
    event=st.dataframe(pd.DataFrame(rows).style.set_properties(**{'background-color':'#f6fafc','color':'#35566b'}).map(style,subset=['Durum']),hide_index=True,width='stretch',on_select='rerun',selection_mode='single-row',key=key+'_table')
    picked=event.selection.rows;e=shown[picked[0] if picked and picked[0]<len(shown) else 0];r=e['raw']
    st.markdown(steps_html({'kicker':f"{e['type']} · {e['owner']}",'title':e['title'],'badge':e['status'],'color':e['color'],'steps':e['steps'],'detail':e['detail']}),unsafe_allow_html=True)
    if e['kind']=='swap' and r['status'] in {'Karşı personel onayı','Takım Lideri onayı'}:
        x,y,_=st.columns([1,1,3])
        for col,label,value in [(x,'Onayla',True),(y,'Reddet',False)]:
            if col.button(label,key='status_decide_'+r['id']+str(value),use_container_width=True):
                try:decide(state,r,value);st.rerun()
                except ValueError as exc:st.warning(str(exc))
    if e['kind']=='coach' and r['status']=='Bekliyor':
        valid,why=can_approve(state,r)
        if not valid:st.warning(why+' Talebi reddedin ve gerekçeyi personele iletin.')
        note_col,x,y=st.columns([3,1,1],vertical_alignment='bottom')
        reason=note_col.text_input('Karar gerekçesi',key='center_coach_note_'+r['id'],placeholder='Ret işleminde zorunludur')
        if x.button('Onayla',key='center_coach_yes_'+r['id'],type='primary',disabled=not valid,use_container_width=True):
            try:decide_coaching(state,r['id'],True);st.rerun()
            except ValueError as exc:st.warning('Onay için ajandanda bu saati kapsayan çalışma aralığı olmalı: '+str(exc))
        if y.button('Reddet',key='center_coach_no_'+r['id'],disabled=not reason.strip(),use_container_width=True):
            try:decide_coaching(state,r['id'],False,reason);st.rerun()
            except ValueError as exc:st.warning(str(exc))
