# Ortak / Seçim Kartları — saat aralığı seçilen küçük kartlar.
"""Başlangıç–bitiş saati, altında küçük süre kutusu ve kartın içinde Seç düğmesi olan seçim kartları."""
import re
from html import escape
import streamlit as st

INK='#24485a'
MUTED='#6b808b'
CSS='''<style>
[class*="st-key-optcard_"],[class*="st-key-optsel_"]{border:1px solid #dce6ed;border-radius:12px;padding:12px 10px 12px;background:#f9fbfd;gap:8px}
[class*="st-key-optsel_"]{border-color:#2f8b69;background:#eef8f3;box-shadow:0 0 0 1px #2f8b6955}
[class*="st-key-optcard_"] [data-testid="stMarkdownContainer"],[class*="st-key-optsel_"] [data-testid="stMarkdownContainer"]{margin-bottom:0!important}
[class*="st-key-optbtn_"]{display:flex!important;justify-content:center;width:100%!important}
[class*="st-key-optbtn_"] div.stButton{width:auto!important}
[class*="st-key-optcard_"] div.stButton > button,[class*="st-key-optsel_"] div.stButton > button{min-height:0!important;height:20px!important;width:auto!important;padding:0 14px!important;border-radius:6px!important;line-height:1!important;box-shadow:none!important;border-color:#cfdde4!important}
[class*="st-key-optsel_"] div.stButton > button{background:#2f8b69!important;border-color:#2f8b69!important;color:#fff!important}
[class*="st-key-optcard_"] div.stButton > button p,[class*="st-key-optsel_"] div.stButton > button p{font-size:var(--wfm-fs-xs)!important;font-weight:700!important;line-height:1!important}
</style>'''


# Kartın piksel yüksekliği (not satırlı / notsuz); kaydırmalı alanın tam iki satır göstermesi için.
CARD_NOTE=134
CARD_PLAIN=115


def _safe(value):
    return re.sub(r'[^A-Za-z0-9_-]','_',str(value))


def option_cards(items,key,selected=None,per_row=4,button='Seç',visible_rows=None,css=True):
    """items: id, title (ör. 11:15 – 11:45), minutes, isteğe bağlı note, color, kicker ve badge. Tıklanan kartın id'sini döndürür.
    visible_rows verilirse o kadar satır görünür, kalanlar aynı alanda aşağı kaydırılarak gelir."""
    # Stil tek bir boş satır kaplar; aynı sayfada birden çok kez basılırsa bölümler kayar.
    if css:st.markdown(CSS,unsafe_allow_html=True)
    rows=-(-len(items)//per_row)
    if visible_rows and rows>visible_rows:
        with st.container(height=visible_rows*(CARD_NOTE if any(i.get('note') for i in items) else CARD_PLAIN)+(visible_rows-1)*16+4,border=False):
            return option_cards(items,key,selected,per_row,button,css=False)
    clicked=None
    for offset in range(0,len(items),per_row):
        for col,item in zip(st.columns(per_row),items[offset:offset+per_row]):
            chosen=item['id']==selected;color=item.get('color','#168390')
            with col.container(key=('optsel_' if chosen else 'optcard_')+_safe(key)+'_'+_safe(item['id'])):
                note=f'<div style="font-size:var(--wfm-fs-xs);color:{MUTED};margin-top:5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{escape(item["note"])}</div>' if item.get('note') else ''
                # İsteğe bağlı: kicker (başlık üstü küçük etiket) ve badge (dakika kutusu yerine metin, ör. talep durumu).
                kicker=f'<div style="font-size:var(--wfm-fs-xs);font-weight:700;color:{color};margin-bottom:3px">{escape(item["kicker"])}</div>' if item.get('kicker') else ''
                badge=escape(item['badge']) if item.get('badge') else f'{item["minutes"]:.0f} dk'
                if item.get('chip'):
                    # Statü kartı düzeni: üstte tür ve durum, altında saat ve küçük not; sola yaslı ve alçak.
                    st.markdown(f'<div><div style="display:flex;justify-content:space-between;align-items:center;gap:6px;font-size:var(--wfm-fs-sm)"><span style="color:{color};font-weight:700;white-space:nowrap"><i style="display:inline-block;width:7px;height:7px;border-radius:50%;background:{color};margin-right:6px;vertical-align:1px"></i>{escape(item.get("kicker",""))}</span>'
                                f'<span style="padding:1px 7px;border-radius:6px;background:{color}14;color:{color};font-size:var(--wfm-fs-2xs);font-weight:700;white-space:nowrap">{badge}</span></div>'
                                f'<div style="font-size:var(--wfm-fs-lg);font-weight:700;color:{INK};margin-top:3px;white-space:nowrap">{escape(item["title"])}</div>{note}</div>',unsafe_allow_html=True)
                else:st.markdown(f'<div style="text-align:center">{kicker}<div style="font-size:var(--wfm-fs-lg);font-weight:750;color:{INK};white-space:nowrap">{escape(item["title"])}</div>'
                            f'<span style="display:inline-block;margin-top:5px;padding:1px 8px;border-radius:6px;background:{color}14;border:1px solid {color}33;color:{color};font-size:var(--wfm-fs-xs);font-weight:700">{badge}</span>{note}</div>',unsafe_allow_html=True)
                if st.button('✓ Seçildi' if chosen else button,key='optbtn_'+_safe(key)+'_'+_safe(item['id']),type='primary' if chosen else 'secondary'):clicked=item['id']
    return clicked
