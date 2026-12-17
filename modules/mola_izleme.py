"""İzleme — kişisel vardiya, planlı statüler ve kapasiteye göre mola talebi."""
from datetime import datetime,date,time
from html import escape
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st
from ortak.mola_servisi import records
from ortak.personel_karti import pick_person,render_person
from ortak.sabit_demo import history_rows
from ortak.takvim_gorunumu import render_calendar


def render_today():
    s=st.session_state;profile=s['profile'];person=pick_person(s,profile,'break_monitor')
    if not person:return
    render_person(person)
    from ortak.demo_zamani import today as active_today
    from ortak.cagri_tahmin_servisi import DAY_NAMES
    today=active_today(s);eid=str(person['employee_id'])
    # Streamlit metin bloğunun negatif alt boşluğu kartların altını sıkıştırıyordu.
    st.markdown('<style>[class*="st-key-monitor_panel_"]{padding:16px 18px 18px!important}[class*="st-key-monitor_panel_"] [data-testid="stMarkdownContainer"]{margin-bottom:0!important}</style>',unsafe_allow_html=True)
    # Gün seçimi, gün başlığı, vardiya özeti ve mesai planlayıcı tek panelde.
    with st.container(border=True,key='monitor_panel_0'):
        head,pick=st.columns([3.4,1],vertical_alignment='bottom')
        day=pick.date_input('İzlenecek gün',value=today,key='monitor_status_day',format='DD.MM.YYYY')
        tone='#0b87a0' if day==today else '#8a55d4'
        head.markdown(f'<div><div><span style="display:inline-block;font-size:11px;font-weight:750;letter-spacing:.06em;color:{tone};background:{tone}14;border:1px solid {tone}33;border-radius:999px;padding:2px 10px">{"BUGÜN" if day==today else "SEÇİLİ GÜN"}</span></div>'
                      f'<div style="display:inline-block;margin-top:8px;padding:7px 14px;border-radius:11px;background:#fff;border:1px solid #dbe7ee;border-left:4px solid {tone};font-size:19px;font-weight:780;color:#24485a">{day:%d.%m.%Y} <span style="font-weight:500;color:#6b808b">· {DAY_NAMES[day.weekday()]}</span></div></div>',unsafe_allow_html=True)
        rows=[r for r in history_rows(s,day,day) if str(r['employee_id'])==eid]
        reserved=[r for r in records(s,start=day,end=day) if str(r['employee_id'])==eid and pd.Timestamp(r['start']).date()==day and r['status']!='İptal']
        st.markdown(_shift_summary_html(rows[0] if rows else None,reserved),unsafe_allow_html=True)
        from ortak.statu_kartlari import render_person_day_timeline,status_chips_html
        render_person_day_timeline(s,eid,day,rows)
        # Planlanan statüler ayrı başlık olmadan mesai planlayıcının hemen altında.
        if reserved:st.markdown('<div style="margin-top:10px"></div>'+status_chips_html(reserved),unsafe_allow_html=True)
    from ortak.kocluk_talepleri import requests as coaching_requests
    coaching=[r for r in coaching_requests(s) if str(r['employee_id'])==eid]
    if profile.get('position')=='agent':
        with st.container(border=True,key='monitor_panel_3'):
            _panel_header('Talep ilet','Sistemin bugün için bulduğu uygun seçenekler. Bir kart seç, gerekçeni yaz ve gönder.')
            _request_options(s,person,eid,day,rows,reserved)
    if s.get('monitor_request_notice'):st.success(s.pop('monitor_request_notice'))
    with st.container(border=True,key='monitor_panel_2'):
        _panel_header('Taleplerim','Koçluk ve yemek/mola değişim taleplerin')
        _my_requests(s,coaching,person)
    st.caption('Yemek ve mola saatleri otomatik planlanır; koçluk talebi takım lideri onayından sonra iki ajandaya da işlenir.')


STATUS_TONES={'Yemek':'#258f94','Mola':'#7c69b0','Koçluk':'#c18e44'}


def _swap_options(s,reserved,kind,people):
    """Kişinin bu türdeki her statüsü için kurallara uyan karşı statüleri seçim kartına çevirir."""
    from ortak.statu_degisimleri import candidates
    output=[]
    for own in sorted((r for r in reserved if r['kind']==kind and r.get('status')=='Planlı'),key=lambda r:r['start']):
        # Aynı saatteki bir statüyle değişim hiçbir şeyi değiştirmez; listelenmez.
        for other in sorted((r for r in candidates(s,own['id']) if r['kind']==kind and r['start']!=own['start']),key=lambda r:r['start']):
            a,b=pd.Timestamp(other['start']),pd.Timestamp(other['end'])
            name=people.get(str(other['employee_id']),{}).get('full_name','')
            output.append({'id':f"swap|{own['id']}|{other['id']}",'title':f'{a:%H:%M} – {b:%H:%M}','minutes':(b-a).total_seconds()/60,
                           'note':f"Şu an {pd.Timestamp(own['start']):%H:%M} · {name}",'color':STATUS_TONES[kind],'own':own,'other':other,'peer':name})
    return output


