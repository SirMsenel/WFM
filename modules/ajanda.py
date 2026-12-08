"""Haftalık shift ajandası ve ortak koçluk kontenjanına atama."""
from datetime import time
from collections import defaultdict
from html import escape
import pandas as pd
import streamlit as st
from ortak.ajanda_servisi import rows,save_week,add_coaching,MANAGEMENT
from ortak.personel import get_people,visible_people
from ortak.cagri_tahmin_servisi import DAY_NAMES
from ortak.takvim_gorunumu import modern_grid,render_calendar
from ortak.ajanda_gorunumu import opportunity_grid,agenda_week_html
from ortak.modern_kartlar import metric_cards

INK='#24485a'
MUTED='#6b808b'


def _section(title,note=None):
    """Sayfa içi bölüm başlığı: tek tip, sade ve yumuşak."""
    sub=f'<div style="font-size:12.5px;color:{MUTED};margin-top:3px">{escape(note)}</div>' if note else ''
    st.markdown(f'<div style="margin:22px 0 10px;padding-left:11px;border-left:4px solid #8cc7cf"><div style="font-size:17px;font-weight:750;color:{INK}">{escape(title)}</div>{sub}</div>',unsafe_allow_html=True)


def _chip(text,color='#5f7f8c'):
    return f'<span style="display:inline-block;padding:4px 10px;margin:2px 6px 2px 0;border-radius:999px;background:{color}14;border:1px solid {color}33;color:{color};font-size:12px;font-weight:600;white-space:nowrap">{escape(text)}</span>'


def _day_label(d):
    return f'{d:%d.%m} {DAY_NAMES[d.weekday()][:3]}'


def _context():
    s=st.session_state
    from ortak.demo_zamani import today as active_today
    today=active_today(s);chosen=st.date_input('Ajanda haftası',today,key='agenda_week',format='DD.MM.YYYY')
    week=pd.Timestamp(chosen)-pd.Timedelta(days=chosen.weekday());end=week+pd.Timedelta(days=6)
    own=rows(s);work=[r for r in own if r['kind']=='Çalışma']
    current=[r for r in own if pd.Timestamp(r['start'])<end+pd.Timedelta(days=1) and pd.Timestamp(r['end'])>week]
    return {'today':today,'week':week,'end':end,'work':work,'current':current}


def _header(ctx):
    week,end,current=ctx['week'],ctx['end'],ctx['current']
    minutes=lambda r:max(0,(min(pd.Timestamp(r['end']),end+pd.Timedelta(days=1))-max(pd.Timestamp(r['start']),week)).total_seconds()/60)
    st.markdown(f'<div style="padding:18px 22px;background:linear-gradient(110deg,#e6f5f5,#f0ebfb);border:1px solid #dbe7ee;border-radius:18px;color:#305568;margin:6px 0 14px"><div style="font-size:12px;font-weight:700;letter-spacing:.06em;color:#4f7b88">HAFTALIK AJANDAM</div><div style="font-size:23px;font-weight:750;margin:6px 0 4px">{week:%d.%m.%Y} → {end:%d.%m.%Y}</div><span style="font-size:13px;color:{MUTED}">Çalışma saatlerin, planlı işlerin ve ekibinle yapacağın görüşmeler.</span></div>',unsafe_allow_html=True)
    metric_cards([('Haftalık çalışma',f"{sum(minutes(r) for r in current if r['kind']=='Çalışma')/60:.2f} saat"),('Planlı koçluk',sum(r['kind']=='Koçluk' for r in current)),('Görüşmelere ayrılan süre',f"{sum(minutes(r) for r in current if r['kind']=='Koçluk'):.0f} dk"),('Koçluğa kapalı plan',sum(r['kind'] not in {'Çalışma','Koçluk'} for r in current))])


# ---------------------------------------------------------------- Takvimim ve Koçluk
def _calendar_page():
    ctx=_context();_header(ctx)
    week,end,current,today=ctx['week'],ctx['end'],ctx['current'],ctx['today']
    _section('Çalışma ve Görüşme Takvimim','Her gün vardiya saatin; altında görüşmelerin ve koçluğa kapattığın planlar.')
    st.markdown(agenda_week_html(current,week),unsafe_allow_html=True)
    from ortak.statu_kartlari import render_agenda_day_timeline
    days=list(pd.date_range(week,end));default=next((d for d in days if d.date()==today),days[0])
    pick=st.segmented_control('Mesai planlayıcıda gösterilecek gün',days,default=default,format_func=_day_label,key=f'agenda_my_timeline_day_{week.date()}') or default
    render_agenda_day_timeline(current,pick)
    _coaching(ctx)


