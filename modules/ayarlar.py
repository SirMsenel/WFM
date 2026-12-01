# Ayarlar — bu ekranın / servisin uygulama kodu.
"""Ayarlar — Planlama tarafından yönetilen yetkilendirme ve bağlantı durumu."""
from pathlib import Path
import streamlit as st
from ortak.roller_ve_yetkiler import ROLE_LABELS,CAPTIONS,permissions,save_permissions


def render():
    state=st.session_state;st.title('⚙️ Ayarlar')
    if (state.get('profile') or {}).get('position')!='wfm':st.info('Yetkilendirme ayarlarını Planlama yönetir.');return
    st.subheader('Yetkilendirme')
    role=st.selectbox('Rol',list(ROLE_LABELS),format_func=ROLE_LABELS.get,key='permission_role')
    existing=permissions(state,role)
    options=[k for k in CAPTIONS if (k!='rapor_gir' or role=='tl') and (k!='yetki_yonet' or role=='wfm') and (k!='kayit_merkezi' or role in {'wfm','manager','assistant_manager','moderator','planning_manager'})]
    chosen=st.multiselect('İzin verilen işlemler',options,default=[k for k in existing if k in options],format_func=CAPTIONS.get,key='permission_flags_'+role)
    reason=st.text_input('Yetki değişikliği gerekçesi',key='permission_reason')
    if st.button('Yetkileri Kaydet',key='permission_save'):
        try:save_permissions(state,role,chosen,reason);st.success('Yetkiler kaydedildi ve kayıt merkezine işlendi.')
        except ValueError as exc:st.error(str(exc))
    st.subheader('Kurumsal Bağlantı Hazırlığı')
    from ortak.kurumsal_baglanti import connection_status
    st.dataframe(connection_status(),hide_index=True,use_container_width=True)
    st.caption('Bağlantı adresleri ve erişim sırları sunucu ortam değişkenlerinden alınır; şifre/token burada gösterilmez. Ayrıntılar KURUMSAL_BAGLANTI.md dosyasında.')


def render_feedback():
    from ortak.gorusler import submit,records
    state=st.session_state;st.subheader('Uygulama Hakkında')
    with st.form('feedback_form'):
        kind=st.selectbox('Gönderi türü',['Bilgi','Öneri','Talep','Şikâyet']);message=st.text_area('İçerik');anonymous=st.checkbox('Şikâyetimi kimliğim gizli olarak ilet')
        if st.form_submit_button('Gönder'):
            try:submit(state,kind,message,anonymous);st.success('Görüşün kaydedildi.')
            except ValueError as e:st.error(str(e))
    items=records(state)
    if items:st.dataframe([{'Tür':r['type'],'Gönderen':r['sender'] or 'Kimliği gizli','İçerik':r['message'],'Durum':r['status'],'Tarih':r['created_at']} for r in items],hide_index=True,use_container_width=True)

    if items and state['profile'].get('position') in {'wfm','planning_manager','moderator'}:
        byid={p['id']:p for p in items};ident=st.selectbox('Yanıtlanacak görüş',list(byid),format_func=lambda i:byid[i]['type']+' · '+byid[i]['created_at'][:16]+' · '+i[-6:],key='feedback_reply_pick');text=st.text_area('Kullanıcıya yanıt',key='feedback_reply_text')
        if st.button('Yanıtı Kaydet',key='feedback_reply_send'):
            try:
                from ortak.gorusler import reply
                reply(state,ident,text);st.success('Yanıt kullanıcının bildirim kutusuna eklendi.')
            except ValueError as e:st.warning(str(e))


def render_theme():
    state=st.session_state
    from ortak.tema import PALETTES
    from ortak.calisma_alani_deposu import save_keys
    st.subheader('Renk Paleti')
    st.caption('Bu seçim yalnızca arayüz görünümünü değiştirir; planlama verisi ve diğer kullanıcıların tercihleri etkilenmez.')
    current=state.get('ui_palette','Okyanus')
    choice=st.radio('Palet',list(PALETTES),index=list(PALETTES).index(current) if current in PALETTES else 0,horizontal=True,key='settings_palette')
    p=PALETTES[choice]
    st.markdown(f'<div style="height:76px;border-radius:16px;background:linear-gradient(120deg,{p["primary"]},{p["dark"]});padding:18px;color:white"><b>{choice}</b><br><small>Başlık, aktif düğme ve bölüm vurgularında bu palet kullanılır.</small></div>',unsafe_allow_html=True)
    if st.button('Renk Paletini Uygula',key='settings_palette_apply',type='primary'):
        state['ui_palette']=choice;save_keys(state);st.rerun()

def render_guide(filename):
    document = Path(__file__).resolve().parents[1] / filename
    st.markdown(document.read_text(encoding='utf-8'))


_old_render=render

def render():
    from ortak.gezinme import sections
    from modules.bildirim_kutusu import render as render_notices
    pages={'Görünüm':render_theme,'Bildirimler':render_notices,'Görüş ve Talepler':render_feedback,
           'Kullanım Kılavuzu':lambda: render_guide('PRD.md'),
           'Tasarım Sistemi':lambda: render_guide('design-system.md')}
    if (st.session_state.get('profile') or {}).get('position')=='wfm':pages={'Yetkilendirme':_old_render,**pages}
    sections('nav_settings',pages)
