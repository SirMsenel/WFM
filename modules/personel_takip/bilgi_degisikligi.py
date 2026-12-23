"""Personel Takip · Bilgi Değişikliği."""
from datetime import date
import streamlit as st
from ortak.personel import visible_people
from ortak.personel_deposu import list_people
from ortak.personel_esleme import key, LANG_LABELS, WORK_LABELS, work_group
from ortak.personel_bilgi import KIND, LABELS, changes, preview, save_change, snapshot


def comparison(item):
    if item.get('kind')==KIND:
        st.dataframe(changes(item['before'],item['values']),hide_index=True,width='stretch')


def editor(state):
    profile=state['profile']
    planning=profile['position']=='wfm'
    if state.get('hr_edit_notice'):st.success(state.pop('hr_edit_notice'))
    query=key(st.text_input('Personel ara',placeholder='Ad soyad, sicil veya kullanıcı adı',key='hr_edit_search'))
    people=visible_people(profile,list_people(state))
    choices={str(p['employee_id']):p for p in people
             if any(query in key(p.get(field)) for field in ('full_name','username','sicil_no'))}
    if not choices:
        st.info('Aramanızla eşleşen personel bulunamadı.')
        return
    def label(i):
        p=choices[i]
        return f"{p['full_name']} · {p['sicil_no']} · {p['username']}"
    eid=st.selectbox('Bilgileri düzenlenecek personel',list(choices),format_func=label,
                     key='hr_edit_target',index=None,placeholder='Personel seçin')
    if eid is None:return
    # Widget yeniden çalıştığında önizlemenin dayandığı ilk kayıt korunur.
    owner=(profile['username'],eid)
    if state.get('_hr_owner')!=owner or state.get('_hr_before') is None:
        state['_hr_owner']=owner
        state['_hr_before']=snapshot(choices[eid])
        state['_hr_rev']=state.get('_hr_rev',0)+1
    before=state['_hr_before']
    if st.button('Kaydı yeniden yükle',key='hr_edit_reload'):
        state.pop('_hr_before',None)
        st.rerun()
    prefix=f"hr_edit_{eid}_{state['_hr_rev']}_"
    with st.container(border=True):
        a,b=st.columns(2)
        fields={}
        for i,field in enumerate(['full_name','sicil_no','company','location','work_type_name']):
            fields[field]=(a,b)[i%2].text_input(LABELS[field],value=before[field],key=prefix+field)
        group=work_group(fields['work_type_name'],before['work_type'])
        groups=list(WORK_LABELS)
        if fields['work_type_name'].strip():
            b.text_input('Mesai grubu',value=WORK_LABELS[group],disabled=True)
        else:
            fields['work_type']=b.selectbox('Mesai grubu',groups,index=groups.index(group) if group in groups else 0,
                                            format_func=WORK_LABELS.get,key=prefix+'group')
        lang=before['language']
        langs=list(LANG_LABELS)
        primary=lang if lang in langs else 'other'
        fields['language']=a.selectbox('Çağrı dili',langs,index=langs.index(primary),format_func=LANG_LABELS.get,key=prefix+'language')
        if fields['language']=='other':
            fields['language']=a.text_input('Diğer çağrı kategorisi',value=lang if lang not in langs else '',key=prefix+'custom')
        options=list(dict.fromkeys(['','Kadın','Erkek',before['gender']]))
        fields['gender']=b.selectbox('Cinsiyet',options,index=options.index(before['gender']),
                                      format_func=lambda v:v or 'Belirtilmedi',key=prefix+'gender')
        hire=before['employment_start']
        fields['employment_start']=a.date_input('İşe giriş tarihi',value=date.fromisoformat(hire) if hire else None,
                                                min_value=date(1900,1,1),key=prefix+'start')
        b.text_input('Kullanıcı adı',value=before['username'],disabled=True,key=prefix+'account')
        if planning:
            sources=[snapshot(p) for p in people]
            for col,field in [(a,'team_lead'),(b,'manager')]:
                values=sorted({p[field] for p in sources if p[field]} | {before[field]})
                fields[field]=col.selectbox('Kaynak yönetici' if field=='manager' else LABELS[field],
                                             values,index=values.index(before[field]),key=prefix+field)
    try:after=preview(before,fields)
    except ValueError as exc:
        st.warning(str(exc))
        return
    if not changes(before,after):return
    st.markdown('#### Değişiklik önizlemesi')
    comparison(dict(kind=KIND,before=before,values=after))
    reason=st.text_area('Değişiklik gerekçesi',key=prefix+'reason')
    if st.button('Değişiklikleri kaydet' if planning else 'Yönetici onayına gönder',
                 type='primary',disabled=not reason.strip(),key='hr_edit_save'):
        try:
            save_change(state,before,fields,reason)
        except ValueError as exc:
            st.error(str(exc))
            return
        state.pop('_hr_before',None)
        state['hr_edit_notice']='Personel bilgileri güncellendi.' if planning else 'Talep yönetici onayına iletildi.'
        st.rerun()
