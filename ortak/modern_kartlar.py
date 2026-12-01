"""Ortak, aynı yükseklikte renkli bilgi kartları."""
from html import escape
from itertools import cycle
import streamlit as st

def metric_cards(items,*,equal_height=True,centered=False):
    colors=['#168390','#7663ac','#619757','#ca8960','#b06999','#5878aa']
    if equal_height:
        alignment="text-align:center;align-items:center;" if centered else ""
        cards=[]
        for (label,value),color in zip(items,cycle(colors)):
            cards.append(f'<div style="{alignment}padding:16px;border:1px solid {color}44;border-top:4px solid {color};border-radius:17px;background:{color}0d;color:{color};display:flex;flex-direction:column;justify-content:space-between;gap:12px"><b style="font-size:13px">{escape(str(label))}</b><strong style="font-size:clamp(19px,2vw,29px)">{escape(str(value))}</strong></div>')
        st.markdown('<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(140px,100%),1fr));grid-auto-rows:1fr;gap:10px">'+''.join(cards)+'</div>',unsafe_allow_html=True)
        return
    for col,(label,value),color in zip(st.columns(len(items)),items,cycle(colors)):
        col.markdown(f'<div style="border:1px solid {color}33;border-top:4px solid {color};background:linear-gradient(135deg,{color}0d,#fff);border-radius:17px;padding:17px;min-height:116px;color:{color}"><div style="font-size:13px;font-weight:650">{escape(str(label))}</div><div style="font-size:29px;font-weight:800;margin-top:14px">{escape(str(value))}</div></div>',unsafe_allow_html=True)


def breakdown_cards(cards, *, colors=None, notes=None):
    """Toplamı solda, gün veya grup ayrıntılarını renkli kutularda göster."""
    palette=colors or ['#258f94','#7c69b0','#c07845','#398a60','#b06999','#5878aa']
    blocks=[]
    for i,((title,total,details),accent) in enumerate(zip(cards,cycle(palette))):
        chips=''.join(
            f'<div style="display:flex;justify-content:space-between;gap:6px;background:{accent}18;border-radius:7px;padding:3px 7px">'
            f'<span>{escape(str(label))}</span><b>{escape(str(value))}</b></div>'
            for label,value in details)
        note=f'<small style="color:#526a76">{escape(notes[i])}</small>' if notes else ''
        blocks.append(
            f'<section style="padding:14px;color:#294c5b;border:1px solid {accent}40;border-top:4px solid {accent};border-radius:17px;'
            f'background:linear-gradient(140deg,{accent}12,#fff);display:grid;grid-template-rows:auto 1fr;gap:10px">'
            f'<b style="font-size:15px;color:{accent}">{escape(title)}</b>'
            f'<div style="display:grid;grid-template-columns:minmax(62px,.8fr) 1.35fr;align-items:center;gap:10px">'
            f'<div style="display:grid;gap:5px"><strong style="font-size:21px">{escape(str(total))}</strong>{note}</div>'
            f'<div style="display:grid;gap:4px;font-size:12px">{chips}</div></div></section>')
    st.markdown('<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(235px,100%),1fr));grid-auto-rows:1fr;gap:10px">'+''.join(blocks)+'</div>',unsafe_allow_html=True)
