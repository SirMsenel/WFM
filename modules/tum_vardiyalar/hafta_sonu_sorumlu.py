"""Tüm Vardiyalar / Hafta Sonu Sorumlusu."""
import streamlit as st

from modules.tum_vardiyalar.ortak import can_edit, month_selector_this_year
from ortak.hafta_sonu import assignments, available, save_weekend, weekends
from ortak.personel import get_people


def render():
    st.subheader("📌 Hafta Sonu Sorumlusu")
    year, month = month_selector_this_year("weekend_owner")
    s = st.session_state
    if s.get('weekend_notice'):
        st.success(s.pop('weekend_notice'))
    days = weekends(year, month)
    rows = []
    query = s.get('all_compact_search','').strip().casefold()
    records = s.get('fixed_shift_records', [])
    people = get_people(s)
    directory = {str(p['employee_id']):p for p in people}

    def label(day):
        return day.strftime('%d.%m.%Y') + (' Cumartesi' if day.weekday()==5 else ' Pazar')

    for day in days:
        pair = assignments(records, day)
        duties = {r['duty']:r['full_name'] for r in pair}
        row = {'Tarih': label(day), 'Takım lideri': pair[0]['leader_name'] if pair else '—',
               'Sabah · 08:00–17:00': duties.get('sabah','—'), 'Akşam · 17:00–00:00': duties.get('aksam','—')}
        if not query or query in ' '.join(row.values()).casefold():
            rows.append(row)
    if rows:
        st.dataframe(rows, hide_index=True, use_container_width=True, height=38+35*len(rows))
    else:
        st.info('Aramayla eşleşen görev bulunamadı.')
    if (s.get('profile') or {}).get('position') == 'agent' or not can_edit():
        return

    with st.container(border=True):
        day = st.selectbox('Hafta sonu tarihi', days, format_func=label, key=f'weekend_day_{year}_{month}')
        pair = assignments(records, day)
        current = {r['duty']:r['employee_id'] for r in pair}
        version = pair[0]['version'] if pair else None

        def pick(col, title, role, value, field):
            options = sorted((i for i,p in directory.items() if p.get('position')==role and available(p, day)),
                             key=lambda i:directory[i]['full_name'])
            return col.selectbox(title, options, index=options.index(value) if value in options else None,
                format_func=lambda i: f"{directory[i]['full_name']} · {directory[i].get('sicil_no') or i}",
                placeholder='Seçin', key=f'weekend_{field}_{day}_{version}')

        a,b,c = st.columns(3)
        leader = pick(a, 'Takım lideri', 'tl', pair[0]['leader_id'] if pair else None, 'tl')
        morning = pick(b, 'Sabah · 08:00–17:00', 'agent', current.get('sabah'), 'am')
        evening = pick(c, 'Akşam · 17:00–00:00', 'agent', current.get('aksam'), 'pm')
        if morning and morning == evening:
            st.warning('Sabah ve akşam için farklı temsilciler seçin.')
        a,b = st.columns(2)
        save = a.button('Görevleri güncelle' if pair else 'Görevleri kaydet', type='primary',
                        disabled=not all((leader,morning,evening)) or morning==evening, key='weekend_save')
        remove = pair and b.button('Görevleri kaldır', key='weekend_remove')
        if save or remove:
            try:
                save_weekend(s,day,leader,morning,evening,remove=bool(remove),expected=version)
            except ValueError as exc:
                st.error(str(exc))
            else:
                s['weekend_notice'] = label(day) + (' görevleri kaldırıldı.' if remove else ' görevleri kesin kayıtlara eklendi.')
                st.rerun()
