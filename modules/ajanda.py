"""Haftalık shift ajandası ve ortak koçluk kontenjanına atama."""
from datetime import time
from collections import defaultdict
from html import escape
import pandas as pd
import streamlit as st
from ortak.ajanda_servisi import rows,save_week,add_coaching,coaching_possible,MANAGEMENT
from ortak.personel import get_people,visible_people
from ortak.cagri_tahmin_servisi import DAY_NAMES
from ortak.takvim_gorunumu import modern_grid,render_calendar
from ortak.ajanda_gorunumu import opportunity_grid,agenda_week_html
from ortak.modern_kartlar import metric_cards

INK='#24485a'
MUTED='#6b808b'


def _section(title,note=None):
    """Sayfa içi bölüm başlığı: tüm ekranlardaki ortak başlık stili."""
    from ortak.tema import section_title
    section_title(title,note)


def _chip(text,color='#5f7f8c'):
    return f'<span style="display:inline-block;padding:4px 10px;margin:2px 6px 2px 0;border-radius:999px;background:{color}14;border:1px solid {color}33;color:{color};font-size:var(--wfm-fs-sm);font-weight:600;white-space:nowrap;max-width:calc(100% - 6px);overflow:hidden;text-overflow:ellipsis;vertical-align:middle">{escape(text)}</span>'


def _day_label(d):
    return f'{d:%d.%m} {DAY_NAMES[d.weekday()][:3]}'


def _context():
    s=st.session_state
    from ortak.demo_zamani import today as active_today
    today=active_today(s);chosen=st.date_input('Ajanda haftası',today,key='agenda_week',format='DD.MM.YYYY')
    week=pd.Timestamp(chosen)-pd.Timedelta(days=chosen.weekday());end=week+pd.Timedelta(days=6)
    own=rows(s);work=[r for r in own if r['kind']=='Çalışma']
    current=[r for r in own if pd.Timestamp(r['start'])<end+pd.Timedelta(days=1) and pd.Timestamp(r['end'])>week]
    _week_cards(week,end)
    return {'today':today,'week':week,'end':end,'work':work,'current':current}



def _week_cards(week,end):
    """Ajanda haftasının altında yatay iki kart: hafta başı ve hafta sonu."""
    def card(label,day,color):
        return (f'<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;padding:10px 16px;border-radius:12px;background:#fff;border:1px solid #dbe7ee;border-left:4px solid {color}">'
                f'<span style="font-size:var(--wfm-fs-xs);font-weight:700;letter-spacing:.05em;color:{MUTED}">{label}</span>'
                f'<span style="font-size:var(--wfm-fs-lg);font-weight:750;color:{INK}">{day:%d.%m.%Y} <span style="font-size:var(--wfm-fs-sm);font-weight:500;color:{MUTED}">· {DAY_NAMES[day.weekday()]}</span></span></div>')
    st.markdown('<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:-4px 0 12px">'+card('HAFTA BAŞI',week,'#0b87a0')+card('HAFTA SONU',end,'#8a55d4')+'</div>',unsafe_allow_html=True)


def _header(ctx):
    week,end,current=ctx['week'],ctx['end'],ctx['current']
    minutes=lambda r:max(0,(min(pd.Timestamp(r['end']),end+pd.Timedelta(days=1))-max(pd.Timestamp(r['start']),week)).total_seconds()/60)
    st.markdown(f'<div style="padding:18px 22px;background:linear-gradient(110deg,#e6f5f5,#f0ebfb);border:1px solid #dbe7ee;border-radius:18px;color:#305568;margin:6px 0 14px"><div style="font-size:var(--wfm-fs-sm);font-weight:700;letter-spacing:.06em;color:#4f7b88">HAFTALIK AJANDAM</div><div style="font-size:var(--wfm-fs-2xl);font-weight:750;margin:6px 0 4px">{week:%d.%m.%Y} → {end:%d.%m.%Y}</div><span style="font-size:var(--wfm-fs-md);color:{MUTED}">Çalışma saatlerin, planlı işlerin ve ekibinle yapacağın görüşmeler.</span></div>',unsafe_allow_html=True)
    metric_cards([('Haftalık çalışma',f"{sum(minutes(r) for r in current if r['kind']=='Çalışma')/60:.2f} saat"),('Planlı koçluk',sum(r['kind']=='Koçluk' for r in current)),('Görüşmelere ayrılan süre',f"{sum(minutes(r) for r in current if r['kind']=='Koçluk'):.0f} dk"),('Koçluğa kapalı plan',sum(r['kind'] not in {'Çalışma','Koçluk'} for r in current))])


