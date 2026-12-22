# Ortak / Personel Grafikleri — bu ekranın / servisin uygulama kodu.
import altair as alt
import pandas as pd
import streamlit as st
from base64 import b64encode
from colorsys import hsv_to_rgb
from html import escape
from math import pi
from ortak.personel import LANG_LABELS
from ortak.il_merkezleri import CITIES

# A local schematic coastline keeps the map usable without a map-token or tiles.
BOUNDARY=[[26.0,40.0],[26.3,41.7],[28.1,42.0],[29.1,41.2],[31.0,41.1],[33.1,42.0],
          [35.1,42.0],[36.5,41.3],[38.0,41.0],[40.1,41.1],[41.5,41.5],[43.4,41.1],
          [44.8,39.7],[44.3,38.4],[44.7,37.2],[42.0,37.3],[41.0,37.1],[38.0,36.8],
          [36.6,36.2],[36.1,35.9],[35.7,36.8],[34.0,36.3],[32.0,36.1],[30.6,36.8],
          [29.0,36.6],[28.0,36.7],[27.3,37.0],[27.2,38.0],[26.3,38.3],[26.9,39.4],[26.0,40.0]]


def palette(count):
    colors = ['#118aa1', '#6574c4', '#e9a450', '#699d78', '#c05c89', '#1675b9']
    while len(colors) < count:
        rgb = hsv_to_rgb((len(colors) * .618034) % 1, .68, .75)
        colors.append('#%02x%02x%02x' % tuple(round(255 * v) for v in rgb))
    return colors[:count]


def map_svg(cities, languages):
    """Halkalar ortak dil renklerini kullanır. Yakın merkezleri çizgiyle ayır."""
    scale = 1.65 if len(cities) > 38 else 1.0
    canvas_w, canvas_h = round(1050*scale), round(490*scale)

    def point(lon, lat):
        return round((52 + (lon-26)*50)*scale), round((47 + (42.1-lat)*65)*scale)

    coast = ' '.join('%d,%d' % point(*p) for p in BOUNDARY)
    parts = [f'<polygon points="{coast}" fill="#eef5fa" stroke="#bfd1df" stroke-width="2"/>']
    labels, occupied = [], []
    colors = dict(zip(languages, palette(len(languages))))
    dense = len(cities) > 14
    radius, font = (16, 14) if dense else (27, 22)
    offsets = sorted(((x*12,y*12) for x in range(-18,19) for y in range(-18,19)),
                     key=lambda p:p[0]**2+p[1]**2)
    for city, values in sorted(cities.items(), key=lambda item:-sum(item[1].values())):
        if city not in CITIES:
            continue
        cx,cy = point(*CITIES[city])
        width = max(radius+6, len(city)*font*.29)
        for dx,dy in offsets:
            x,y = cx+dx,cy+dy
            if not width <= x <= canvas_w-width or not radius+6 <= y <= canvas_h-radius-font-10:
                continue
            if all(abs(x-ox)>width+w+3 or abs(y-oy)>2*radius+font+14 for ox,oy,w in occupied):
                break
        else:
            x,y = cx,cy
        occupied.append((x,y,width))
        if (x,y)!=(cx,cy):
            parts.append(f'<path d="M{cx} {cy} L{x} {y}" stroke="#7992a7" stroke-width="1.5"/>')
        total = sum(values.values())
        info = ' · '.join(f'{LANG_LABELS.get(k,k)} {v} (%{100*v/total:.1f})' for k,v in values.items())
        labels.append(f'<g transform="translate({x},{y})"><title>{city} · {escape(info)}</title>'
                      f'<circle r="{radius+4}" fill="white"/>')
        length, offset = 2*pi*radius, 0
        for lang, color in colors.items():
            if lang not in values:
                continue
            arc = length*values[lang]/total
            labels.append(f'<circle r="{radius}" fill="none" stroke="{color}" stroke-width="{radius*.32}" '
                          f'stroke-dasharray="{arc} {length}" stroke-dashoffset="{-offset}" transform="rotate(-90)"/>')
            offset += arc
        labels.append(f'<text y="{font*.35}" font-size="{font}" font-weight="700">{total}</text>'
                      f'<text y="{radius+font+5}" font-size="{font*.9}" stroke="white" '
                      f'stroke-width="3" paint-order="stroke">{city}</text></g>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {canvas_w} {canvas_h}" width="100%" '
            'text-anchor="middle" fill="#173e50" role="img" aria-label="İllere göre çağrı dili dağılımı">'
            + ''.join(parts+labels) + '</svg>')


