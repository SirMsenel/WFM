# Ortak / Arayuz Tasarimi — bu ekranın / servisin uygulama kodu.
"""Arayüz Tasarımı — mevcut başlık ve simgeleri koruyan ortak görsel dil."""
APP_CSS='''<style>
.stMainBlockContainer{padding-top:2.6rem!important;max-width:1580px}
section[data-testid="stSidebar"]{background:linear-gradient(170deg,#f1f7fb 0%,#fff 70%)!important;border-right:1px solid #dce8ef}
section[data-testid="stSidebar"] button{border-radius:14px!important;border-color:#e0e9f0!important;box-shadow:none!important;transition:transform .14s,background .14s}
section[data-testid="stSidebar"] button:hover{transform:translateX(3px);background:#eaf6f8!important;border-color:#74b7c2!important}
.sidebar-profile-card{background:linear-gradient(135deg,#fff,#eaf5f7)!important;border:1px solid #d5e8ed!important;box-shadow:0 8px 25px #173e5010!important;border-radius:22px!important}
.sidebar-avatar{background:#d8eef1!important;color:#0c6373!important}
.sidebar-role-badge{background:#e6f5ef!important;color:#14684e!important;border-color:#c4e6d7!important}
.active-menu-item{background:linear-gradient(100deg,#dceff3,#f1f8fa)!important;border-left:4px solid #148797!important;box-shadow:none!important}
[data-testid="stMetricValue"]{font-variant-numeric:tabular-nums;color:#234553}
[data-testid="stVerticalBlockBorderWrapper"]{border-color:#dce6ed;border-radius:16px}
/* Ortak ekran hiyerarşisi: ana başlık > bölüm seçimi > alt başlık. */
h1{font-size:2rem!important;letter-spacing:-.45px;color:#173e50!important;margin-bottom:.45rem!important}
h2{font-size:1.38rem!important;letter-spacing:-.2px;color:#214c61!important;margin-top:1.8rem!important;padding:0 0 .52rem!important;border-bottom:1px solid #dbe7ee!important}
h3{font-size:1.08rem!important;color:#257080!important;margin-top:1.25rem!important;margin-bottom:.72rem!important;padding-bottom:.35rem!important;border-bottom:1px solid #e1ebef!important}
.wfm-section-label{font-size:11px;font-weight:800;letter-spacing:.11em;color:#4d8290;margin:1.1rem 0 .4rem;text-transform:uppercase}
.wfm-section-rule{height:1px;background:linear-gradient(90deg,#62a9b7,#dcebf0 62%,transparent);margin:.35rem 0 1rem}
div[data-testid="stSegmentedControl"]{padding:7px!important;background:#f4f8fa!important;border:1px solid #dce8ed!important;border-radius:15px!important;margin-bottom:1rem!important}
div[data-testid="stSegmentedControl"] button{border-radius:10px!important;font-size:13px!important;font-weight:650!important}
div[data-testid="stExpander"]{border:1px solid #dce8ed!important;border-radius:15px!important;overflow:hidden!important}
div[data-testid="stExpander"] summary{font-weight:700!important;color:#26596b!important}
/* Sol panel: daha dar, kompakt ve köşeli (kare/dikdörtgen) görünüm. */
section[data-testid="stSidebar"]{width:232px!important;min-width:232px!important}
section[data-testid="stSidebar"] [data-testid="stSidebarContent"]{padding:0!important}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding:.5rem .6rem 1rem!important}
section[data-testid="stSidebar"] div.stButton>button>div{justify-content:flex-start!important;width:100%!important}
section[data-testid="stSidebar"] [data-testid="stVerticalBlock"]{gap:.35rem!important}
section[data-testid="stSidebar"] .sidebar-profile-card{border-radius:6px!important;padding:8px 10px!important;margin-bottom:6px!important;box-shadow:none!important}
section[data-testid="stSidebar"] .sidebar-profile-top{gap:8px!important}
section[data-testid="stSidebar"] .sidebar-avatar{width:32px!important;height:32px!important;min-width:32px!important;border-radius:4px!important;font-size:15px!important}
section[data-testid="stSidebar"] .sidebar-user-name{font-size:13.5px!important;margin-bottom:1px!important}
section[data-testid="stSidebar"] .sidebar-user-username{font-size:11.5px!important;margin-bottom:3px!important}
section[data-testid="stSidebar"] .sidebar-role-badge{border-radius:3px!important;padding:1px 7px!important;font-size:10.5px!important}
section[data-testid="stSidebar"] div.stButton>button{min-height:32px!important;padding:4px 10px!important;border-radius:4px!important;justify-content:flex-start!important;text-align:left!important}
section[data-testid="stSidebar"] div.stButton>button p{font-size:13px!important}
section[data-testid="stSidebar"] div.stButton>button:hover{transform:none!important}
section[data-testid="stSidebar"] .active-menu-item{border-radius:4px!important;padding:0 10px!important;min-height:32px!important;display:flex!important;align-items:center!important;box-sizing:border-box!important;font-size:13px!important;line-height:1.2!important;margin:0!important}
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"]:has(.active-menu-item){margin-bottom:0!important}
section[data-testid="stSidebar"] div[data-testid="stExpander"]{border-radius:4px!important}
section[data-testid="stSidebar"] div[data-testid="stExpander"] summary{padding:6px 10px!important;font-size:13px!important}
section[data-testid="stSidebar"] .sidebar-divider{margin:4px 0 6px!important}
section[data-testid="stSidebar"] .sidebar-menu-title{font-size:11px!important;margin:2px 0 2px 2px!important;line-height:1.4!important}
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"]:has(.sidebar-menu-title),section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"]:has(.sidebar-profile-card){margin-bottom:0!important}
section[data-testid="stSidebar"] [data-testid="stSidebarHeader"]{height:2.25rem!important;min-height:0!important;padding-top:.4rem!important;padding-bottom:0!important}</style>'''
TR_LOCALE_JS='''<script>
(function(){
  // Streamlit tarih seçicisi dili ve haftanın ilk gününü tarayıcı dilinden alır.
  // Uygulama genelinde Türkçe ay/gün adları ve Pazartesi başlangıcı için tr-TR kullanılır.
  const w=(window.parent&&window.parent!==window)?window.parent:window;
  if(w.__wfmTrLocale)return;
  w.__wfmTrLocale=true;
  try{
    Object.defineProperty(w.Navigator.prototype,'language',{get(){return 'tr-TR'},configurable:true});
    Object.defineProperty(w.Navigator.prototype,'languages',{get(){return ['tr-TR','tr']},configurable:true});
    w.document.documentElement.lang='tr';
    w.dispatchEvent(new Event('languagechange'));
  }catch(e){}
})();
</script>'''


