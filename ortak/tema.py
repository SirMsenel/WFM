"""Uygulamanın ortak görünüm kaynağı: yazı ölçeği, ölçüler, kart düzeni kuralları ve renk paleti.

Ekranlarda yazı boyutu ve köşe/boşluk değeri elle piksel olarak yazılmaz; buradaki değişkenler kullanılır:
    font-size:var(--wfm-fs-md)   veya Python'da   f"font-size:{FS['md']}"
Böylece tüm uygulama tek yerden ayarlanır, yakınlaştırma ve farklı ekran boyutlarında oranlar korunur.
"""

# Yazı ölçeği (rem: tarayıcı yakınlaştırması ve yazı boyutu ayarıyla birlikte ölçeklenir).
# Büyük başlık/değerler dar ekranda hafifçe küçülür, geniş ekranda sınırlı büyür.
FONT_SCALE={
    '2xs':'.65rem',                                   # ~10px  · çok küçük etiket
    'xs':'.7rem',                                     # ~11px  · rozet, ikincil not
    'sm':'.78rem',                                    # ~12.5px· açıklama, tablo notu
    'md':'.82rem',                                    # ~13px  · kart içi metin
    'base':'.88rem',                                  # ~14px  · normal metin
    'lg':'.97rem',                                    # ~15.5px· kart başlığı
    'xl':'1.1rem',                                    # ~17.5px· bölüm başlığı
    '2xl':'clamp(1.15rem, 1rem + .3vw, 1.4rem)',      # ~19–22px · küçük değer
    '3xl':'clamp(1.3rem, 1.05rem + .55vw, 1.75rem)',  # ~21–28px · kart değeri
    '4xl':'clamp(1.55rem, 1.2rem + .9vw, 2.3rem)',    # ~25–37px · büyük gösterge
}
FS={name:f'var(--wfm-fs-{name})' for name in FONT_SCALE}
RADIUS={'sm':'8px','md':'12px','lg':'17px','pill':'999px'}
SPACE={'xs':'4px','sm':'8px','md':'12px','lg':'16px','xl':'24px'}


def font_token(px):
    """Eski piksel değerini ölçekteki en yakın basamağa çevirir (geçiş için)."""
    px=float(px)
    for limit,name in [(10.5,'2xs'),(11.5,'xs'),(12.5,'sm'),(13.5,'md'),(14.5,'base'),(16,'lg'),(18,'xl'),(23,'2xl'),(29,'3xl')]:
        if px<=limit:return name
    return '4xl'


