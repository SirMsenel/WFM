"""Mevcut Plan · Yıllık İzin Kuralları: kaynak grubuna göre hakediş ve kullanım kriterleri."""
from copy import deepcopy
import pandas as pd
import streamlit as st

from ortak.personel import WORK_LABELS
from ortak.yillik_izin import all_rules

ORDER=('fulltime','akademi','dis_kaynak')
COLORS={'fulltime':'#0b87a0','akademi':'#8a55d4','dis_kaynak':'#c18e44'}


def _group(code,cfg):
    color=COLORS[code]
    st.markdown(f'<div style="border-top:4px solid {color};margin:-4px -4px 8px;padding-top:8px;font-size:var(--wfm-fs-xl);font-weight:750;color:#24485a">{WORK_LABELS[code]}</div>',unsafe_allow_html=True)
    st.markdown('**Hakediş**')
    cfg['min_service_years']=st.number_input('İlk hakediş için gereken kıdem (yıl)',0,5,int(cfg['min_service_years']),key=f'leave_min_years_{code}')
    table=st.data_editor(pd.DataFrame(cfg['tiers']).rename(columns={'years':'Kıdem (yıl ve üstü)','days':'İzin (gün)'}),num_rows='dynamic',hide_index=True,width='stretch',key=f'leave_tiers_{code}',
                         column_config={'Kıdem (yıl ve üstü)':st.column_config.NumberColumn(min_value=0,max_value=50,step=1,required=True),'İzin (gün)':st.column_config.NumberColumn(min_value=0,max_value=60,step=1,required=True)})
    cfg['tiers']=[{'years':int(t['Kıdem (yıl ve üstü)']),'days':int(t['İzin (gün)'])} for t in table.dropna().to_dict('records')]
    st.markdown('**Kullanım kriterleri**')
    cfg['min_days_per_request']=st.number_input('Talep başına en az gün',1,30,int(cfg['min_days_per_request']),key=f'leave_min_req_{code}')
    cfg['max_days_per_request']=st.number_input('Talep başına en fazla gün',0,60,int(cfg['max_days_per_request']),key=f'leave_max_req_{code}',help='0: sınır yok')
    cfg['notice_days']=st.number_input('En az kaç gün önceden talep edilir',0,90,int(cfg['notice_days']),key=f'leave_notice_{code}')
    cfg['allow_advance']=st.checkbox('Kalan hakkı aşan (avans) izne izin ver',bool(cfg['allow_advance']),key=f'leave_advance_{code}',help='Kapalıyken hakediş dolmamış veya kalan hakkı aşan talep oluşturulamaz.')
    if cfg['max_days_per_request'] and cfg['max_days_per_request']<cfg['min_days_per_request']:
        st.warning('Talep başına en fazla gün, en az günden küçük olamaz.')
        return False
    if not cfg['tiers']:
        st.warning('En az bir hakediş kademesi girin.')
        return False
    return True


def render():
    s=st.session_state
    st.subheader('Yıllık İzin Kuralları')
    st.caption('Personel, işe giriş yıldönümünde kendi kaynak grubunun kademesindeki gün sayısını hak eder; izin yılı her yıldönümünde yenilenir. '
               'Kullanım kriterleri personel yıllık izin talebi oluştururken denetlenir; kullanım yayınlanmış plandaki yıllık izin günlerinden sayılır.')
    groups=deepcopy(all_rules(s));valid=True
    for col,code in zip(st.columns(3),ORDER):
        with col.container(border=True):valid=_group(code,groups[code]) and valid
    if st.button('Kaydet ve Uygula',type='primary',key='leave_rules_apply',disabled=not valid):
        from ortak.mesai_kurallari_servisi import apply_rules
        rules=deepcopy(s['shift_rules']);rules['annual_leave']={'groups':groups}
        try:
            apply_rules(s,rules,False);st.success('Yıllık izin kuralları kaydedildi.')
        except (ValueError,TypeError) as exc:st.warning('Kurallar kaydedilemedi: '+str(exc))
