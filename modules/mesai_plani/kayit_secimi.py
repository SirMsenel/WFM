# Mesai Plani / Kayit Secimi — bu ekranın / servisin uygulama kodu.
# modules/shift_planner/ratio_registry.py
import pandas as pd
import streamlit as st


# ----------------------------
# Render helpers
# ----------------------------
# Oranlar yüzde olarak, noktadan sonra 2 basamakla gösterilir (ör. 4.12%).
RATIO_COLUMNS = {
    "Aralık": st.column_config.TextColumn("Saat aralığı"),
    "Oran(%)": st.column_config.NumberColumn("Oran", format="%.2f%%"),
}


def _render_day_tables(profile_df: pd.DataFrame):
    order = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
    df = profile_df.copy()
    if "Tarih" in df:
        # Çok haftalı profillerde her gün için ilk haftanın oranları gösterilir.
        df = df.sort_values("Tarih").drop_duplicates(["Gün", "Slot"], keep="first")
    df["Gün"] = pd.Categorical(df["Gün"], categories=order, ordered=True)
    df = df.sort_values(["Gün", "Slot"])

    # Daha sade tablo: Gün ismini tekrar etmeyelim (başlık zaten gün)
    day_groups = {
        d: df[df["Gün"] == d][["Aralık", "Oran(%)"]].reset_index(drop=True)
        for d in order
    }

    st.markdown("#### 📋 Gün Bazında Oran Tabloları")
    st.caption("Her gün 48 slot toplamı ~%100 olacak şekilde normalize edilir.")

    top_days = order[:4]
    bot_days = order[4:]

    cols_top = st.columns(4)
    for i, d in enumerate(top_days):
        with cols_top[i]:
            st.markdown(f"**{d}**")
            st.dataframe(
                day_groups[d],
                use_container_width=True,
                hide_index=True,
                height=360,
                column_config=RATIO_COLUMNS,
            )

    cols_bot = st.columns(3)
    for i, d in enumerate(bot_days):
        with cols_bot[i]:
            st.markdown(f"**{d}**")
            st.dataframe(
                day_groups[d],
                use_container_width=True,
                hide_index=True,
                height=360,
                column_config=RATIO_COLUMNS,
            )


def _render_heatmap(profile_df: pd.DataFrame):
    try:
        import plotly.express as px
    except Exception:
        st.info("Plotly yoksa heatmap gösterilemez.")
        return

    order = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
    df = profile_df.copy()
    df["Gün"] = pd.Categorical(df["Gün"], categories=order, ordered=True)
    df = df.sort_values(["Gün", "Slot"])

    piv = df.pivot_table(index="Gün", columns="Slot", values="Oran(%)", aggfunc="mean").reindex(order)
    piv.columns=[f'{(int(slot)-1)//2:02d}:{((int(slot)-1)%2)*30:02d}–{int(slot)//2:02d}:{(int(slot)%2)*30:02d}' for slot in piv.columns]

    fig = px.imshow(
        piv.values,
        x=list(piv.columns),
        y=list(piv.index),
        aspect="auto",
        labels={"x": "Saat aralığı", "y": "Gün", "color": "Oran(%)"},
        title="Gün × Yarım Saat Dağılımı",
    )
    fig.update_layout(height=420, margin=dict(l=20, r=20, t=50, b=20))
    st.plotly_chart(fig, use_container_width=True)


def _render_day_line(profile_df: pd.DataFrame, key_prefix: str = "sp_reg_line"):
    try:
        import plotly.express as px
    except Exception:
        st.info("Plotly yoksa çizgi grafiği gösterilemez.")
        return

    order = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]

    c1, c2 = st.columns([1.2, 2.8])
    with c1:
        day_pick = st.selectbox("Gün seç", ["Tümü"]+order, index=0, key=f"{key_prefix}_day")
    with c2:
        st.caption("X: yarım saat aralığı • Y: çağrı payı (%)")

    dfp = profile_df.copy().sort_values(["Gün","Slot"]) if day_pick=="Tümü" else profile_df[profile_df["Gün"] == day_pick].copy().sort_values("Slot")
    fig = px.line(
        dfp,
        x="Aralık",
        y="Oran(%)",
        color="Gün" if day_pick=="Tümü" else None,
        markers=True,
        title="7 Gün · Gün İçi Çağrı Dağılımı" if day_pick=="Tümü" else f"{day_pick} — Gün İçi Çağrı Dağılımı",
        category_orders={'Gün':order},
    )
    fig.update_layout(height=330, title_pad_b=6, margin=dict(l=20, r=20, t=60, b=20))
    fig.update_xaxes(tickangle=-45)
    st.plotly_chart(fig, use_container_width=True)


