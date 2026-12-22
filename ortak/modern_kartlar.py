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
            cards.append(f'<div style="{alignment}padding:16px;border:1px solid {color}44;border-top:4px solid {color};border-radius:17px;background:{color}0d;color:{color};display:flex;flex-direction:column;justify-content:space-between;gap:12px"><b style="font-size:var(--wfm-fs-md)">{escape(str(label))}</b><strong style="font-size:var(--wfm-fs-3xl)">{escape(str(value))}</strong></div>')
        st.markdown('<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(140px,100%),1fr));grid-auto-rows:1fr;gap:10px">'+''.join(cards)+'</div>',unsafe_allow_html=True)
        return
    for col,(label,value),color in zip(st.columns(len(items)),items,cycle(colors)):
        col.markdown(f'<div style="border:1px solid {color}33;border-top:4px solid {color};background:linear-gradient(135deg,{color}0d,#fff);border-radius:17px;padding:17px;min-height:116px;color:{color}"><div style="font-size:var(--wfm-fs-md);font-weight:650">{escape(str(label))}</div><div style="font-size:var(--wfm-fs-3xl);font-weight:800;margin-top:14px">{escape(str(value))}</div></div>',unsafe_allow_html=True)


def hms(minutes):
    """Dakikayı saat:dakika:saniye yaz; toplamlar 24 saati aşabildiğinden saat alanı sınırsızdır."""
    hours,rest=divmod(max(0,round(float(minutes)*60)),3600)
    mins,secs=divmod(rest,60)
    return f'{hours:02d}:{mins:02d}:{secs:02d}'


def _inset(value,caption,accent):
    """Kartın solunda toplamı taşıyan beyaz iç kart."""
    return (f'<div style="display:grid;gap:4px;align-content:center;justify-items:center;text-align:center;padding:10px 8px;'
            f'background:#fff;border:1px solid {accent}33;border-radius:12px;box-shadow:0 2px 6px {accent}14">'
            f'<strong style="font-size:var(--wfm-fs-xl);letter-spacing:.3px;font-variant-numeric:tabular-nums;white-space:nowrap">{escape(str(value))}</strong>'
            f'<small style="font-size:var(--wfm-fs-2xs);color:{accent};letter-spacing:.4px;font-weight:700">{escape(str(caption))}</small></div>')


def inset_cards(cards, *, colors=None, min_width=210, per_row=None):
    """Başlığı üstte, değerleri beyaz iç kartlarda gösteren tek parça kartlar.

    cards: (başlık, [(değer, açıklama), ...]) listesi; her çift alt alta ayrı iç kartta durur.
    per_row verilirse bir satırda en fazla o kadar kart durur; dar ekranda yine alta kayar.
    """
    palette=colors or ['#258f94','#7c69b0','#c07845','#398a60','#b06999','#5878aa']
    blocks=[]
    for (title,values),accent in zip(cards,cycle(palette)):
        blocks.append(
            f'<section style="padding:14px;color:#294c5b;border:1px solid {accent}40;border-top:4px solid {accent};border-radius:17px;'
            f'background:linear-gradient(140deg,{accent}12,#fff);display:grid;grid-template-rows:auto 1fr;gap:10px">'
            f'<b style="font-size:var(--wfm-fs-lg);color:{accent}">{escape(str(title))}</b>'
            f'<div style="display:grid;gap:8px;align-content:center">{"".join(_inset(v,c,accent) for v,c in values)}</div></section>')
    track=f'minmax(max(min({min_width}px,100%),calc((100% - {10*(per_row-1)}px)/{per_row})),1fr)' if per_row else f'minmax(min({min_width}px,100%),1fr)'
    st.markdown(f'<div style="display:grid;grid-template-columns:repeat({"auto-fill" if per_row else "auto-fit"},{track});grid-auto-rows:1fr;gap:10px">'+''.join(blocks)+'</div>',unsafe_allow_html=True)