def _team(s,profile):
    """Yöneticinin/takım liderinin altında çalışan personel; yönetici kendi adıyla eşleşen ekibi görür."""
    people=visible_people(profile,get_people(s))
    if profile.get('position')=='tl':
        own=[x for x in people if str(x.get('team_lead','')).casefold()==str(profile.get('full_name','')).casefold()]
        if own:people=own
    if profile.get('position') in {'manager','assistant_manager'}:
        own=[x for x in people if str(x.get('access_manager',x.get('manager',''))).casefold()==str(profile.get('full_name','')).casefold()]
        if own:people=own
    return people


def _bars(title,counts,colors,ordered=False):
    total=sum(counts.values()) or 1;rows=''
    for i,(label,count) in enumerate(counts.items() if ordered else sorted(counts.items(),key=lambda x:-x[1])):
        color=colors[i%len(colors)];share=100*count/total
        rows+=(f'<div style="margin-top:9px"><div style="display:flex;justify-content:space-between;font-size:var(--wfm-fs-sm);color:{INK}"><span>{escape(label)}</span><span><b>{count}</b> <span style="color:{MUTED}">· %{share:.0f}</span></span></div>'
               f'<div style="height:7px;border-radius:99px;background:#eef3f6;margin-top:4px;overflow:hidden"><div style="width:{share:.1f}%;height:100%;border-radius:99px;background:{color}"></div></div></div>')
    return f'<div style="padding:13px 15px;border:1px solid #e3ebef;border-radius:14px;background:#fff"><div style="font-size:var(--wfm-fs-sm);font-weight:700;color:{MUTED};letter-spacing:.03em">{escape(title)}</div>{rows}</div>'


def _team_box(ctx):
    """Ekibim kutusu: personel sayısı, dil/çalışma biçimi/kıdem dağılımı ve haftanın kısa özeti."""
    s=st.session_state;p=s['profile'];week,end,current,today=ctx['week'],ctx['end'],ctx['current'],pd.Timestamp(ctx['today'])
    from ortak.personel import WORK_LABELS,LANG_LABELS
    team=_team(s,p);ids={str(x['employee_id']) for x in team}
    starts=[pd.to_datetime(x.get('employment_start'),errors='coerce') for x in team];months=[(today-d).days/30.44 for d in starts if not pd.isna(d) and d<=today]
    average=sum(months)/len(months) if months else None
    tenure='—' if average is None else (f'{int(average//12)} yıl {int(average%12)} ay' if average>=12 else f'{average:.0f} ay')
    bands={'0–6 ay':0,'6–12 ay':0,'1–2 yıl':0,'2 yıl +':0}
    for m in months:bands['0–6 ay' if m<6 else '6–12 ay' if m<12 else '1–2 yıl' if m<24 else '2 yıl +']+=1
    from ortak.sabit_demo import history_rows
    from modules.vardiya_plani.vardiya_motoru import bounds
    working=len({str(r['employee_id']) for r in history_rows(s,week,end) if str(r['employee_id']) in ids and bounds(r)})
    coaching=sum(r['kind']=='Koçluk' for r in current)
    from ortak.kocluk_talepleri import pending
    waiting=sum(week.date()<=pd.Timestamp(r['start']).date()<=end.date() for r in pending(s))
    tiles=[('Ekibimdeki personel',str(len(team)),'#0b87a0'),('Ortalama kıdem',tenure,'#8a55d4'),('Bu hafta vardiyası olan',f'{working} kişi','#5a9a1e'),('Bu hafta koçluk',f'{coaching} planlı · {waiting} talep','#c18e44')]
    tile_html=''.join(f'<div style="padding:12px 14px;border-radius:14px;background:#fff;border:1px solid #e3ebef;border-top:3px solid {color}"><div style="font-size:var(--wfm-fs-sm);color:{MUTED}">{escape(label)}</div><div style="font-size:var(--wfm-fs-2xl);font-weight:780;color:{INK};margin-top:4px">{escape(value)}</div></div>' for label,value,color in tiles)
    palette=['#0b87a0','#8a55d4','#5a9a1e','#c18e44']
    lang={};work={}
    for x in team:
        lang[LANG_LABELS.get(x.get('language') or 'tr',x.get('language'))]=lang.get(LANG_LABELS.get(x.get('language') or 'tr',x.get('language')),0)+1
        work[WORK_LABELS.get(x.get('work_type'),x.get('work_type') or '—')]=work.get(WORK_LABELS.get(x.get('work_type'),x.get('work_type') or '—'),0)+1
    charts=_bars('DİL',lang,palette)+_bars('ÇALIŞMA BİÇİMİ',work,palette)+_bars('KIDEM',{k:v for k,v in bands.items() if v},palette,ordered=True)
    st.markdown(f'''<div style="padding:16px 18px;border:1px solid #dbe7ee;border-radius:18px;background:linear-gradient(120deg,#f2f9fa,#f6f3fc);margin:6px 0 14px">
<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap"><div><div style="font-size:var(--wfm-fs-xl);font-weight:780;color:{INK}">Ekibim</div><div style="font-size:var(--wfm-fs-sm);color:{MUTED};margin-top:2px">Altında çalışan personelin dağılımı ve bu haftanın kısa özeti</div></div>
</div>
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin-top:14px">{tile_html}</div>
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin-top:10px">{charts}</div></div>''',unsafe_allow_html=True)