def _request_options(s,person,eid,day,rows,reserved):
    from ortak.kocluk_talepleri import eligible_slots,submit as submit_coaching
    from ortak.statu_degisimleri import submit as submit_swap
    from ortak.statu_haklari import entitlements
    from ortak.personel import get_people
    from ortak.secim_kartlari import option_cards
    people={str(p['employee_id']):p for p in get_people(s)}
    shift=next((r for r in rows if str(r['employee_id'])==eid),None)
    # Kural setine göre yemek hakkı olmayan personele yemek bölümü gösterilmez.
    meal_right=entitlements(s,shift,person).get('Yemek',0) if shift else 0
    sections=[]
    if meal_right>0:sections.append(('Uygun yemek saatleri','Yemeğini bir ekip arkadaşınla değiş',_swap_options(s,reserved,'Yemek',people)))
    sections.append(('Uygun mola saatleri','Molanı bir ekip arkadaşınla değiş',_swap_options(s,reserved,'Mola',people)))
    coaching=[]
    for opening in eligible_slots(s,eid,day)[:12]:
        a,b=pd.Timestamp(opening['start']),pd.Timestamp(opening['end'])
        coaching.append({'id':'coach|'+opening['id'],'title':f'{a:%H:%M} – {b:%H:%M}','minutes':(b-a).total_seconds()/60,'color':STATUS_TONES['Koçluk'],'opening':opening['id']})
    sections.append(('Uygun koçluk saatleri','Takım liderinden görüşme iste',coaching))
    pick=s.get('monitor_request_pick');everything={item['id']:item for _,_,items in sections for item in items}
    if pick not in everything:pick=None
    from ortak.secim_kartlari import CSS
    st.markdown(CSS,unsafe_allow_html=True)
    for col,(title,note,items) in zip(st.columns(len(sections),gap='medium'),sections):
        with col:
            st.markdown(f'<div style="font-size:13.5px;font-weight:750;color:#24485a">{escape(title)}</div><div style="font-size:12px;color:#6b808b;margin-bottom:6px">{escape(note)}</div>',unsafe_allow_html=True)
            if not items:
                st.markdown('<div style="padding:10px 12px;border:1px dashed #d3dfe5;border-radius:12px;color:#6b808b;font-size:12.5px">Bugün uygun seçenek yok.</div>',unsafe_allow_html=True);continue
            clicked=option_cards(items[:24],'monitor_'+title,pick,per_row=2,visible_rows=2,css=False)
            if clicked:s['monitor_request_pick']=clicked;st.rerun()
    if not pick:return
    item=everything[pick]
    if pick.startswith('coach|'):
        summary=f"Koçluk · {item['title']}"
    else:
        summary=f"{item['own']['kind']} · {pd.Timestamp(item['own']['start']):%H:%M} → {item['title']} · {item['peer']} ile değişim"
    st.markdown(f'<div style="margin:12px 0 6px;padding:10px 14px;border-radius:12px;background:#eef8f3;border:1px solid #2f8b6940;color:#24485a;font-size:13.5px"><b style="color:#2f8b69">Seçilen:</b> {escape(summary)}</div>',unsafe_allow_html=True)
    reason_col,send_col=st.columns([3,1],vertical_alignment='bottom')
    reason=reason_col.text_input('Gerekçe',key='monitor_request_reason',placeholder='Değişim için gerekçe zorunlu' if pick.startswith('swap|') else 'İsteğe bağlı not')
    if send_col.button('Talebi Gönder',key='monitor_request_send',type='primary',use_container_width=True):
        try:
            if pick.startswith('coach|'):submit_coaching(s,item['opening']);message='Koçluk talebi takım liderinin onayına gönderildi.'
            else:submit_swap(s,item['own']['id'],item['other']['id'],reason);message='Değişim karşı personelin onayına gönderildi.'
            s.pop('monitor_request_pick',None);s['monitor_request_notice']=message;st.rerun()
        except ValueError as exc:st.warning(str(exc))