def location_map(cities, languages):
    if not cities:
        return
    width = 1550 if len(cities)>38 else 980 if len(cities)>14 else 480
    # Streamlit, satır içi SVG etiketlerini temizler. Görseli yerel veri olarak sun.
    image = b64encode(map_svg(cities, languages).encode()).decode('ascii')
    st.html(f'<div style="overflow-x:auto"><img alt="Şehir ve çağrı dili dağılımı" '
            f'style="display:block;width:100%;min-width:{width}px" src="data:image/svg+xml;base64,{image}"></div>')
    st.caption('Halka renkleri çağrı dili payını, ortadaki sayı şehirdeki toplam temsilciyi gösterir.')
    unknown = sorted(set(cities)-set(CITIES))
    if unknown:
        st.caption('Yalnızca tabloda gösterilen konumlar · '+', '.join(unknown))


def city_table(cities, languages):
    return pd.DataFrame([{'Şehir': city, **{LANG_LABELS.get(k,k): counts.get(k,0) for k in languages},
                          'Toplam': sum(counts.values())} for city,counts in sorted(cities.items())])


def donut(counts,title,labels):
    st.markdown(f'**{title}**')
    values=pd.DataFrame([{'Grup':labels.get(k,k),'Personel':v} for k,v in counts.items()])
    if values.empty:
        st.info('Kayıt yok.');return
    colors=palette(len(values))
    ring=alt.Chart(values).mark_arc(innerRadius=50,outerRadius=76,cornerRadius=3).encode(
        theta='Personel:Q',color=alt.Color('Grup:N',scale=alt.Scale(domain=values.Grup.tolist(),range=colors[:len(values)]),legend=None),
        tooltip=['Grup:N','Personel:Q'])
    center=alt.Chart(pd.DataFrame({'Toplam':[int(values.Personel.sum())]})).mark_text(fontSize=26,fontWeight='bold',color='#173e50').encode(text='Toplam:Q')
    st.altair_chart((ring+center).properties(height=180),use_container_width=True)
    for i,record in enumerate(values.to_dict('records')):
        color=colors[i%len(colors)]
        st.markdown(f'<div style="display:grid;grid-template-columns:12px minmax(0,1fr) auto;align-items:center;gap:7px;padding:7px 9px;border-radius:10px;background:{color}0d;font-size:var(--wfm-fs-md)"><span style="width:10px;height:10px;border-radius:50%;background:{color};display:inline-block"></span><span>{escape(str(record["Grup"]))}</span><b style="text-align:center;color:{color};background:{color}18;border-radius:8px;padding:3px 5px">{record["Personel"]}</b></div>',unsafe_allow_html=True)


def render_summary(summary):
    st.markdown('### Aktif Personel Özeti')
    cities = summary.get('city_languages')
    if cities is None:
        # Eski özetlerde şehir ve dil arasında ilişki yok.
        cities = {city:{'Belirtilmemiş':n} for city,n in summary['location'].items() if n}
        languages = ['Belirtilmemiş']
    else:
        languages = list(summary['language'])
    with st.container(key='wfm_wrap_personnel_summary'):
        a,b,c=st.columns([1.7,1,1])
        with a:
            st.metric('Toplam aktif personel',summary['total'])
            location_map(cities,languages)
        with b:
            donut(summary['language'],'Dil dağılımı',LANG_LABELS)
        with c:
            donut(summary['work_type'],'Çalışma biçimi',{})

    if summary['total']:
        with st.expander('Şehir ve çağrı dili ayrıntıları'):
            st.dataframe(city_table(cities,languages),hide_index=True,use_container_width=True)