def _requests(ctx):
    s=st.session_state;week,end=ctx['week'],ctx['end']
    from ortak.kocluk_talepleri import pending,decide,can_approve
    requests=[row for row in pending(s) if week.date()<=pd.Timestamp(row['start']).date()<=end.date()]
    if not requests:return
    _section('Personelden Gelen Koçluk Talepleri',f'{len(requests)} talep kararını bekliyor.')
    for request in requests:
        a,b=pd.Timestamp(request['start']),pd.Timestamp(request['end'])
        with st.container(border=True):
            valid,why=can_approve(s,request)
            st.markdown(f'<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap"><b style="font-size:15px;color:{INK}">{escape(request["employee_name"])}</b><span>{_chip(f"{a:%d.%m.%Y} {DAY_NAMES[a.weekday()]}","#5878aa")}{_chip(f"{a:%H:%M}–{b:%H:%M}","#c18e44")}</span></div>',unsafe_allow_html=True)
            if not valid:st.warning(why+' Talebi reddedin ve gerekçeyi personele iletin.')
            reason=st.text_input('Karar gerekçesi',key='agenda_request_note_'+request['id'],placeholder='Ret işleminde zorunludur')
            x,y=st.columns(2)
            if x.button('Onayla',key='agenda_request_yes_'+request['id'],type='primary',disabled=not valid,use_container_width=True):
                try:decide(s,request['id'],True);st.success('Koçluk ajandaya eklendi.');st.rerun()
                except ValueError as exc:st.warning('Onay için önce kendi ajandanda bu saati kapsayan çalışma aralığı olmalı: '+str(exc))
            if y.button('Reddet',key='agenda_request_no_'+request['id'],disabled=not reason.strip(),use_container_width=True):
                try:decide(s,request['id'],False,reason);st.success('Talep reddedildi ve personelin talep durumuna işlendi.');st.rerun()
                except ValueError as exc:st.warning(str(exc))