def _shift_summary_html(row,reserved):
    """Günün vardiyası: saat aralığı, süre, vardiya türü ve planlı statü toplamı yan yana küçük kutularda."""
    from modules.vardiya_plani.vardiya_motoru import bounds
    from ortak.planlama import SHIFT_LABELS
    span=bounds(row) if row else None
    def tile(label,value,color):
        return (f'<div style="padding:10px 14px;border-radius:12px;background:#f9fbfd;border:1px solid #e3ebef;border-left:4px solid {color}">'
                f'<div style="font-size:11.5px;color:#6b808b">{escape(label)}</div><div style="font-size:16px;font-weight:750;color:#24485a;margin-top:2px">{escape(value)}</div></div>')
    if span:
        a,b=span;minutes=round((b-a).total_seconds()/60);night=a.hour>=20 or a.hour<5
        kind='Gece' if night else 'Sabah' if a.hour<12 else 'Akşam' if a.hour>=16 else 'Öğle'
        used=sum((pd.Timestamp(r['end'])-pd.Timestamp(r['start'])).total_seconds()/60 for r in reserved)
        tiles=[('Vardiya',f'{a:%H:%M} – {b:%H:%M}','#0b87a0'),('Süre',f'{minutes//60:02d}:{minutes%60:02d}','#8a55d4'),('Vardiya türü',kind,'#5a9a1e'),('Planlı statü',f'{len(reserved)} · {used:.0f} dk','#c18e44')]
    else:
        code=(row or {}).get('shift_code');tiles=[('Vardiya',SHIFT_LABELS.get(code,code) if code else 'Vardiya kaydı yok','#7d8a96')]
    return '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:12px 0 4px">'+''.join(tile(*t) for t in tiles)+'</div>'



REQUEST_COLORS={'Bekliyor':'#c18e44','Karşı personel onayı':'#b98434','Takım Lideri onayı':'#6578b1','Onaylandı':'#2f8b69','Uygulandı':'#2f8b69','Reddedildi':'#bd6262','İptal':'#7d8790'}


def _my_requests(s,coaching,person):
    from ortak.talep_durumu import when as _when,steps_html as _request_steps_html,swap_steps
    """Taleplerim: koçluk ve statü değişim talepleri yan yana küçük kartlarda; seçilen talebin durumu altta."""
    from ortak.statu_degisimleri import requests as swap_requests
    from ortak.personel import get_people
    from ortak.secim_kartlari import option_cards
    people={str(p['employee_id']):p for p in get_people(s)};items=[]
    for r in coaching:
        a,b=pd.Timestamp(r['start']),pd.Timestamp(r['end']);done=r['status']!='Bekliyor'
        steps=[('Talep gönderildi',True,_when(r.get('created_at'))),('Takım lideri kararı',done,r['status'] if done else 'Bekleniyor')]
        if r['status']=='Onaylandı':steps.append(('Ajandaya işlendi',True,'Takım liderinin ve senin ajandanda'))
        items.append({'chip':True,'id':'coach|'+r['id'],'kicker':'Koçluk','title':f'{a:%H:%M} – {b:%H:%M}','badge':r['status'],'note':f'{a:%d.%m.%Y}','color':REQUEST_COLORS.get(r['status'],'#66869c'),
                      'raw':r,'steps':steps,'detail':r.get('reason')})
    username=person.get('username')
    for r in (x for x in swap_requests(s) if username in {x.get('owner'),x.get('peer')}):
        a,b=r['before'];peer=people.get(str(b['employee_id']),{}).get('full_name',b['employee_id']);status=r['status']
        steps=swap_steps(r,peer)
        items.append({'chip':True,'id':'swap|'+r['id'],'kicker':f'{a["kind"]} değişimi','title':f'{pd.Timestamp(a["start"]):%H:%M} ⇄ {pd.Timestamp(b["start"]):%H:%M}','badge':status,'note':f'{pd.Timestamp(a["start"]):%d.%m.%Y} · {peer}',
                      'color':REQUEST_COLORS.get(status,'#66869c'),'raw':r,'steps':steps,'detail':r.get('reason'),'swap':True})
    if not items:st.markdown('<div style="padding:10px 2px;color:#6b808b;font-size:13px">Henüz talebin yok.</div>',unsafe_allow_html=True);return
    pick=s.get('monitor_request_detail')
    if pick not in {x['id'] for x in items}:pick=None
    # Statü kartlarıyla aynı ölçü: alçak kart, sola yaslı küçük düğme, satırda 6 kart.
    from ortak.secim_kartlari import CSS
    st.markdown(CSS+'<style>[class*="st-key-optcard_monitor_requests"],[class*="st-key-optsel_monitor_requests"]{padding:9px 12px 10px!important;gap:7px!important}'
                '[class*="st-key-optbtn_monitor_requests"]{justify-content:flex-start!important}</style>',unsafe_allow_html=True)
    clicked=option_cards(items[:24],'monitor_requests',pick,per_row=6,button='Durumu gör',visible_rows=2,css=False)
    if clicked:s['monitor_request_detail']=None if clicked==pick else clicked;st.rerun()
    item=next((x for x in items if x['id']==pick),None)
    if item is None:return
    st.markdown(_request_steps_html(item),unsafe_allow_html=True)
    r=item['raw']
    if item.get('swap') and r['status'] in {'Karşı personel onayı','Takım Lideri onayı'}:
        from ortak.statu_degisimleri import decide
        x,y,_=st.columns([1,1,3])
        for col,label,value in [(x,'Onayla',True),(y,'Reddet',False)]:
            if col.button(label,key='status_decide_'+r['id']+str(value),use_container_width=True):
                try:decide(s,r,value);st.rerun()
                except ValueError as e:st.warning(str(e))



