"""Ortak, aynı yükseklikte renkli bilgi kartları."""
from html import escape
from itertools import cycle
import streamlit as st

def metric_cards(items,*,equal_height=True):
    colors=['#168390','#7663ac','#619757','#ca8960','#b06999','#5878aa']
    if equal_height:
        cards=[]
        for (label,value),color in zip(items,cycle(colors)):
            cards.append(f'<div style="padding:16px;border:1px solid {color}44;border-top:4px solid {color};border-radius:17px;background:{color}0d;color:{color};display:flex;flex-direction:column;justify-content:space-between;gap:12px"><b style="font-size:13px">{escape(str(label))}</b><strong style="font-size:clamp(19px,2vw,29px)">{escape(str(value))}</strong></div>')
        st.markdown('<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(140px,100%),1fr));grid-auto-rows:1fr;gap:10px">'+''.join(cards)+'</div>',unsafe_allow_html=True)
        return
    for col,(label,value),color in zip(st.columns(len(items)),items,cycle(colors)):
        col.markdown(f'<div style="border:1px solid {color}33;border-top:4px solid {color};background:linear-gradient(135deg,{color}0d,#fff);border-radius:17px;padding:17px;min-height:116px;color:{color}"><div style="font-size:13px;font-weight:650">{escape(str(label))}</div><div style="font-size:29px;font-weight:800;margin-top:14px">{escape(str(value))}</div></div>',unsafe_allow_html=True)


def breakdown_cards(cards):
    """Kartın solunda toplam, sağında kapsam içindeki değerler."""
    blocks=[]
    for (title,total,details),accent in zip(cards,cycle(['#326d77','#515e90','#46705e','#80576d'])):
        lines=''.join(f'<div style="display:flex;justify-content:space-between;gap:8px"><span>{escape(str(label))}</span><b>{escape(str(value))}</b></div>' for label,value in details)
        blocks.append(f'<section style="padding:14px;color:#293f4f;border:1px solid #dae4e8;border-top:3px solid {accent};border-radius:16px;background:linear-gradient(135deg,#fff,#f2f6f8);display:grid;grid-template-rows:auto 1fr;gap:10px"><b style="font-size:15px;color:{accent};border-bottom:1px solid #dbe4e8;padding-bottom:8px">{escape(title)}</b><div style="display:grid;grid-template-columns:minmax(62px,.8fr) 1.35fr;align-items:center;gap:10px"><strong style="font-size:20px">{escape(str(total))}</strong><div style="font-size:12px;line-height:1.7">{lines}</div></div></section>')
    st.markdown('<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(235px,100%),1fr));grid-auto-rows:1fr;gap:10px">'+''.join(blocks)+'</div>',unsafe_allow_html=True)
