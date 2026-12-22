"""Talep durum adımları: İzleme ve Onay Merkezi aynı görünümü kullanır."""
from html import escape
import pandas as pd


def when(value):
    stamp=pd.to_datetime(value,errors='coerce')
    return '' if pd.isna(stamp) else f'{stamp:%d.%m.%Y %H:%M}'


def steps_html(item):
    color=item['color']
    def step(label,done,info):
        dot=color if done else '#cfd9df'
        return (f'<div style="display:flex;gap:10px;align-items:flex-start"><i style="flex:none;width:11px;height:11px;border-radius:50%;margin-top:4px;background:{dot};box-shadow:0 0 0 3px {dot}26"></i>'
                f'<div><div style="font-size:var(--wfm-fs-md);font-weight:700;color:{"#24485a" if done else "#8a9aa4"}">{escape(label)}</div><div style="font-size:var(--wfm-fs-sm);color:#6b808b">{escape(str(info or ""))}</div></div></div>')
    reason=f'<div style="margin-top:10px;font-size:var(--wfm-fs-sm);color:#4b6573"><b>Gerekçe:</b> {escape(item["detail"])}</div>' if item.get('detail') else ''
    return (f'<div style="margin-top:12px;padding:14px 16px;border-radius:12px;background:#f9fbfd;border:1px solid #e3ebef;border-left:4px solid {color}">'
            f'<div style="display:flex;justify-content:space-between;gap:10px;margin-bottom:10px"><b style="color:#24485a">{escape(item["kicker"])} · {escape(item["title"])}</b>'
            f'<span style="font-size:var(--wfm-fs-xs);font-weight:700;color:{color};background:{color}14;border-radius:999px;padding:2px 10px">{escape(item["badge"])}</span></div>'
            f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px">{"".join(step(*x) for x in item["steps"])}</div>{reason}</div>')


def swap_steps(r,peer):
    """Statü değişim talebinin adımları: gönderildi → karşı personel → takım lideri."""
    order=['Karşı personel onayı','Takım Lideri onayı','Uygulandı'];status=r['status'];reached=order.index(status) if status in order else -1
    steps=[('Talep gönderildi',True,when(r.get('created_at'))),('Karşı personel onayı',reached>=1,peer),('Takım lideri onayı',reached>=2,r.get('team_lead') or '—')]
    if status in {'Reddedildi','İptal'}:steps.append((status,True,when(r.get('updated_at'))))
    return steps
