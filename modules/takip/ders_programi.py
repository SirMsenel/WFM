# Takip / Ders Programi — bu ekranın / servisin uygulama kodu.
import streamlit as st
import pandas as pd
from datetime import datetime

# En geç yurt giriş saati seçenekleri: 18:00'den 02:00'ye yarım saatlik adımlar.
DORM_CURFEW_OPTIONS=[f"{(18*60+m)//60%24:02d}:{m%60:02d}" for m in range(0,8*60+1,30)]


# -------------------------------------------------
# STATE
# -------------------------------------------------
def _ensure_state():
    st.session_state.setdefault("acad_schedules", {})
    st.session_state.setdefault("acad_exam_calendar", {})
    st.session_state.setdefault("acad_bayram_requests", {})
    st.session_state.setdefault("trk_requests", [])


# -------------------------------------------------
# PROFILE
# -------------------------------------------------
def _profile():
    return st.session_state.get("profile") or {}


def _username():
    return (_profile().get("username") or "unknown").strip()


def _full_name():
    return (_profile().get("full_name") or _username()).strip()


def _team_lead():
    return (_profile().get("team_lead") or "").strip()


def _work_type():
    return (_profile().get("work_type") or "").strip().lower()


def _now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _make_req_id(prefix: str) -> str:
    return f"{prefix}-{_username()}-{int(datetime.now().timestamp() * 1000)}"