# ---------------------------------------------------------------- Takvimim ve Koçluk
def _calendar_page():
    ctx=_context();_team_box(ctx)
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
            st.markdown(f'<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap"><b style="font-size:var(--wfm-fs-lg);color:{INK}">{escape(request["employee_name"])}</b><span>{_chip(f"{a:%d.%m.%Y} {DAY_NAMES[a.weekday()]}","#5878aa")}{_chip(f"{a:%H:%M}–{b:%H:%M}","#c18e44")}</span></div>',unsafe_allow_html=True)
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
    _section('Ekibim İçin Koçluk Planla')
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
    capacity={k:sum(int(r.get('remaining_capacity',1)) for r in v) for k,v in groups.items()}
    # Onayda reddedilecek saatleri (hat kapasitesi, haftalık/aylık sınır, kontenjan) hiç gösterme.
    for key in list(groups):
        groups[key]=[r for r in groups[key] if coaching_possible(s,eid,r['start'],15,opening_id=r['id'])][:1]
        if not groups[key]:del groups[key]
    if not groups:st.info('Bu hafta onaylanabilecek uygun görüşme saati yok. Hat kapasitesi, planlamanın açtığı kontenjan ve personelin haftalık/aylık koçluk sınırı birlikte kontrol edilir.');return
    dates=sorted({pd.Timestamp(a).date() for a,b in groups})
    chosen_day=st.segmented_control('Koçluk günü',dates,default=dates[0],format_func=lambda d:f'{d:%d.%m} {DAY_NAMES[d.weekday()]}',key='agenda_coach_day') or dates[0]
    if chosen_day not in dates:chosen_day=dates[0]
    windows=sorted(k for k in groups if pd.Timestamp(k[0]).date()==chosen_day)
    scope=(eid,str(week.date()),str(chosen_day))
    if s.get('_agenda_choice_scope')!=scope:s['_agenda_choice_scope']=scope;s.pop('agenda_coach_choice',None)
    from ortak.secim_kartlari import option_cards
    cards=[]
    for choice in windows:
        a,b=map(pd.Timestamp,choice)
        cards.append({'id':f'{a.value}_{b.value}','title':f'{a:%H:%M} – {b:%H:%M}','minutes':(b-a).total_seconds()/60,
                      'note':f'Açık kontenjan: {capacity[choice]}' if show_capacity else None,'choice':choice})
    current=s.get('agenda_coach_choice');current_id=f'{pd.Timestamp(current[0]).value}_{pd.Timestamp(current[1]).value}' if current else None
    clicked=option_cards(cards,'agenda_'+eid,current_id,per_row=6)
    if clicked:s['agenda_coach_choice']=next(c['choice'] for c in cards if c['id']==clicked);st.rerun()
    choice=s.get('agenda_coach_choice')
    if choice not in groups or choice not in windows:st.caption('Bir saat seçip onaylayabilirsin.');return
    item=groups[choice][0];a,b=map(pd.Timestamp,choice)
    st.markdown(f'<div style="margin:12px 0 8px;padding:13px 16px;border:1px solid #2f8b6940;border-left:5px solid #2f8b69;background:#2f8b690d;border-radius:13px;color:{INK}"><div style="font-size:var(--wfm-fs-sm);font-weight:700;color:#2f8b69;letter-spacing:.04em">SEÇİLEN GÖRÜŞME</div><div style="font-size:var(--wfm-fs-lg);margin-top:4px"><b>{escape(person["full_name"])}</b> · {a:%d.%m.%Y} {DAY_NAMES[a.weekday()]} · {a:%H:%M}–{b:%H:%M}</div></div>',unsafe_allow_html=True)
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
        for col,label in zip(st.columns(widths),['Gün','Durum','Giriş','Çıkış']):col.markdown(f'<div style="font-size:var(--wfm-fs-xs);font-weight:700;color:{MUTED};letter-spacing:.05em">{label.upper()}</div>',unsafe_allow_html=True)
        entries=[]
        for day in pd.date_range(week,end):
            old=next((r for r in work if pd.Timestamp(r['start']).date()==day.date()),None)
            c1,c2,c3,c4=st.columns(widths,vertical_alignment='center')
            c1.markdown(f'<div style="padding:4px 0"><b style="color:{INK}">{day:%d.%m.%Y}</b> <span style="color:{"#b06999" if day.weekday()>=5 else MUTED};font-size:var(--wfm-fs-md)">{DAY_NAMES[day.weekday()]}</span></div>',unsafe_allow_html=True)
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
        left.markdown(f'<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 14px;border:1px solid #7d8a9633;border-left:4px solid #7d8a96;background:#7d8a960b;border-radius:12px"><b style="color:{INK}">{escape(r.get("title") or BLOCK_KIND)}</b>{_chip(f"{a:%d.%m.%Y} {DAY_NAMES[a.weekday()]}","#5878aa")}{_chip(f"{a:%H:%M}–{b:%H:%M}","#7d8a96")}<span style="font-size:var(--wfm-fs-sm);color:{MUTED}">Koçluk talebine kapalı</span></div>',unsafe_allow_html=True)
        if right.button('Kaldır',key='agenda_block_remove_'+r['id'],use_container_width=True):
            try:remove_block(s,r['id']);st.rerun()
            except ValueError as e:st.warning(str(e))