def apply_tr_locale():
    """Tarih seçicilerini Türkçe ve Pazartesi başlangıçlı gösterir."""
    import streamlit as st
    from inspect import signature
    if 'unsafe_allow_javascript' in signature(st.html).parameters:
        st.html(TR_LOCALE_JS,unsafe_allow_javascript=True)
    else:
        from streamlit.components.v1 import html
        html(TR_LOCALE_JS,height=0)


LOGIN_CSS='''<style>
.stApp{background:radial-gradient(ellipse at 20% 10%,#d7eff3 0%,transparent 50%),radial-gradient(ellipse at 85% 85%,#e9e5f8 0%,transparent 45%),#f7fafc!important}
.login-title{font-size:32px!important;letter-spacing:-.7px;color:#14394a!important}
.login-subtitle{color:#5f7681!important;line-height:1.65}
.login-logo{background:linear-gradient(135deg,#e1f2f5,#f4edff)!important;border-radius:22px;display:inline-block;padding:14px;box-shadow:0 8px 25px #29748115}
.login-badge{background:#e6f4f5!important;color:#236978!important;border:1px solid #d4e9ec!important}
div[data-testid="stForm"]{border:0!important;background:transparent!important;padding:0!important}
button[kind="secondaryFormSubmit"]{background:linear-gradient(100deg,#117f91,#3e718f)!important;color:white!important;border:0!important;border-radius:14px!important;min-height:48px;box-shadow:0 8px 20px #117f9125!important}
</style>'''