def breakdown_cards(cards, *, colors=None, notes=None, total_caption=None):
    """Toplamı solda, gün veya grup ayrıntılarını renkli kutularda göster.

    total_caption verilirse toplam, kart içinde ayrı bir iç kartta ve altında bu açıklamayla durur.
    Toplam (değer, açıklama) çiftlerinden oluşan bir liste ise her çift alt alta ayrı iç kartta durur.
    """
    palette=colors or ['#258f94','#7c69b0','#c07845','#398a60','#b06999','#5878aa']
    blocks=[]
    inset=total_caption is not None or any(isinstance(total,list) for _,total,_ in cards)
    for i,((title,total,details),accent) in enumerate(zip(cards,cycle(palette))):
        chips=''.join(
            f'<div style="display:flex;justify-content:space-between;gap:6px;background:{accent}18;border-radius:7px;padding:3px 7px">'
            f'<span>{escape(str(label))}</span><b>{escape(str(value))}</b></div>'
            for label,value in details)
        note=f'<small style="color:#526a76">{escape(notes[i])}</small>' if notes else ''
        if isinstance(total,list):
            total_html=f'<div style="display:grid;gap:8px;align-content:center">{"".join(_inset(v,c,accent) for v,c in total)}{note}</div>'
        elif total_caption is None:
            total_html=f'<div style="display:grid;gap:5px"><strong style="font-size:var(--wfm-fs-2xl)">{escape(str(total))}</strong>{note}</div>'
        else:
            total_html=f'<div style="display:grid;gap:5px;align-content:center">{_inset(total,total_caption,accent)}{note}</div>'
        blocks.append(
            f'<section style="padding:14px;color:#294c5b;border:1px solid {accent}40;border-top:4px solid {accent};border-radius:17px;'
            f'background:linear-gradient(140deg,{accent}12,#fff);display:grid;grid-template-rows:auto 1fr;gap:10px">'
            f'<b style="font-size:var(--wfm-fs-lg);color:{accent}">{escape(title)}</b>'
            f'<div style="display:grid;grid-template-columns:{"minmax(112px,.95fr)" if inset else "minmax(62px,.8fr)"} 1.35fr;align-items:center;gap:10px">'
            f'{total_html}'
            f'<div style="display:grid;gap:4px;font-size:var(--wfm-fs-sm);font-variant-numeric:tabular-nums">{chips}</div></div></section>')
    st.markdown('<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(235px,100%),1fr));grid-auto-rows:1fr;gap:10px">'+''.join(blocks)+'</div>',unsafe_allow_html=True)


def ring_card(label,value_html,gradient,color='#278b83',note='',sublabel='',min_height=215):
    """Halka göstergeli kart (HTML). Halka kart genişliğine göre küçülür, değer halkanın içinde kalır.

    gradient: halkanın conic-gradient renk dizisi; value_html: halka ortasındaki (kaçışlı) içerik.
    Birden fazla kart ring_grid ile yan yana dizilir ve dar ekranda alta kayar.
    """
    sub=f'<div style="font-size:var(--wfm-fs-xs);color:#71828b">{escape(sublabel)}</div>' if sublabel else ''
    return (f'<div style="min-height:{min_height}px;container-type:inline-size;padding:13px 8px;border:1px solid {color}2f;border-radius:var(--wfm-radius-lg);'
            f'background:linear-gradient(145deg,{color}0c,#fff);text-align:center;display:flex;flex-direction:column;align-items:center">'
            f'<b style="font-size:var(--wfm-fs-md);color:#315363;min-height:2.4em;display:flex;align-items:center">{escape(label)}</b>{sub}'
            f'<div style="width:min(7.2rem,100%);aspect-ratio:1;margin:8px auto;border-radius:50%;background:conic-gradient({gradient});display:grid;place-items:center">'
            f'<div style="width:72%;aspect-ratio:1;border-radius:50%;background:#fff;display:grid;place-items:center;padding:4px;line-height:1.15;'
            f'font-size:clamp(.7rem,13cqi,var(--wfm-fs-xl));font-weight:800;color:#294b5b">{value_html}</div></div>'
            f'<div style="font-size:var(--wfm-fs-2xs);color:#71828b;margin-top:auto">{note}</div></div>')


def ring_grid(cards,min_width=120):
    st.markdown(f'<div class="wfm-grid" style="--wfm-min:{min_width}px;--wfm-gap:10px">'+''.join(cards)+'</div>',unsafe_allow_html=True)


def portion_gradient(portion,color):
    degree=round(max(0.,min(1.,portion))*360,1)
    return f'{color} 0deg {degree}deg,#e9eef2 {degree}deg 360deg'