def _coaching(ctx):
    s=st.session_state;p=s['profile'];week,end,today=ctx['week'],ctx['end'],ctx['today']
    st.markdown('<div style="height:1px;background:#e3ecf1;margin:28px 0 6px"></div>',unsafe_allow_html=True)
    st.markdown(f'<div style="font-size:21px;font-weight:780;color:{INK};margin:14px 0 2px">Ekibim İçin Koçluk Planla</div>',unsafe_allow_html=True)
    people={str(x['employee_id']):x for x in visible_people(p,get_people(s))}
    if not people:st.info('Yetki kapsamında personel yok.');return
    _requests(ctx)
    _section('Görüşülecek Personel')
    left,right=st.columns([1.2,1.8],vertical_alignment='center')
    eid=left.selectbox('Görüşülecek personel',list(people),format_func=lambda i:people[i]['full_name'],key='agenda_coach_person',label_visibility='collapsed');person=people[eid]
    rule=s.get('status_rules',{}).get('groups',{}).get(person['work_type'],{})
    weekly='Haftada birden fazla görüşme: izinli' if rule.get('coaching_multiple_per_week',False) else 'Haftada en fazla bir görüşme'
    right.markdown(_chip(weekly,'#7663ac')+_chip(f"Aylık üst süre: {rule.get('coaching_monthly_minutes',60)} dk",'#168390'),unsafe_allow_html=True)
    from ortak.sabit_demo import history_rows
    personal=[r for r in history_rows(s,week-pd.Timedelta(days=1),end) if str(r['employee_id'])==eid]
    _section('Personelin Vardiyası')
    render_calendar(personal,[person],week,end,key='agenda_person_shifts')
    from ortak.statu_kartlari import render_person_day_timeline
    days=list(pd.date_range(week,end));default=next((d for d in days if d.date()==today),days[0])
    picked=st.segmented_control('Mesai planlayıcıda gösterilecek gün',days,default=default,format_func=_day_label,key=f'agenda_timeline_day_{eid}_{week.date()}') or default
    render_person_day_timeline(s,eid,picked,personal)
    from ortak.kocluk_alanlari import eligible
    openings=[r for r in eligible(s,eid) if week.date()<=pd.Timestamp(r['start']).date()<=end.date()]
    from ortak.statu_kapasite_raporu import capacity_visible
    show_capacity=capacity_visible(p)
    _section('Uygun Koçluk Saatleri','Personelin vardiyası, ajandan ve koçluk sınırlarıyla eşleşen 15 dakikalık saatler.')
    if not openings:
        st.info('Bu hafta personelin vardiyası ve ajandanla eşleşen uygun görüşme saati yok. Haftalık çalışma kaydı ile haftalık/aylık koçluk sınırları da kontrol edilir.');return
    if show_capacity:modern_grid(opportunity_grid(openings,week,person['full_name']),'agenda_opening_shifts')
    groups=defaultdict(list)
    for r in openings:
        if pd.Timestamp(r['end'])-pd.Timestamp(r['start'])==pd.Timedelta(minutes=15):groups[(r['start'],r['end'])].append(r)
    if not groups:st.info('Bu dönem için uygun 15 dakikalık görüşme saati yok.');return
    dates=sorted({pd.Timestamp(a).date() for a,b in groups})
    chosen_day=st.segmented_control('Koçluk günü',dates,default=dates[0],format_func=lambda d:f'{d:%d.%m} {DAY_NAMES[d.weekday()]}',key='agenda_coach_day') or dates[0]
    if chosen_day not in dates:chosen_day=dates[0]
    windows=sorted(k for k in groups if pd.Timestamp(k[0]).date()==chosen_day)
    scope=(eid,str(week.date()),str(chosen_day))
    if s.get('_agenda_choice_scope')!=scope:s['_agenda_choice_scope']=scope;s.pop('agenda_coach_choice',None)
    for offset in range(0,len(windows),6):
        for col,choice in zip(st.columns(6),windows[offset:offset+6]):
            selected=s.get('agenda_coach_choice')==choice;a,b=map(pd.Timestamp,choice)
            tone='#2f8b69' if selected else '#168390'
            with col:
                capacity=f'<div style="font-size:11px;color:{MUTED};margin-top:2px">Açık kontenjan: {sum(int(r.get("remaining_capacity",1)) for r in groups[choice])}</div>' if show_capacity else ''
                st.markdown(f'<div style="border:1px solid {tone}{"88" if selected else "33"};background:{tone}{"18" if selected else "0b"};border-radius:13px;padding:10px 6px 8px;text-align:center;margin-bottom:6px"><div style="font-size:16px;font-weight:780;color:{INK}">{a:%H:%M}</div><div style="font-size:11.5px;color:{MUTED}">→ {b:%H:%M} · {(b-a).total_seconds()/60:.0f} dk</div>{capacity}</div>',unsafe_allow_html=True)
                if st.button('✓ Seçildi' if selected else 'Seç',type='primary' if selected else 'secondary',key='agenda_slot_'+eid+'_'+str(a.value),use_container_width=True):s['agenda_coach_choice']=choice;st.rerun()
    choice=s.get('agenda_coach_choice')
    if choice not in groups or choice not in windows:st.caption('Bir saat seçip onaylayabilirsin.');return
    item=groups[choice][0];a,b=map(pd.Timestamp,choice)
    st.markdown(f'<div style="margin:12px 0 8px;padding:13px 16px;border:1px solid #2f8b6940;border-left:5px solid #2f8b69;background:#2f8b690d;border-radius:13px;color:{INK}"><div style="font-size:12px;font-weight:700;color:#2f8b69;letter-spacing:.04em">SEÇİLEN GÖRÜŞME</div><div style="font-size:15px;margin-top:4px"><b>{escape(person["full_name"])}</b> · {a:%d.%m.%Y} {DAY_NAMES[a.weekday()]} · {a:%H:%M}–{b:%H:%M}</div></div>',unsafe_allow_html=True)
    if st.button('Onayla ve Ajandaya Ekle',key='agenda_assign_coach',type='primary'):
        try:add_coaching(s,eid,a,15,opening_id=item['id']);s.pop('agenda_coach_choice',None);st.success('Görüşme kendi ajandana ve personelin Takip ekranına eklendi.');st.rerun()
        except ValueError as e:st.warning(str(e))


# ---------------------------------------------------------------- Çalışma Saatleri ve Planlar
def _hours_editor(ctx):
    s=st.session_state;week,end,work=ctx['week'],ctx['end'],ctx['work']
    _section('Haftalık Çalışma Saatlerim','Çalıştığın günleri aç, giriş ve çıkış saatlerini gir. Koçluk ve planlı işlerin bu saatlerin içinde kalmalı.')
    st.markdown('<style>[class*="st-key-agenda_work_form"] [data-testid="stMarkdownContainer"]{margin-bottom:0!important}</style>',unsafe_allow_html=True)
    with st.form('agenda_work_form_'+str(week.date()),border=True):
        widths=[1.6,1.1,1.2,1.2]
        for col,label in zip(st.columns(widths),['Gün','Durum','Giriş','Çıkış']):col.markdown(f'<div style="font-size:11.5px;font-weight:700;color:{MUTED};letter-spacing:.05em">{label.upper()}</div>',unsafe_allow_html=True)
        entries=[]
        for day in pd.date_range(week,end):
            old=next((r for r in work if pd.Timestamp(r['start']).date()==day.date()),None)
            c1,c2,c3,c4=st.columns(widths,vertical_alignment='center')
            c1.markdown(f'<div style="padding:4px 0"><b style="color:{INK}">{day:%d.%m.%Y}</b> <span style="color:{"#b06999" if day.weekday()>=5 else MUTED};font-size:13px">{DAY_NAMES[day.weekday()]}</span></div>',unsafe_allow_html=True)
            active=c2.toggle('Çalışıyorum',bool(old),key='agenda_on_'+str(day.date()))
            a=c3.time_input('Giriş',pd.Timestamp(old['start']).time() if old else time(8),step=900,key='agenda_start_'+str(day.date()),label_visibility='collapsed')
            b=c4.time_input('Çıkış',pd.Timestamp(old['end']).time() if old else time(17),step=900,key='agenda_end_'+str(day.date()),label_visibility='collapsed')
            entries.append({'Tarih':day.date(),'Çalışıyor':active,'Başlangıç':a.strftime('%H:%M') if a else None,'Bitiş':b.strftime('%H:%M') if b else None})
        if st.form_submit_button('Haftayı Kaydet',type='primary'):
            try:
                if any(x['Çalışıyor'] and (not x['Başlangıç'] or not x['Bitiş']) for x in entries):raise ValueError('Çalışma günlerinde giriş ve çıkış saatlerini doldurun.')
                save_week(s,week,entries);st.rerun()
            except (ValueError,TypeError) as e:st.warning('Hafta kaydedilemedi: '+str(e))


