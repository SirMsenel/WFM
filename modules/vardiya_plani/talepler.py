# Vardiya Plani / Talepler — bu ekranın / servisin uygulama kodu.
import streamlit as st
from ortak.talep_gorunumu import render_center


def render():
    st.subheader('Planlama Talep Merkezi')
    state=st.session_state
    if (state.get('profile') or {}).get('position') in {'wfm','planning_manager'}:
        with st.expander('Takım liderinde biten talepler'):
            st.caption('Vardiya değişimi ve gece vardiyası talepleri takım lideri onayıyla sonuçlanır. Yıllık izin, aşağıdaki gün sayısına kadar takım liderinde biter; daha uzunu planlamaya iletilir.')
            from ortak.talep_servisi import tl_leave_limit
            limit=st.number_input('Takım liderinde biten yıllık izin üst sınırı (gün)',0,30,tl_leave_limit(state),1,key='tl_leave_limit_input')
            if int(limit)!=tl_leave_limit(state):
                from ortak.calisma_alani_deposu import save_keys
                state.setdefault('shift_rules',{}).setdefault('request_routing',{})['tl_annual_leave_max_days']=int(limit)
                save_keys(state,['shift_rules']);st.success('Kaydedildi.')
    render_center('planning','planning_requests')