def _panel_header(title,note):
    st.markdown(f'<div style="margin:2px 0 8px"><div style="font-size:15.5px;font-weight:750;color:#24485a">{escape(title)}</div><div style="font-size:12.5px;color:#6b808b;margin-top:2px">{escape(note)}</div></div>',unsafe_allow_html=True)


def _has_swaps(s):
    from ortak.statu_degisimleri import requests
    return bool(requests(s))


def render_insights():
    from ortak.modern_kartlar import metric_cards
    from ortak.calisma_sureleri import personnel_hours
    s=st.session_state;person=pick_person(s,s['profile'],'personal_insights')
    if not person:return
    render_person(person)
    from ortak.demo_zamani import today as active_today
    today=active_today(s);dates=st.date_input('İncelenecek dönem',(today.replace(day=1),today),key='insights_dates')
    if len(dates)!=2:return
    eid=str(person['employee_id']);roster=[r for r in history_rows(s,*dates) if str(r['employee_id'])==eid];hours=personnel_hours(s,[person],*dates,published_only=True)
    assigned=[r for r in records(s,start=dates[0],end=dates[1]) if str(r['employee_id'])==eid and r.get('status')!='İptal' and str(dates[0])<=r['start'][:10]<=str(dates[1])]
    metric_cards([('Yayınlanmış çalışma',f'{hours["Toplam saat"].sum():.2f} sa'),('Çalışılan gün',len({r['date'] for r in roster if r.get('start')})),('OFF günü',sum(r['shift_code']=='OFF' for r in roster))])
    st.markdown('### Koçlukta Kullanılacak Personel Bilgileri')
    metric_cards([('Şikayet sayısı','Veri kaynağı bekleniyor'),('NPS / anket puanı','Veri kaynağı bekleniyor'),('Destek puanı','Veri kaynağı bekleniyor')])
    st.caption('Bu üç kart CRM, anket ve kalite kaynakları bağlandığında gerçek değerlerle dolar; sentetik puan üretilmez.')
    st.divider();st.markdown('### Statü ve Koçluk Özeti')
    values=[]
    for kind in ['Yemek','Mola','Koçluk']:
        chosen=[r for r in assigned if r['kind']==kind];minutes=sum((pd.Timestamp(r['end'])-pd.Timestamp(r['start'])).total_seconds()/60 for r in chosen);values.append((kind,f'{len(chosen)} kayıt · {minutes:.2f} dk'))
    metric_cards(values)
    st.info('Bu bilgiler yayınlanmış plan kayıtlarıdır. Performans skoru ve gerçekleşen bireysel performans kaynağı henüz bağlı değil.')


def render():
    from ortak.gezinme import sections
    s=st.session_state
    pages={'Bugünkü Planım':render_today,'Personel Bilgileri':render_insights}
    if s['profile'].get('position') in {'tl','manager','assistant_manager','wfm','planning_manager','moderator'}:
        def team_plan():
            from ortak.personel import get_people,visible_people
            people=visible_people(s['profile'],get_people(s))
            from ortak.demo_zamani import today as active_today
            today=active_today(s);dates=st.date_input('Ekip vardiya dönemi',(today,today+pd.Timedelta(days=6)),key='monitor_team_dates')
            if len(dates)!=2:return
            from ortak.sabit_demo import history_rows
            rows=history_rows(s,*dates);ids={str(p['employee_id']) for p in people};render_calendar([row for row in rows if str(row['employee_id']) in ids],people,*dates,key='monitor_team_calendar',height=460)
        pages['Ekip Planı']=team_plan
    sections('nav_monitor_views',pages)
