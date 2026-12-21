# Takip / Talep Ilet — bu ekranın / servisin uygulama kodu.
"""Takip — Talep İlet: dengeli vardiya/OFF değişimi ve Takım Lideri rapor girişi."""
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st
from ortak.talep_servisi import create_request,create_team_requests,TYPE_LABELS
from ortak.vardiya_kosullari import TIME_REQUEST,PERIODS,OPS
from ortak.talep_gorunumu import render_detail
from ortak.personel import get_people


def render():
    state=st.session_state;profile=state.get('profile') or {};role=profile.get('position')
    st.subheader('Yeni Personel Talebi')
    if role not in {'agent','tl'}:st.info('Müşteri Temsilcisi talepleri kendi hesabından iletir; rapor girişini yalnızca Takım Lideri yapar.');return
    # Genel talepler planlamaya kuralla aktarılamadığından vardiya ve OFF istekleri ayrı kategoridir.
    types=['Vardiya Talebi',TIME_REQUEST,'OFF Talebi','Yıllık İzin Talebi','Evlilik İzni Talebi','Mazeret İzni Talebi','Ücretsiz İzin Talebi','Doğum İzni Talebi','Gece Vardiyası Talebi','Genel Talep']
    if role=='tl':types.insert(0,'Rapor Bildirimi')
    if role=='agent' and str(profile.get('work_type') or '').lower()=='akademi':types=[t for t in types if t!='Ücretsiz İzin Talebi']  # Akademi ücretsiz izin talep edemez.
    typ=st.selectbox('Ne için talep oluşturuyorsun?',types,format_func=TYPE_LABELS.get,key='new_request_type')
    if typ in {'Vardiya Değişim Talebi','Erken Çıkış Talebi','Geç Giriş Talebi'}:
        from ortak.degisim_ekrani import render_change_form
        render_change_form(state,'personal_change',{'Vardiya Değişim Talebi':'Vardiya değişimi','Erken Çıkış Talebi':'Erken çıkış','Geç Giriş Talebi':'Geç giriş'}[typ]);return
    from ortak.demo_zamani import today as active_today
    today=active_today(state);a,b=st.columns(2)
    # Personel talepleri geriye dönük açılamaz; Takım Liderinin rapor girişi geçmiş günü kapsayabilir.
    earliest=None if typ=='Rapor Bildirimi' else today
    start=a.date_input('Başlangıç tarihi',value=today,min_value=earliest,key='new_request_start');end=b.date_input('Bitiş tarihi',value=today,min_value=earliest,key='new_request_end')
    if earliest:st.caption('Talepler yalnızca bugün veya ileriki günler için oluşturulabilir.')
    payload={'type':typ,'start_date':str(start),'end_date':str(end),'targets':[]};valid=start<=end
    people=[p for p in get_people(state) if p.get('position')=='agent']
    if role=='tl':
        choices={str(p['employee_id']):p for p in people if p.get('team_lead')==profile.get('full_name')}
        if not choices:st.info('Ekibinde aktif temsilci yok.');return
        locations=st.multiselect('Lokasyon',sorted({p['location'] for p in choices.values() if p.get('location')}),key='request_locations')
        options=[k for k,p in choices.items() if not locations or p.get('location') in locations]
        if st.checkbox('Filtredeki tüm personeller',key='request_team_all'):
            targets=options
        else:
            targets=st.multiselect('Talep oluşturulacak personeller', options,
                format_func=lambda k:f"{choices[k]['full_name']} · {choices[k].get('sicil_no') or k}",key='request_targets')
        st.caption(f'{len(targets)} kişi için ayrı kayıt oluşturulacak.')
        valid=valid and bool(targets)
    if typ==TIME_REQUEST:
        from datetime import time
        mode=st.radio('Saat koşulu',['Vardiya yazılmasın','Gün dilimi','Saat karşılaştırması'],horizontal=True)
        cond={}
        if mode=='Gün dilimi':
            cond['period']=st.selectbox('Vardiya başlangıcı',list(PERIODS),format_func=lambda p:f"{p} · {'–'.join(PERIODS[p])}")
        elif mode=='Vardiya yazılmasın':
            a,b=st.columns(2)
            begin=a.time_input('Hariç aralık başlangıcı',time(9),step=900)
            end_time=b.time_input('Hariç aralık bitişi',time(12),step=900)
            cond['avoid']=[begin.strftime('%H:%M'),end_time.strftime('%H:%M')]
            valid=valid and begin!=end_time
        else:
            for field,title,hour in [('start','Başlangıç',9),('end','Bitiş',17)]:
                a,b=st.columns(2)
                op=a.selectbox(title+' koşulu',['Serbest',*OPS])
                value=b.time_input(title+' saati',time(hour),step=900,disabled=op=='Serbest')
                if op!='Serbest':cond[field]=[op,value.strftime('%H:%M')]
            valid=valid and bool(cond)
        payload['time_condition']=cond
    if typ=='Gece Vardiyası Talebi':
        # Gece vardiyası saatleri Vardiya Kuralları'nda sabittir; personel seçmez.
        general=state.get('shift_rules',{}).get('general',{})
        st.caption(f"Tarih, gece çıkış sabahıdır. Vardiya saatleri sabittir: {general.get('night_window_start','00:00')} – {general.get('night_window_end','08:00')}")
    if typ=='Vardiya Talebi':
        from datetime import time
        from ortak.talep_servisi import shift_request_problem
        st.caption('Seçtiğin günlerde çalışmak istediğin başlangıç ve bitiş saatini belirle. Bitiş başlangıçtan önceyse vardiya ertesi güne geçer.')
        a,b=st.columns(2)
        begin=a.time_input('Vardiya başlangıcı',time(9),step=1800,key='request_shift_start');finish=b.time_input('Vardiya bitişi',time(17),step=1800,key='request_shift_end')
        payload['overtime_start']=begin.strftime('%H:%M') if begin else None;payload['overtime_end']=finish.strftime('%H:%M') if finish else None
        groups={choices[k].get('work_type') for k in targets} if role=='tl' else {profile.get('work_type')}
        problem=next((msg for g in groups if (msg:=shift_request_problem(state,g,payload['overtime_start'],payload['overtime_end']))),None)
        if problem:st.warning(problem);valid=False
        else:
            # Sabit süreli gruplarda farklı uzunluk engellenmez, ancak planlamada onay gerektirir.
            rule=(state.get('shift_rules') or {}).get('work_type',{}).get(str(profile.get('work_type') or '').lower(),{})
            hours=((int(payload['overtime_end'][:2])*60+int(payload['overtime_end'][3:])-int(payload['overtime_start'][:2])*60-int(payload['overtime_start'][3:]))%1440)/60
            if 'shift_total_hours' in rule and not rule.get('allow_flexible_hours') and hours!=float(rule['shift_total_hours']):
                st.info(f"Çalışma grubunun standart vardiyası {float(rule['shift_total_hours']):g} saat. {hours:g} saatlik talep planlamada ayrıca onay gerektirir.")
    if typ=='OFF Talebi':
        st.caption('Seçtiğin günlerin OFF olarak planlanmasını talep edersin. Haftalık OFF ve çalışma kuralları planlamada yeniden kontrol edilir.')
    if typ=='Mesai Talebi':
        a,b=st.columns(2)
        payload['overtime_start']=a.text_input('İstenen başlangıç saati',value='18:00',key='request_time_start')
        payload['overtime_end']=b.text_input('İstenen bitiş saati',value='20:00',key='request_time_end')
    if typ=='Vardiya Değişim Talebi':
        choices={str(p['employee_id']):p for p in people if str(p['employee_id'])!=str(profile.get('employee_id'))}
        if not choices:st.info('Değişim yapılacak Müşteri Temsilcisi yok.');return
        other=st.selectbox('Kimle değiştirmek istiyorsun?',list(choices),format_func=lambda i:f"{choices[i]['full_name']} · {choices[i].get('sicil_no',i)} · {choices[i].get('username','')}",key='swap_target')
        payload['targets']=[choices[other]]
        records={(str(r['employee_id']),r['date']):r for key in ('draft_shift_plan','published_shift_plan') for r in state.get(key,[])}
        own=str(profile['employee_id']);days=sorted({day for eid,day in records if eid==own and (other,day) in records and str(start)<=day<=str(end)})
        selected=st.multiselect('Hangi günlerin vardiyaları değişecek? (OFF alıp vereceğin iki günü birlikte seç)',days,key='swap_dates')
        payload['swap_dates']=selected;valid=valid and bool(selected)
        if selected:
            from ortak.talep_yerlestirme import resolve_swap
            try:
                proposed=resolve_swap(state,{**payload,'employee_id':own,'id':'ÖNİZLEME'})
                st.success('OFF ve saat dengesi uygun: iki kişinin OFF sayısı ve toplam çalışma saati korunuyor.')
                st.dataframe([{'Kişi':profile.get('full_name') if r['employee_id']==own else choices[other]['full_name'],'Tarih':r['date'],'Eski':str(records[(r['employee_id'],r['date'])]['shift_code'])+' '+str(records[(r['employee_id'],r['date'])].get('start') or ''),'Yeni':r['shift_code']+' '+str(r.get('start') or '')+'–'+str(r.get('end') or '')} for r in proposed],hide_index=True,use_container_width=True)
            except ValueError as exc:valid=False;st.warning(str(exc))
        st.caption('Nihai onayda güncel vardiya, ders/sınav ve dinlenme kuralları yeniden kontrol edilir.')
        st.caption('Örnek: bugün sen OFF / Mehmet çalışıyor, yarın Mehmet OFF / sen çalışıyorsan iki günü aynı talepte seç. Tek günle OFF veya saat dengesini bozarsan talep gönderilmez.')
    if typ=='Gece Vardiyası Talebi' and role=='agent' and valid:
        from ortak.kesin_kayit_deposu import night_capacity_check
        try:night_capacity_check(state,profile['employee_id'],start,end)
        except ValueError as exc:st.warning(str(exc));valid=False
    payload['note']=st.text_area('Açıklama / gerekçe',key='new_request_reason',placeholder='Değişiklik ne hakkında? Gerekçeni yaz.')
    if typ=='Vardiya Değişim Talebi':valid=valid and bool(payload['note'].strip())
    if st.button('Talebi Takım Liderime Gönder' if role=='agent' else 'Planlamaya İlet',disabled=not valid,key='request_send'):
        try:
            results=create_team_requests(state,payload,targets) if role=='tl' else [create_request(state,payload)]
            state['last_created_request_id']=results[-1]['id']
            st.success(f'{len(results)} talep kaydedildi.')
        except (ValueError,TypeError,KeyError) as exc:st.error(str(exc))
    last=state.get('last_created_request_id');receipt=next((r for r in state.get('trk_requests',[]) if r['id']==last),None)
    if receipt:
        st.markdown('### Son Gönderdiğin Kayıt');render_detail(receipt,'last_receipt')
