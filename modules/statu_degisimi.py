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
    if not items:st.info('Statü değişim talebi yok.');return
    people={str(item['employee_id']):item for item in get_people(state)}
    for r in items:
        with st.container(border=True):
            a,b=r['before']
            owner=people.get(str(a['employee_id']),{}).get('full_name',a['employee_id']);peer=people.get(str(b['employee_id']),{}).get('full_name',b['employee_id'])
            status_color={'Karşı personel onayı':'#b98434','Takım Lideri onayı':'#6578b1','Uygulandı':'#2f8b69','Reddedildi':'#bd6262','İptal':'#7d8790'}.get(r['status'],'#66869c')
            st.markdown(f'<div style="padding:12px 14px;border-left:5px solid {status_color};border-radius:12px;background:{status_color}12"><div style="display:flex;justify-content:space-between;gap:10px"><b style="color:{status_color}">{r["status"]}</b><small>{pd.Timestamp(a["start"]):%d.%m.%Y}</small></div><div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:9px;font-size:12px"><span><small>İSTEYEN</small><br><b>{owner}</b><br>{a["kind"]} · {pd.Timestamp(a["start"]):%H:%M}–{pd.Timestamp(a["end"]):%H:%M}</span><span><small>KARŞI PERSONEL</small><br><b>{peer}</b><br>{b["kind"]} · {pd.Timestamp(b["start"]):%H:%M}–{pd.Timestamp(b["end"]):%H:%M}</span></div><div style="margin-top:8px;font-size:12px;color:#60747f">{r.get("reason") or "Gerekçe belirtilmedi"}</div></div>',unsafe_allow_html=True)
            if r['status'] in {'Karşı personel onayı','Takım Lideri onayı'}:
                x,y=st.columns(2)
                for col,label,value in [(x,'Onayla',True),(y,'Reddet',False)]:
                    if col.button(label,key='status_decide_'+r['id']+str(value)):
                        try:decide(state,r,value);st.rerun()
                        except ValueError as e:st.warning(str(e))


SWAP_COLORS={'Karşı personel onayı':'#b98434','Takım Lideri onayı':'#6578b1','Uygulandı':'#2f8b69','Reddedildi':'#bd6262','İptal':'#7d8790'}


def _compact_requests(state,items):
    """İzleme paneli için sade, tek satırlık statü değişim talepleri."""
    from html import escape
    people={str(item['employee_id']):item for item in get_people(state)}
    for r in items[:6]:
        a,b=r['before'];color=SWAP_COLORS.get(r['status'],'#66869c')
        peer=people.get(str(b['employee_id']),{}).get('full_name',b['employee_id'])
        st.markdown(f'<div style="display:grid;grid-template-columns:auto 1fr auto;gap:4px 10px;align-items:center;padding:9px 12px;margin:6px 0;border-radius:12px;background:#f7fafb;border:1px solid #e3ebef">'
                    f'<span style="font-size:11.5px;font-weight:700;color:{color};background:{color}14;border-radius:999px;padding:2px 9px">{escape(r["status"])}</span>'
                    f'<span style="font-size:13px;color:#24485a">{escape(a["kind"])} {pd.Timestamp(a["start"]):%H:%M} ⇄ {escape(b["kind"])} {pd.Timestamp(b["start"]):%H:%M}</span>'
                    f'<small style="color:#6b808b">{pd.Timestamp(a["start"]):%d.%m}</small>'
                    f'<small style="grid-column:2 / 4;color:#6b808b">Karşı personel: {escape(str(peer))}</small></div>',unsafe_allow_html=True)
        if r['status'] in {'Karşı personel onayı','Takım Lideri onayı'}:
            x,y=st.columns(2)
            for col,label,value in [(x,'Onayla',True),(y,'Reddet',False)]:
                if col.button(label,key='status_decide_'+r['id']+str(value),use_container_width=True):
                    try:decide(state,r,value);st.rerun()
                    except ValueError as e:st.warning(str(e))