def _settings_page():
    ctx=_context();_header(ctx)
    _hours_editor(ctx)
    _block_planner(ctx)


OFF_LABELS={'OFF':'OFF','YILLIK_IZIN':'Yıllık izin','RAPOR':'Rapor','MAZERET_IZNI':'Mazeret izni','UCRETSIZ_IZIN':'Ücretsiz izin','EVLILIK_IZNI':'Evlilik izni','DOGUM_IZNI':'Doğum izni','TASINMA_IZNI':'Taşınma izni','SINAV':'Sınav','DERS':'Ders','BAYRAM':'Bayram'}
LANG_COLORS={'tr':'#0b87a0','en':'#8a55d4','ar':'#c18e44'}


def _team_shifts_html(team,shifts,week):
    """Ekibin haftalık vardiyası; dil yalnızca renkle ayrılır (satır şeridi ve vardiya hapı)."""
    from ortak.personel import LANG_LABELS
    from modules.vardiya_plani.vardiya_motoru import bounds
    days=list(pd.date_range(week,periods=7));by={(str(r['employee_id']),str(r['date'])[:10]):r for r in shifts}
    team=sorted(team,key=lambda x:(list(LANG_COLORS).index(x.get('language') or 'tr') if (x.get('language') or 'tr') in LANG_COLORS else 9,x['full_name']))
    head=''.join(f'<th>{d:%d.%m}<br><span>{DAY_NAMES[d.weekday()]}</span></th>' for d in days)
    body=[]
    for person in team:
        lang=person.get('language') or 'tr';color=LANG_COLORS.get(lang,'#5a9a1e');cells=[]
        for d in days:
            r=by.get((str(person['employee_id']),str(d.date())))
            span=bounds(r) if r else None
            if span:
                night=span[0].hour>=20 or span[0].hour<5
                cells.append(f'<td><span class="ts-pill" style="background:{color}14;border-color:{color}40;color:{color}">{"🌙 " if night else ""}{span[0]:%H:%M}–{span[1]:%H:%M}</span></td>')
            else:
                code=(r or {}).get('shift_code');label=OFF_LABELS.get(code,str(code).replace('_',' ').title()) if code else '—'
                cells.append(f'<td><span class="ts-off">{escape(str(label))}</span></td>')
        body.append(f'<tr><td class="ts-name" style="box-shadow:inset 4px 0 0 {color}"><b>{escape(person["full_name"])}</b><span>{escape(LANG_LABELS.get(lang,lang))}</span></td>{"".join(cells)}</tr>')
    legend=''.join(f'<span class="ts-leg"><i style="background:{c}"></i>{escape(LANG_LABELS.get(k,k))}</span>' for k,c in LANG_COLORS.items() if any((x.get('language') or 'tr')==k for x in team))
    css=('<style>.ts-wrap{border:1px solid #dae5ee;border-radius:16px;overflow:auto;max-height:640px;box-shadow:0 5px 20px #173e5008}'
         '.ts-table{border-collapse:separate;border-spacing:0;width:100%;font-size:var(--wfm-fs-sm)}'
         '.ts-table th{background:#edf5f8;color:#254c61;padding:10px 8px;position:sticky;top:0;z-index:2;font-weight:700;border-bottom:1px solid #dce7ed;text-align:center}'
         '.ts-table th span{font-weight:500;color:#6b808b;font-size:var(--wfm-fs-xs)}'
         '.ts-table td{padding:7px 8px;border-bottom:1px solid #eff3f7;text-align:center;white-space:nowrap}'
         '.ts-table th:first-child,.ts-name{position:sticky;left:0;text-align:left!important;background:#f8fbfd;min-width:170px;z-index:1}'
         '.ts-table th:first-child{z-index:3}.ts-name b{display:block;color:#24465a;font-weight:650}.ts-name span{font-size:var(--wfm-fs-xs);color:#6b808b}'
         '.ts-pill{display:inline-block;min-width:92px;padding:6px 9px;border:1px solid;border-radius:9px;font-weight:650}'
         '.ts-off{display:inline-block;min-width:92px;padding:6px 9px;border-radius:9px;background:#f1f4f7;color:#8a9aa4;font-weight:600}'
         '.ts-legend{display:flex;gap:16px;margin:0 0 10px;font-size:var(--wfm-fs-sm);color:#4b6573}.ts-leg i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;vertical-align:-1px}</style>')
    return css+f'<div class="ts-legend">{legend}</div><div class="ts-wrap"><table class="ts-table"><thead><tr><th>Personel</th>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def _team_page():
    s=st.session_state;ctx=_context();week,end=ctx['week'],ctx['end']
    team=_team(s,s['profile'])
    _section('Personelimin Haftalık Vardiyası',f'{week:%d.%m.%Y} – {end:%d.%m.%Y} · {len(team)} personel · renkler dili gösterir')
    if not team:st.info('Yetki kapsamında personel yok.');return
    from ortak.sabit_demo import history_rows
    ids={str(x['employee_id']) for x in team}
    shifts=[r for r in history_rows(s,week,end) if str(r['employee_id']) in ids]
    st.markdown(_team_shifts_html(team,shifts,week),unsafe_allow_html=True)


def render():
    s=st.session_state;p=s['profile'];st.title('📆 Ajanda')
    if p.get('position') not in MANAGEMENT:st.info('Bu takvim yönetim rolleri içindir.');return
    from ortak.gezinme import sections
    sections('nav_agenda_views',{'Takvimim ve Koçluk':_calendar_page,'Personelim':_team_page,'Çalışma Saatleri ve Planlar':_settings_page})