def base_css():
    """Her sayfadan (giriş ekranı dahil) önce yüklenen ölçek ve taşma kuralları."""
    tokens=''.join(f'--wfm-fs-{k}:{v};' for k,v in FONT_SCALE.items())+''.join(f'--wfm-radius-{k}:{v};' for k,v in RADIUS.items())+''.join(f'--wfm-space-{k}:{v};' for k,v in SPACE.items())
    return f'''<style>
    :root{{{tokens}}}
    /* Başlık hiyerarşisi — tüm ekranlar buradan beslenir:
       h1 ekran adı · h2 büyük bölüm · h3–h6 bölüm ve alt bölüm başlıkları (tek ve aynı stil).
       Kodda st.subheader, '### …', '#### …' ya da section_title() kullanılır; başlık elle HTML ile çizilmez. */
    h1{{font-size:2rem!important;letter-spacing:-.45px;color:var(--wfm-dark,#173e50)!important;margin-bottom:.45rem!important}}
    h2{{font-size:1.38rem!important;letter-spacing:-.2px;color:var(--wfm-dark,#214c61)!important;margin-top:1.8rem!important;padding:0 0 .52rem!important;border-bottom:1px solid var(--wfm-line,#dbe7ee)!important}}
    :is(h3,h4,h5,h6){{font-size:1.08rem!important;font-weight:650!important;line-height:1.35!important;letter-spacing:0!important;color:var(--wfm-primary,#257080)!important;margin-top:1.25rem!important;margin-bottom:.72rem!important;padding:0 0 .35rem!important;border-bottom:1px solid var(--wfm-line,#e1ebef)!important}}
    /* Kutunun ilk satırındaki başlık üstte boşluk bırakmaz. */
    [data-testid="stVerticalBlockBorderWrapper"] [data-testid="stVerticalBlock"]>div:first-child :is(h3,h4,h5,h6){{margin-top:0!important}}
    /* Kart içerikleri: HTML kartlar kapsayıcısından geniş olamaz, uzun metin kart dışına taşmaz satır kırar.
       :where düşük öncelik verir; kartın kendi satır içi stili her zaman üstündür. */
    [data-testid="stMarkdownContainer"] :where(div,section,article,span,p,b,strong,small,em,a,li){{min-width:0;overflow-wrap:break-word}}
    [data-testid="stMarkdownContainer"] :where(div,section,article,table){{box-sizing:border-box;max-width:100%}}
    [data-testid="stMarkdownContainer"] :where(img,svg){{max-width:100%;height:auto}}
    /* Yan yana Streamlit sütunları ve kutular daralabilsin; içerik kendi alanında kalsın.
       Küçük buton/simge sütunları yerinde kalır. Geniş içerikli bölümler (grafik, kart grubu)
       st.container(key="wfm_wrap_...") içine alınır: sütun 15rem'den darsa alt satıra kayar
       (Streamlit kendisi yalnızca 640px altı ekranda alt alta dizer, yakınlaştırmada dizmez). */
    [data-testid="stColumn"],[data-testid="stVerticalBlock"]{{min-width:0}}
    /* Yalnızca kabın kendi (dış) sütunları; kutu içindeki küçük sütunlar yerinde kalır. */
    [class*="st-key-wfm_wrap"]>[data-testid="stLayoutWrapper"]>[data-testid="stHorizontalBlock"]>[data-testid="stColumn"],
    [class*="st-key-wfm_wrap"]>[data-testid="stHorizontalBlock"]>[data-testid="stColumn"]{{min-width:min(15rem,100%)}}
    /* Tek satırda kalması gereken kısa değerler (saat, sayı) dar alanda kesilir, kartı patlatmaz. */
    [data-testid="stMarkdownContainer"] [style*="nowrap"]{{max-width:100%;overflow:hidden;text-overflow:ellipsis}}
    /* Ortak bileşenler */
    /* Ortak düzenler: dar ekranda ve yakınlaştırmada alta kayar, kart daralıp yazıyı taşırmaz. */
    .wfm-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(var(--wfm-min,150px),100%),1fr));gap:var(--wfm-gap,12px)}}
    .wfm-split{{display:grid;grid-template-columns:minmax(0,3fr) minmax(220px,1fr);gap:16px;align-items:stretch}}
    @media (max-width:1100px){{.wfm-split{{grid-template-columns:minmax(0,1fr)}}}}
    .wfm-note{{font-size:var(--wfm-fs-md);color:#4b6573;background:#f4f9fb;border:1px solid #dbe9ef;border-radius:var(--wfm-radius-md);padding:var(--wfm-space-sm) var(--wfm-space-md);margin:var(--wfm-space-xs) 0 var(--wfm-space-sm)}}
    .wfm-note b{{color:#24485a}}
    </style>'''



def section_title(text,note=None,level=3):
    """Ekran içi bölüm başlığı; tüm ekranlarda ana başlık stiliyle aynı görünür.

    level=4 alt başlık içindir; stil aynıdır, yalnızca belge yapısı farklıdır.
    """
    import streamlit as st
    st.markdown('#'*level+' '+str(text).replace('#','\\#'))
    if note:st.caption(note)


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
    :is(h3,h4,h5,h6),.wfm-section-label{{color:var(--wfm-primary)!important;border-bottom-color:var(--wfm-line)!important}}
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