def _meta_kpi(meta: dict, pick: str):
    k1, k2, k3, k4 = st.columns([1.6, 1.0, 1.0, 1.0])
    k1.metric("📌 Profil", pick)
    k2.metric("🧼 IQR", "Açık" if meta.get("iqr_used") else "Kapalı")
    k3.metric("⚙️ Yöntem", (meta.get("iqr_mode") or "-").upper())
    rows_after = meta.get("rows_used_after_iqr", 0)
    if isinstance(rows_after, (int, float)):
        k4.metric("📦 Kayıt", f"{int(rows_after):,}")
    else:
        k4.metric("📦 Kayıt", str(rows_after))


LIST_COLUMNS=[.35,3.2,2.4,1.9,1.15]
VISIBLE_ROWS=5
ROW_HEIGHT=45

PROFILE_LIST_CSS='''<style>
.st-key-profile_list{background:#fbfdfe!important;border-color:#e3edf2!important;border-radius:10px!important;padding:6px 10px!important}
.st-key-profile_list [data-testid="stVerticalBlock"]{gap:0!important}
.st-key-profile_rows_scroll{padding:0!important;overscroll-behavior:contain}
[class*="st-key-profile_row_"]{border-top:1px solid #edf2f5;padding:7px 4px;border-radius:6px;transition:background .15s}
[class*="st-key-profile_row_"]:hover{background:#f1f7fa}
[class*="st-key-profile_row_"][class*="_active"]{background:#eef8f4;box-shadow:inset 3px 0 0 #2f9e7a}
/* Streamlit yazı bloklarının altına -16px boşluk ekler; satırda dikey ortalamayı bozar. */
.st-key-profile_list [data-testid="stMarkdownContainer"]{margin:0!important}
.st-key-profile_list [data-testid="stColumn"]>div{justify-content:center!important}
[class*="st-key-profile_row_"] [data-testid="stCheckbox"] label{margin:0!important;padding:0!important;min-height:0!important}
.wfm-pl-head{font-size:var(--wfm-fs-xs);font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#7a919c;line-height:20px;padding:2px 0 6px}
.wfm-pl-head.btn{text-align:center}
.wfm-pl-name{display:flex;align-items:center;gap:8px;font-size:var(--wfm-fs-base);line-height:20px;font-weight:650;color:#24485a;overflow-wrap:anywhere}
.wfm-pl-meta{font-size:var(--wfm-fs-md);line-height:20px;color:#5f7884;font-variant-numeric:tabular-nums}
.wfm-pl-badge{flex:none;padding:0 8px;border-radius:999px;background:#d9f1e7;color:#1f7a5c;font-size:var(--wfm-fs-xs);line-height:18px;font-weight:700}
[class*="st-key-profile_row_"] div.stButton>button{min-height:30px!important;height:30px!important;padding:0 10px!important;border-radius:8px!important;background:#fff!important;border:1px solid #bcd9e2!important;color:#1f6f82!important;box-shadow:none!important;display:flex!important;align-items:center!important;justify-content:center!important}
[class*="st-key-profile_row_"] div.stButton>button p{display:block!important;font-size:var(--wfm-fs-md)!important;font-weight:600!important;line-height:20px!important;margin:0!important}
[class*="st-key-profile_row_"] div.stButton>button:hover{background:#eaf5f8!important;border-color:#7fb9c7!important;transform:none!important}
[class*="st-key-profile_row_"] div.stButton>button:disabled{background:#2f9e7a!important;border-color:#2f9e7a!important;color:#fff!important;opacity:1!important;cursor:default!important}
[class*="st-key-profile_row_"] div.stButton>button:disabled p{color:#fff!important}
</style>'''


def _fmt_date(value):
    try:return pd.Timestamp(value).strftime('%d.%m.%Y')
    except (ValueError,TypeError):return str(value)


def _period_text(meta):
    start=meta.get('range_start') or meta.get('week_start');end=meta.get('range_end') or meta.get('week_end')
    if start and end:return f'{_fmt_date(start)} – {_fmt_date(end)}'
    if start:return _fmt_date(start)
    return 'Genel'


def _saved_text(created_at):
    if not created_at:return '—'
    try:return pd.Timestamp(created_at).strftime('%d.%m.%Y · %H:%M')
    except (ValueError,TypeError):return str(created_at)


