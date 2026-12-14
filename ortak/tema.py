"""Kullanıcının seçtiği renk paletini ortak arayüze uygular."""

PALETTES={
    'Okyanus':{'primary':'#148797','soft':'#e8f6f7','dark':'#173e50','line':'#dbe9ee'},
    'Mürdüm':{'primary':'#7656a6','soft':'#f3edfb','dark':'#3e2b59','line':'#e7ddef'},
    'Orman':{'primary':'#217b62','soft':'#eaf6ef','dark':'#174638','line':'#d8ebe1'},
    'Gece':{'primary':'#405a86','soft':'#edf1f8','dark':'#1f304b','line':'#dce3ef'},
}


def css(name='Okyanus'):
    palette=PALETTES.get(name,PALETTES['Okyanus'])
    return f'''<style>
    :root{{--wfm-primary:{palette['primary']};--wfm-soft:{palette['soft']};--wfm-dark:{palette['dark']};--wfm-line:{palette['line']};}}
    h1,h2{{color:var(--wfm-dark)!important;border-bottom-color:var(--wfm-line)!important}}
    h3,.wfm-section-label{{color:var(--wfm-primary)!important}}
    .wfm-section-rule{{background:linear-gradient(90deg,var(--wfm-primary),var(--wfm-line) 62%,transparent)!important}}
    /* Palet yalnızca ekranın genel kimliğini değiştirir. Aksiyon ve seçim
       butonları kendi anlam renklerini korur. */
    [data-testid="stAppViewContainer"] .stAlert{{border-color:var(--wfm-line)!important}}
    [data-testid="stAppViewContainer"] div[data-testid="stMetric"]{{border-color:var(--wfm-line)!important}}
    section[data-testid="stSidebar"]{{border-right-color:var(--wfm-line)!important}}
    /* Ana menü: aktif sayfa ve üzerine gelme renkleri seçilen paleti izler. */
    section[data-testid="stSidebar"] .active-menu-item{{background:var(--wfm-soft)!important;border-color:var(--wfm-line)!important;border-left:5px solid var(--wfm-primary)!important;color:var(--wfm-dark)!important}}
    section[data-testid="stSidebar"] div.stButton>button:hover{{background:var(--wfm-soft)!important;border-color:var(--wfm-primary)!important;color:var(--wfm-dark)!important}}
    /* Ekran bölümleri: kutu yerine düz yazı; aktif bölümün altı palet rengiyle çizili. */
    [class*="_section_tabs"] [role="radiogroup"]{{display:flex!important;flex-wrap:wrap!important;justify-content:flex-start!important;column-gap:1.6rem!important;row-gap:.35rem!important;background:transparent!important;border:none!important;border-bottom:1px solid var(--wfm-line)!important;border-radius:0!important;padding:0!important;box-shadow:none!important}}
    [class*="_section_tabs"] button[data-variant="segmented_control"]{{background:transparent!important;border:none!important;border-bottom:2px solid transparent!important;border-radius:0!important;box-shadow:none!important;padding:.35rem .1rem!important;margin-bottom:-1px!important;min-height:0!important;flex:0 0 auto!important;white-space:nowrap!important;color:#5d7380!important}}
    [class*="_section_tabs"] button[data-variant="segmented_control"] p{{color:inherit!important;font-weight:600!important;font-size:.9rem!important}}
    [class*="_section_tabs"] button[data-variant="segmented_control"]:hover{{color:var(--wfm-primary)!important;background:transparent!important}}
    [class*="_section_tabs"] button[data-variant="segmented_control"][aria-checked="true"]{{color:var(--wfm-dark)!important;border-bottom:2px solid var(--wfm-primary)!important}}
    [class*="_section_tabs"] button[data-variant="segmented_control"][aria-checked="true"] p{{font-weight:750!important}}
    </style>'''