def _block_planner(ctx):
    s=st.session_state;week,end,work,current=ctx['week'],ctx['end'],ctx['work'],ctx['current']
    from ortak.ajanda_servisi import add_block,remove_block,BLOCK_KIND
    _section('Belirli Bir Aralığı Planla','Toplantı, eğitim gibi işler için çalışma süren içinde bir aralık ayır. Bu aralıkta temsilciler koçluk talep edemez, sen de koçluk atayamazsın.')
    work_days=sorted({pd.Timestamp(r['start']).normalize() for r in work if week<=pd.Timestamp(r['start'])<end+pd.Timedelta(days=1)})
    if not work_days:st.info('Bu hafta ajandanda çalışma günü yok. Önce çalışma saatlerini kaydet.');return
    with st.form('agenda_block_form_'+str(week.date()),border=True):
        x,y,z,w=st.columns([1.3,1,1,2])
        block_day=x.selectbox('Gün',work_days,format_func=lambda d:f'{d:%d.%m} {DAY_NAMES[d.weekday()]}')
        block_start=y.time_input('Başlangıç',time(13),step=900);block_end=z.time_input('Bitiş',time(14),step=900)
        block_title=w.text_input('Plan adı',placeholder='Örn. Ekip toplantısı')
        if st.form_submit_button('Ajandama Ekle',type='primary'):
            try:add_block(s,f'{block_day.date()} {block_start:%H:%M}',f'{block_day.date()} {block_end:%H:%M}',block_title);st.rerun()
            except ValueError as e:st.warning(str(e))
    blocks=sorted((r for r in current if r['kind']==BLOCK_KIND),key=lambda r:r['start'])
    _section('Bu Haftaki Planlarım')
    if not blocks:
        st.markdown(f'<div style="padding:14px 18px;border:1px dashed #c9d7de;border-radius:14px;color:{MUTED};background:#f8fbfc">Bu hafta koçluğa kapattığın bir plan yok.</div>',unsafe_allow_html=True);return
    for r in blocks:
        a,b=pd.Timestamp(r['start']),pd.Timestamp(r['end']);left,right=st.columns([6,1],vertical_alignment='center')
        left.markdown(f'<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 14px;border:1px solid #7d8a9633;border-left:4px solid #7d8a96;background:#7d8a960b;border-radius:12px"><b style="color:{INK}">{escape(r.get("title") or BLOCK_KIND)}</b>{_chip(f"{a:%d.%m.%Y} {DAY_NAMES[a.weekday()]}","#5878aa")}{_chip(f"{a:%H:%M}–{b:%H:%M}","#7d8a96")}<span style="font-size:12px;color:{MUTED}">Koçluk talebine kapalı</span></div>',unsafe_allow_html=True)
        if right.button('Kaldır',key='agenda_block_remove_'+r['id'],use_container_width=True):
            try:remove_block(s,r['id']);st.rerun()
            except ValueError as e:st.warning(str(e))


def _settings_page():
    ctx=_context();_header(ctx)
    _hours_editor(ctx)
    _block_planner(ctx)


def render():
    s=st.session_state;p=s['profile'];st.title('📆 Ajanda')
    if p.get('position') not in MANAGEMENT:st.info('Bu takvim yönetim rolleri içindir.');return
    from ortak.gezinme import sections
    sections('nav_agenda_views',{'Takvimim ve Koçluk':_calendar_page,'Çalışma Saatleri ve Planlar':_settings_page})
