import streamlit as st
from html import escape
from ortak.bildirimler import items,mark_read,mark_many_read

# Okundu tik kutusu: işaretli ve işaretsiz hâl aynı 28px kutudur; işaretlenince yeşil zemin ve beyaz tik.
TICK_CSS=(
    '[class*="st-key-read_"]{display:flex;justify-content:center;margin:0}'
    '[class*="st-key-read_"] label{opacity:1!important;cursor:pointer;margin:0}'
    '[class*="st-key-read_"] label>div:first-of-type{width:28px!important;height:28px!important;min-width:28px;margin:0!important;'
    'box-sizing:border-box;border-radius:8px;border:2px solid #9bb3bd!important;background:#fff!important;opacity:1!important;position:relative}'
    '[class*="st-key-read_"] label>div:first-of-type>*{display:none}'
    '[class*="st-key-read_"] label:has(input:checked)>div:first-of-type{background:#1f9d55!important;border-color:#1f9d55!important}'
    '[class*="st-key-read_"] label:has(input:checked)>div:first-of-type::after{content:"✓";position:absolute;inset:0;display:flex;'
    'align-items:center;justify-content:center;color:#fff;font-size:var(--wfm-fs-xl);font-weight:800;line-height:1}'
    '[class*="st-key-read_"] label:has(input:disabled){cursor:default}'
)


def render():
    s=st.session_state
    st.markdown('''<div style="padding:20px 22px;border:1px solid #d9e7ed;border-radius:21px;background:linear-gradient(135deg,#edf8f8,#f7f4fb);margin-bottom:14px"><div style="font-size:var(--wfm-fs-2xl);font-weight:800;color:#315c6c">🔔 Bildirim Kutusu</div><div style="font-size:var(--wfm-fs-sm);color:#6b7f89;margin-top:5px">Hesabına ait vardiya, talep, onay ve uygulama haberlerini tek yerde takip et.</div></div>''',unsafe_allow_html=True)
    records=items(s);a,b=st.columns([2,1],vertical_alignment='bottom');categories=['Tümü']+sorted({p['Konu'] for p in records});kind=a.selectbox('Bildirim konusu',categories,key='notice_category');unread=b.toggle('Yalnızca okunmamışlar',False,key='notice_unread');chosen=[p for p in records if (kind=='Tümü' or p['Konu']==kind) and (not unread or not p['Okundu'])]
    if not chosen:st.info('Bu görünümde bildirim yok.');return
    summary,action=st.columns([4,1.45],vertical_alignment='center')
    summary.markdown(f'<div style="padding:11px 14px;border-radius:13px;background:#f3f8fa;color:#56717d;font-size:var(--wfm-fs-md)"><b>{len(chosen)}</b> bildirim gösteriliyor</div>',unsafe_allow_html=True)
    if action.button('Tümünü Okundu Yap',key='notices_all_read',use_container_width=True):
        mark_many_read(s,[p['id'] for p in chosen])
        st.rerun()
    colors=['#178d93','#7867ab','#bd8442','#4e82a7','#ae688d']
    card_color=lambda index,p:'#8a9aa3' if p['Okundu'] else colors[index%len(colors)]
    # Kartın kendisi bir Streamlit kapsayıcısıdır; böylece tik kutusu kartın içinde, sağ üstte durur.
    # Tüm kart stilleri tek blokta yazılır; kart başına ayrı stil öğesi araya boşluk ekler.
    st.markdown('<style>'+TICK_CSS+''.join(f'.st-key-notice_card_{i}{{margin-top:4px;padding:16px 20px;border:1px solid {c}32;border-left:5px solid {c};border-radius:16px;background:linear-gradient(135deg,{c}0d,#fff)}}'
        # Markdown kapsayıcısının varsayılan -16px alt boşluğu kartın alt dolgusunu yiyordu.
        f'.st-key-notice_card_{i} [data-testid="stMarkdownContainer"]{{margin-bottom:0!important}}' for i,c in ((i,card_color(i,p)) for i,p in enumerate(chosen)))+'</style>',unsafe_allow_html=True)
    for index,p in enumerate(chosen):
        color=card_color(index,p);card=f'notice_card_{index}'
        with st.container(key=card):
            # Tarih metnin sağında, tik ondan ayrı bir sütunda kartın dikey ortasında durur.
            body,tick=st.columns([12,1],vertical_alignment='center',gap='medium')
            body.markdown(f'<div style="display:flex;justify-content:space-between;gap:12px;color:{color}"><b>{escape(p["Başlık"])}</b><small>{escape(p["Tarih"][:16].replace("T"," "))}</small></div><div style="font-size:var(--wfm-fs-md);color:#566b76;margin-top:8px;line-height:1.55">{escape(str(p["İçerik"]))}</div><div style="display:inline-block;margin-top:10px;padding:4px 9px;border-radius:999px;background:{color}12;color:{color};font-size:var(--wfm-fs-2xs);font-weight:750">{escape(p["Konu"])}</div>',unsafe_allow_html=True)
            # Okunmamış bildirimde boş kutu; işaretlenince okundu kaydedilir. Okunmuşlar aynı kutuda yeşil tik olarak kilitli durur.
            # Okunmuş hâl ayrı anahtar kullanır; böylece Streamlit eski işaretsiz durumu taşımaz.
            if tick.checkbox('Okundu olarak işaretle',value=p['Okundu'],disabled=p['Okundu'],key=('read_done_' if p['Okundu'] else 'read_')+p['id'],label_visibility='collapsed') and not p['Okundu']:
                mark_read(s,p['id']);st.rerun()