# ----------------------------
# UI
# ----------------------------
def render():
    st.subheader("🗂️ Kayıt Seçim (Oran Profilleri)")
    st.markdown("---")

    profiles = st.session_state.get("sp_ratio_profiles", [])
    if not profiles:
        st.info("Henüz kayıt yok. Önce 'Oran Profili' ekranında profil üretip kaydet.")
        return
    from ortak.profil_yonetimi import manage_profiles
    import hashlib
    active=st.session_state.get('sp_active_ratio_profile_name')
    from html import escape
    st.markdown(PROFILE_LIST_CSS,unsafe_allow_html=True)
    selected=[];action=None;activate_name=None
    # Sıra yalnızca kayıt zamanına bağlı (en yeni üstte); aktif yapılan profil yerinde kalır.
    ordered=sorted(profiles,key=lambda p:str(p.get('created_at') or ''),reverse=True)
    from contextlib import nullcontext
    with st.container(border=True,key='profile_list'):
        head=st.columns(LIST_COLUMNS,vertical_alignment='center')
        for i,(col,title) in enumerate(zip(head,['','Profil','Dönem','Kayıt tarihi','İşlem'])):
            col.markdown(f'<div class="wfm-pl-head{" btn" if i==4 else ""}">{title}</div>',unsafe_allow_html=True)
        # 5'ten fazla profilde ilk 5 satır görünür, kalanlar liste içinde kaydırılır.
        scroll=len(ordered)>VISIBLE_ROWS
        rows_box=st.container(height=ROW_HEIGHT*VISIBLE_ROWS,border=False,key='profile_rows_scroll') if scroll else nullcontext()
        with rows_box:
          for p in ordered:
            name=p['name'];ident=hashlib.sha1(name.encode()).hexdigest()[:12]
            meta=p.get('meta') or {};is_active=name==active
            with st.container(key=f'profile_row_{ident}'+('_active' if is_active else '')):
                pick,info,period,saved,act=st.columns(LIST_COLUMNS,vertical_alignment='center')
                if pick.checkbox('Seç',key='profile_card_'+ident,label_visibility='collapsed'):selected.append(name)
                badge='<span class="wfm-pl-badge">Aktif</span>' if is_active else ''
                info.markdown(f'<div class="wfm-pl-name">{escape(name)}{badge}</div>',unsafe_allow_html=True)
                period.markdown(f'<div class="wfm-pl-meta">{escape(_period_text(meta))}</div>',unsafe_allow_html=True)
                saved.markdown(f'<div class="wfm-pl-meta">{escape(_saved_text(p.get("created_at")))}</div>',unsafe_allow_html=True)
                if act.button('✓ Aktif' if is_active else 'Aktif Yap',key='profile_activate_'+ident,disabled=is_active,use_container_width=True):activate_name=name
    if len(ordered)>VISIBLE_ROWS:st.caption(f'{len(ordered)} profil kayıtlı · ilk {VISIBLE_ROWS} tanesi görünüyor, diğerleri için listeyi aşağı kaydır.')
    if st.button('Seçilenleri Sil',key='sp_btn_delete',disabled=not selected):action='delete'
    if activate_name is not None:selected=[activate_name];action='activate'
    if action:
        try:
            manage_profiles(st.session_state,selected,action)
            st.session_state['profile_notice']='Aktif profil güncellendi.' if action=='activate' else 'Seçilen profiller silindi.'
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))
    if st.session_state.get('profile_notice'):
        st.success(st.session_state.pop('profile_notice'))
    names=[p['name'] for p in profiles]
    pick=selected[0] if len(selected)==1 else active if active in names else names[0]
    sel=next(p for p in profiles if p['name']==pick)
    meta=sel.get('meta',{}) or {};df=sel.get('profile_df')
    if df is None or not isinstance(df,pd.DataFrame) or df.empty:
        st.error('Profil verisi bozuk veya eksik.');return
    st.divider()

    # ----------------------------
    # KPI
    # ----------------------------


    st.markdown("")

    # ----------------------------
    # Görselleştirme alanı (sekme)
    # ----------------------------
    from ortak.gezinme import sections
    sections('nav_ratio_registry',{'Gün Dağılımı':lambda:_render_day_line(df,key_prefix='sp_registry'),
                                  'Isı Haritası':lambda:_render_heatmap(df),'Gün Tabloları':lambda:_render_day_tables(df),'Çağrı Adetleri':lambda:__import__('ortak.dagilim_adetleri',fromlist=['render']).render(df,st.session_state,'profile_counts',expanded=True)})