# -------------------------------------------------
# BLANK TABLES
# -------------------------------------------------
def _blank_schedule_df():
    days = ["Saat", "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
    slots = [
        "08:00-10:00",
        "10:00-12:00",
        "12:00-14:00",
        "14:00-16:00",
        "16:00-18:00",
        "18:00-20:00",
    ]
    return pd.DataFrame([[s, "", "", "", "", "", "", ""] for s in slots], columns=days)


def _blank_exam_df():
    return pd.DataFrame(
        [
            {"Tarih": "", "Saat": "", "Bitiş":"", "Ders": "", "Sınav Türü": "", "Not": ""},
        ]
    )


def _blank_bayram_df():
    return pd.DataFrame(
        [
            {"Başlangıç": "", "Bitiş": "", "Talep Türü": "Bayram İzni", "Açıklama": ""},
        ]
    )


# -------------------------------------------------
# REQUEST HELPERS
# -------------------------------------------------
def _cleanup_generated_requests(source, ref_key):
    from ortak.talep_servisi import supersede_generated
    supersede_generated(st.session_state,source,ref_key)


def _push_request(*, req_type, note, start_date, end_date, generated_from, generated_ref,
                  overtime_start=None, overtime_end=None):
    from ortak.talep_servisi import create_request
    from ortak.calisma_alani_deposu import save_keys
    term=generated_ref.split("::",1)[-1]
    source_key={"class_schedule":"acad_schedules","exam":"acad_exam_calendar","bayram":"acad_bayram_requests"}[generated_from]
    data=(st.session_state.get(source_key) or {}).get(_username(),{}).get(term,{})
    rows=pd.DataFrame(data).fillna("").to_dict("records")
    if generated_from=="exam":
        rows=[r for r in rows if str(r.get("Tarih"))==str(start_date)]
    if generated_from=="bayram":
        rows=[r for r in rows if str(r.get("Başlangıç"))==str(start_date)]
    try:
        create_request(st.session_state,{"type":req_type,"note":note,"start_date":start_date,"end_date":end_date,
                       "generated_from":generated_from,"generated_ref":generated_ref,
                       "overtime_start":overtime_start,"overtime_end":overtime_end},
                       {"title":f"{term} · Gönderim anındaki kayıt", "rows":rows})
        save_keys(st.session_state)
        return True
    except (ValueError,TypeError) as exc:
        st.error(f"Bildirim gönderilemedi: {exc}")
        return False


def _sync_dorm_request(dorm, curfew, dorm_hours):
    """Yurt giriş saatini ders/sınav bildirimleri gibi TL onayına gönderir.

    Eski bildirim her kayıtta "Güncellendi" olarak kapanır; yurt sorunu kaldırıldıysa
    yeni talep açılmaz. Döner: yeni talep oluşturulduysa True.
    """
    ref=f"{_username()}::yurt"
    _cleanup_generated_requests("dorm",ref)
    if not dorm or not curfew:
        return False
    from ortak.talep_servisi import create_request
    from ortak.calisma_alani_deposu import save_keys
    note=f"En geç yurt giriş saati {curfew} · Ofis → yurt dönüş süresi {dorm_hours:g} saat"
    try:
        create_request(st.session_state,{"type":"Yurt Giriş Saati","note":note,"start_date":None,"end_date":None,
                       "generated_from":"dorm","generated_ref":ref,"overtime_end":curfew},
                       {"title":"Yurt bilgisi · Gönderim anındaki kayıt",
                        "rows":[{"En geç yurt giriş saati":curfew,"Ofis → yurt (saat)":dorm_hours}]})
        save_keys(st.session_state)
        return True
    except (ValueError,TypeError) as exc:
        st.error(f"Bildirim gönderilemedi: {exc}")
        return False


def _create_schedule_request(term_key, edited):
    ref=f"{_username()}::{term_key}"
    _cleanup_generated_requests("class_schedule",ref)
    day_columns=[c for c in edited if c!="Saat"]
    filled=edited[day_columns].fillna("").astype(str).apply(lambda c:c.str.strip().ne("")).sum().sum()
    if not filled:
        return False
    return _push_request(req_type="Ders Programı",note=f"{term_key} · {filled} ders aralığı bildirildi.",
                         start_date=None,end_date=None,generated_from="class_schedule",generated_ref=ref)


def _create_bayram_requests(year_key, edited):
    rows=[r for r in edited.fillna("").to_dict("records") if str(r.get("Başlangıç","")).strip()]
    for r in rows:
        a,b=pd.to_datetime(r.get("Başlangıç"),errors="coerce"),pd.to_datetime(r.get("Bitiş"),errors="coerce")
        if pd.isna(a) or pd.isna(b) or a>b:
            st.error("Bayram bildirimi için geçerli başlangıç/bitiş tarihi girin.")
            return False
    ref=f"{_username()}::{year_key}"
    _cleanup_generated_requests("bayram",ref)
    success=True
    for r in rows:
        success=_push_request(req_type="Bayram Talebi",note=str(r.get("Açıklama","")).strip(),
                              start_date=str(r['Başlangıç']),end_date=str(r['Bitiş']),
                              generated_from="bayram",generated_ref=ref) and success
    return success and bool(rows)


def _create_exam_requests(year_key, edited):
    rows=[r for r in edited.fillna("").to_dict("records") if any(str(v).strip() for v in r.values())]
    for r in rows:
        if pd.isna(pd.to_datetime(r.get("Tarih"),errors="coerce")):
            st.error("Her sınav için geçerli tarih girin.")
            return False
    ref=f"{_username()}::{year_key}"
    _cleanup_generated_requests("exam",ref)
    success=True
    for r in rows:
        success=_push_request(req_type="Sınav Takvimi",note=f"{r.get('Ders','')} · {r.get('Sınav Türü','')} · {r.get('Not','')}",
                              start_date=str(r['Tarih']),end_date=str(r['Tarih']),generated_from="exam",generated_ref=ref,
                              overtime_start=str(r.get('Saat','')).strip() or None) and success
    return success and bool(rows)


def clean_schedule(edited):
    """Boş satırları at, saatleri 08:00-10:00 biçimine getir; hatalı satırı söyle."""
    from modules.vardiya_plani.vardiya_motoru import minutes
    frame=edited.fillna("").astype(str).apply(lambda c:c.str.strip()).reset_index(drop=True)
    frame=frame.replace({"None":"","nan":""})
    lessons=[c for c in frame if c!="Saat"]
    keep=[]
    for index,row in frame.iterrows():
        filled=any(row[c] for c in lessons)
        if not filled and not row["Saat"]:continue
        try:
            begin,end=(minutes(part) for part in row["Saat"].replace("–","-").replace("—","-").split("-"))
            if end<=begin:raise ValueError
        except ValueError:
            raise ValueError(f"{index+1}. satırda saat aralığını 08:00-10:00 biçiminde gir (bitiş başlangıçtan sonra olmalı).") from None
        frame.at[index,"Saat"]=f"{begin//60:02d}:{begin%60:02d}-{end//60:02d}:{end%60:02d}"
        keep.append(index)
    return frame.loc[keep].sort_values("Saat",kind="stable").reset_index(drop=True)


def _schedule_tab(user,term_key,name,icon,slug):
    st.markdown(f"#### {icon} {name} Dönemi Ders Programı")
    saved=st.session_state["acad_schedules"].get(user,{}).get(term_key)
    df=pd.DataFrame(saved).fillna("").astype(str) if saved else _blank_schedule_df()
    if df.empty:df=_blank_schedule_df()

    from ortak.okul_shiftleri import render_course_grid
    render_course_grid(df,user+'_'+term_key)
    st.caption('Dersleri güncellemek için aşağıdaki giriş alanını kullanabilirsin.')
    revision=f"acad_editor_{slug}_{term_key}_revision"
    with st.expander("Programı Düzenle",expanded=False):
        st.caption('Tablonun son satırına yazarak istediğin kadar ders saati ekleyebilirsin. Satır silmek için solundan seçip çöp kutusuna bas. Saat biçimi: 08:00-10:00')
        edited=st.data_editor(df,use_container_width=True,hide_index=True,num_rows="dynamic",
                              key=f"acad_editor_{slug}_{term_key}_{st.session_state.get(revision,0)}")
    notice=st.session_state.pop(f"acad_notice_{term_key}",None)
    if notice:st.success(notice)

    c1,c2,c3=st.columns(3)
    with c1:
        if st.button(f"💾 {name} Kaydet",use_container_width=True,key=f"save_{slug}_{term_key}"):
            try:cleaned=clean_schedule(edited)
            except ValueError as exc:st.error(str(exc))
            else:
                st.session_state["acad_schedules"].setdefault(user,{})[term_key]=cleaned.to_dict(orient="list")
                if _create_schedule_request(term_key,cleaned):
                    st.session_state[f"acad_notice_{term_key}"]=f"{name} dönemi kaydedildi ve TL onay kuyruğuna gönderildi."
                    st.session_state[revision]=st.session_state.get(revision,0)+1
                    st.rerun()
    with c2:
        if st.button(f"🧹 {name} Temizle",use_container_width=True,key=f"clear_{slug}_{term_key}"):
            st.session_state["acad_schedules"].setdefault(user,{})[term_key]=_blank_schedule_df().to_dict(orient="list")
            _cleanup_generated_requests("class_schedule",f"{_username()}::{term_key}")
            st.session_state[f"acad_notice_{term_key}"]=f"{name} dönemi temizlendi."
            st.session_state[revision]=st.session_state.get(revision,0)+1
            st.rerun()
    with c3:
        st.download_button("⬇️ CSV indir",data=edited.to_csv(index=False).encode("utf-8"),
                           file_name=f"ders_programi_{user}_{term_key}.csv",mime="text/csv",
                           use_container_width=True,key=f"dl_{slug}_{term_key}")


def _transport_form(user):
    transport=st.session_state.setdefault('academic_transport',{}).setdefault(user,{})
    with st.container(border=True):
        a,b=st.columns(2);travel=a.toggle('Ulaşım sorunum var',value=transport.get('travel',False),key='travel_flag');dorm=b.toggle('Yurt sorunum var',value=transport.get('dorm',False),key='travel_dorm_flag')
        # Süreyi personel seçer; kayıt yoksa alan boş gelir, otomatik süre atanmaz.
        saved_travel=float(transport.get('travel_hours') or 0) or None
        saved_to_school=float(transport.get('to_school_hours') or 0) or saved_travel
        travel_hours=a.number_input('Okul → ofis (saat)',.5,6.,saved_travel,.5,key='travel_hours',placeholder='Süre girin') if travel else 0
        to_school_hours=a.number_input('Ofis → okul (saat)',.5,6.,saved_to_school,.5,key='travel_to_school_hours',placeholder='Süre girin',
                                       help='Dersten önce vardiyan varsa, vardiya ders başlangıcından bu süre kadar önce biter.') if travel else 0
        dorm_hours=b.number_input('Ofis → yurt (saat)',0.,6.,float(transport.get('dorm_hours') or 0),.5,key='travel_dorm_hours') if dorm else 0
        dorm_curfew=None
        if dorm:
            saved_curfew=transport.get('dorm_curfew')
            dorm_curfew=b.selectbox('En geç yurt giriş saati',DORM_CURFEW_OPTIONS,index=DORM_CURFEW_OPTIONS.index(saved_curfew) if saved_curfew in DORM_CURFEW_OPTIONS else None,placeholder='Saat seçin',key='travel_dorm_curfew',
                                    help='Vardiyanız, bu saatten ofis–yurt yol süresi kadar önce bitecek şekilde planlanır. 00:00 ve sonrası ertesi güne sayılır.')
        if st.button('Uygunluk Bilgisini Kaydet',key='travel_save'):
            if travel_hours is None or to_school_hours is None or dorm_hours is None:st.warning('Yol sürelerini doldurun.');st.stop()
            if dorm and not dorm_curfew:
                st.warning('En geç yurt giriş saatini seçin.')
                return
            delay=round(travel_hours*60)
            transport.update(travel=travel,dorm=dorm,travel_hours=travel_hours,to_school_hours=to_school_hours,dorm_hours=dorm_hours,dorm_curfew=dorm_curfew)
            for kind in ['class','exam']:transport[kind]={'enabled':travel,'minutes':delay,'available_after':None}
            from ortak.calisma_alani_deposu import save_keys
            save_keys(st.session_state)
            sent=_sync_dorm_request(dorm,dorm_curfew,dorm_hours)  # Hata olursa mesajı kendisi gösterir.
            if sent:st.success(f'Uygunluk bilgisi kaydedildi. En geç yurt giriş saati ({dorm_curfew}) TL onay kuyruğuna gönderildi.')
            elif not dorm:st.success('Ders/sınav öncesi ve sonrası ulaşım payı kaydedildi.' if travel else 'Uygunluk bilgisi kaydedildi. Ulaşım süresi eklenmeyecek.')


def render():
    _ensure_state()

    st.subheader("📚 Ders Programı")
    if (_profile().get("position") or "agent")!="agent":
        from ortak.okul_gorunumu import render_academic_browser
        render_academic_browser(st.session_state);return
    if _work_type() != "akademi":
        st.info("Bu ekran sadece **akademi** personelleri için aktif.")
        return

    user = _username()
    col1, col2 = st.columns([1, 1])
    with col1:
        year = st.selectbox("Yıl", options=[2026, 2027, 2028], index=0, key="acad_year")
    with col2:
        st.write("")
        st.write("")

    tab1, tab2, tab3, tab4, transport_tab = st.tabs([
        "🌱 Bahar",
        "🍂 Güz",
        "🕌 Bayram Talebi",
        "📝 Sınav Takvimi",
        "Yurt ve Ulaşım",
    ])
    with transport_tab:
        _transport_form(user)

    with tab1:
        _schedule_tab(user,f"{year}-Bahar","Bahar","🌱","bahar")
    with tab2:
        _schedule_tab(user,f"{year}-Güz","Güz","🍂","guz")

    # -------------------------
    # BAYRAM TALEBİ
    # -------------------------
    with tab3:
        st.markdown("#### 🕌 Bayram Talebi")
        bayram_key = f"{year}-Bayram"

        saved = st.session_state["acad_bayram_requests"].get(user, {}).get(bayram_key)
        if saved:
            df = pd.DataFrame(saved)
        else:
            df = _blank_bayram_df()

        from ortak.okul_shiftleri import render_course_grid
        render_course_grid(df,user+'_'+bayram_key)
        st.caption('Dersleri güncellemek için aşağıdaki giriş alanını kullanabilirsin.')
        with st.expander("Programı Düzenle",expanded=False):edited = st.data_editor(
            df,
            use_container_width=True,
            hide_index=True,
            num_rows="dynamic",
            key=f"acad_bayram_editor_{bayram_key}",
        )

        c1, c2, c3 = st.columns(3)
        with c1:
            if st.button("💾 Bayram Talebi Kaydet", use_container_width=True, key=f"save_bayram_{bayram_key}"):
                st.session_state["acad_bayram_requests"].setdefault(user, {})
                st.session_state["acad_bayram_requests"][user][bayram_key] = edited.to_dict(orient="list")

                if _create_bayram_requests(bayram_key, edited):
                    st.success("Bayram talebi kaydedildi ve TL onay kuyruğuna gönderildi.")
        with c2:
            if st.button("🧹 Bayram Talebi Temizle", use_container_width=True, key=f"clear_bayram_{bayram_key}"):
                st.session_state["acad_bayram_requests"].setdefault(user, {})
                st.session_state["acad_bayram_requests"][user][bayram_key] = _blank_bayram_df().to_dict(orient="list")

                _cleanup_generated_requests("bayram", f"{_username()}::{bayram_key}")

                st.success("Bayram talebi temizlendi.")
                st.rerun()
        with c3:
            st.download_button(
                "⬇️ CSV indir",
                data=edited.to_csv(index=False).encode("utf-8"),
                file_name=f"bayram_talebi_{user}_{bayram_key}.csv",
                mime="text/csv",
                use_container_width=True,
                key=f"dl_bayram_{bayram_key}",
            )

    # -------------------------
    # SINAV TAKVİMİ
    # -------------------------
    with tab4:
        st.markdown("#### 📝 Sınav Takvimi")
        exam_key = f"{year}-Sinav"

        saved = st.session_state["acad_exam_calendar"].get(user, {}).get(exam_key)
        if saved:
            df = pd.DataFrame(saved)
        else:
            df = _blank_exam_df()

        if "Bitiş" not in df:df["Bitiş"]=""
        from ortak.okul_shiftleri import render_course_grid
        render_course_grid(df,user+'_'+exam_key)
        st.caption('Dersleri güncellemek için aşağıdaki giriş alanını kullanabilirsin.')
        with st.expander("Programı Düzenle",expanded=False):edited = st.data_editor(
            df,
            use_container_width=True,
            hide_index=True,
            num_rows="dynamic",
            key=f"acad_exam_editor_{exam_key}",
        )

        c1, c2, c3 = st.columns(3)
        with c1:
            if st.button("💾 Sınav Takvimi Kaydet", use_container_width=True, key=f"save_exam_{exam_key}"):
                st.session_state["acad_exam_calendar"].setdefault(user, {})
                st.session_state["acad_exam_calendar"][user][exam_key] = edited.to_dict(orient="list")

                if _create_exam_requests(exam_key, edited):
                    st.success("Sınav takvimi kaydedildi ve TL onay kuyruğuna gönderildi.")
        with c2:
            if st.button("🧹 Sınav Takvimi Temizle", use_container_width=True, key=f"clear_exam_{exam_key}"):
                st.session_state["acad_exam_calendar"].setdefault(user, {})
                st.session_state["acad_exam_calendar"][user][exam_key] = _blank_exam_df().to_dict(orient="list")

                _cleanup_generated_requests("exam", f"{_username()}::{exam_key}")

                st.success("Sınav takvimi temizlendi.")
                st.rerun()
        with c3:
            st.download_button(
                "⬇️ CSV indir",
                data=edited.to_csv(index=False).encode("utf-8"),
                file_name=f"sinav_takvimi_{user}_{exam_key}.csv",
                mime="text/csv",
                use_container_width=True,
                key=f"dl_exam_{exam_key}",
            )