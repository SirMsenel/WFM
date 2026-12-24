# Vardiya Plani / Vardiya Saatleri — bu ekranın / servisin uygulama kodu.
"""Selected-period roster workbench: source records, manual placement and coverage."""
from datetime import time
import pandas as pd
import streamlit as st
from ortak.personel_esleme import plan_scope

from ortak.planlama import preview_plan,calendar_grid,SHIFT_LABELS,LEAVE_LABELS
from ortak.planlama_gorunumu import period_banner,coverage_summary,render_shortages,render_issues,coverage_controls
from ortak.taslak_degisimleri import edit_shifts,undo_edit
from ortak.personel import planner_people,WORK_LABELS
from ortak.gezinme import sections


SOURCE_LABELS={'fixed_external':'Kesin kayıt','approved_request':'Onaylı talep','published_fixed':'Mevcut plan',
               'manual':'Elle giriş','manual_single':'Elle giriş','manual_template':'Elle giriş','auto':'Otomatik'}


def _cell_style(value):
    from ortak.vardiya_gorunumu import cell_style
    return cell_style(value)


def _manual_form(state,result,context):
    from ortak.elle_yerlestirme import prepare_manual
    people={str(e['employee_id']):e for e in planner_people(state)}
    from ortak.personel import LANG_LABELS
    options=list(dict.fromkeys(['tr','en','ar','training','outbound']+sorted({e.get('language') or 'tr' for e in people.values()})))
    languages=st.multiselect('Yerleştirme dili',options,default=sorted({e.get('language') or 'tr' for e in result['staff']}),format_func=lambda k:LANG_LABELS.get(k,k),key='manual_language_filter')
    people={i:e for i,e in people.items() if (e.get('language') or 'tr') in languages}
    with st.expander('Elle Vardiya veya İzin Ekle',expanded=True):
        mode=st.radio('Kimlere yazılacak?',['Personel seç','Grup seç'],horizontal=True,key='manual_pick_mode')
        if mode=='Grup seç':
            groups=st.multiselect('Çalışma grupları',list(WORK_LABELS),format_func=WORK_LABELS.get,key='manual_groups')
            picked=[eid for eid,e in people.items() if e['work_type'] in groups]
            st.caption(f'{len(picked)} personel seçildi. Dolu günler korunur; yalnızca kurallara uygun boş günler yerleştirilir.')
        else:
            if 'manual_people_v2' in state:state['manual_people_v2']=[eid for eid in state['manual_people_v2'] if eid in people]
            picked=st.multiselect('Yerleştirilecek personeller',list(people),format_func=lambda eid:f"{people[eid].get('full_name',eid)} · {WORK_LABELS.get(people[eid].get('work_type'),'')}",key='manual_people_v2')
        kind=st.selectbox('Kayıt türü',['WORK','OFF',*LEAVE_LABELS,'GECE','MESAI'],format_func=lambda k:SHIFT_LABELS[k],key='manual_kind_v2')
        if kind=='GECE':st.caption('Seçtiğin gün gece vardiyasının çıkış sabahıdır.')
        working=kind in {'WORK','GECE','MESAI'}
        timing=st.radio('Saat seçimi',['Kurallardan otomatik başlangıç ve bitiş','Başlangıç ve bitişi seç'],horizontal=True,key='manual_timing') if working else ''
        custom=working and timing=='Başlangıç ve bitişi seç'
        start,end=pd.Timestamp(context['start']).date(),pd.Timestamp(context['end']).date()
        dates=st.date_input('Uygulanacak gün aralığı',value=(start,end),min_value=start,max_value=end,key=f'manual_dates_{start}_{end}')
        begin,finish=None,None
        if working and custom:
            a,b=st.columns(2)
            begin=a.time_input('Başlangıç saati',value=time.fromisoformat(state['shift_rules']['general']['night_window_start']) if kind=='GECE' else time(8),key=f'manual_begin_{kind}')
            groups=list(dict.fromkeys(people[eid]['work_type'] for eid in picked)) if kind!='GECE' else []
            if begin is not None:_suggest_finish(state,kind,groups,begin)
            finish=b.time_input('Bitiş saati',key=f'manual_finish_{kind}')
            if begin is not None and groups:_hour_ranges(state,kind,groups,begin)
        if custom and (begin is None or finish is None):st.warning('Başlangıç ve bitiş saatleri boş kalamaz. Lütfen iki alanı da doldurun.');return
        dates=dates or ()
        note=st.text_input('Not',key='manual_note_v2')
        additions=[];warnings=[]
        if picked and len(dates)==2:
            try:additions,warnings=prepare_manual(state,picked,dates[0],dates[1],kind,begin,finish,note)
            except (ValueError,TypeError,KeyError) as exc:st.error(str(exc))
        if warnings:
            blocked=[w for w in warnings if w.get('Tür')!='Uyarı']
            st.warning(f'{len(blocked)} gün atlanacak · {len(warnings)-len(blocked)} esnek kural uyarısı. Esnek aşım kaydedilirse yayın sırasında ayrıca onaylanır.')
            st.dataframe(pd.DataFrame(warnings).drop(columns='employee_id',errors='ignore').rename(columns={'Neden yazılmadı?':'Kontrol'}),hide_index=True,use_container_width=True)
            from ortak.cakisma_temizleme import propose_cleanup
            propose_cleanup(state,[(r['employee_id'],r['Tarih']) for r in warnings if r.get('Tür')!='Uyarı'],'manual')
        if additions:st.caption(f'{len(additions)} boş ve uygun güne yerleştirme yapılacak.')
        if st.button('Seçili Günlere Yerleştir',disabled=not additions,type='primary',key='manual_place'):
            edit_shifts(state,additions)
            state['shift_notice']=f'{len(additions)} kayıt yerleştirildi. Dolu veya kurala aykırı günler korunarak atlandı.'
            st.rerun()


def _suggest_finish(state,kind,groups,begin):
    """Bitişi kuraldaki en uzun vardiyaya göre doldur; başlangıç veya grup değişince yenile."""
    from ortak.elle_yerlestirme import add_hours,max_shift_hours
    general=state['shift_rules']['general'];key=f'manual_finish_{kind}'
    if kind=='GECE':suggestion=time.fromisoformat(general['night_window_end'])
    elif groups:suggestion=add_hours(begin,min(max_shift_hours(state['shift_rules'],g,kind) for g in groups))
    else:suggestion=time(18)
    basis=(str(begin),tuple(groups),str(suggestion))
    if state.get(key+'_basis')!=basis or key not in state:
        state[key]=suggestion;state[key+'_basis']=basis


def _hour_ranges(state,kind,groups,begin):
    """Seçilen gruplar için kural setinden gelen en geniş saat aralığını göster."""
    from ortak.elle_yerlestirme import add_hours,max_shift_hours
    parts=[]
    for group in groups:
        rule=state['shift_rules']['work_type'][group];hours=max_shift_hours(state['shift_rules'],group,kind)
        last=rule.get('max_end_time') or state['shift_rules']['general'].get('global_latest_end','03:00')
        parts.append(f'<b>{WORK_LABELS.get(group,group)}</b> · en fazla {hours:g} saat · {begin:%H:%M}–{add_hours(begin,hours):%H:%M} · en geç çıkış {last}')
    note='<br>Birden fazla grup seçili; bitiş saati en kısa sınıra göre dolduruldu.' if len(groups)>1 else ''
    st.markdown('<div class="wfm-note">'+'<br>'.join(parts)+note+'</div>',unsafe_allow_html=True)


def _pending_manual(state,result):
    """Çağrı kapasitesinden hariç tutulan personelin elle girilmesi gereken günleri."""
    from html import escape
    from ortak.vardiya_kosullari import manual_pending
    from ortak.cagri_tahmin_servisi import DAY_NAMES
    pending=manual_pending(result.get('plan',[]))
    if not pending:return
    names={str(p['employee_id']):p for p in result['staff']}
    by_person={}
    for row in pending:by_person.setdefault(str(row['employee_id']),[]).append(pd.Timestamp(row['date']))
    with st.container(border=True):
        st.markdown(f'<div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:center">'
                    f'<b style="font-size:var(--wfm-fs-lg);color:#9a3d2f">Bekleyen elle vardiya · {len(by_person)} personel · {len(pending)} gün</b>'
                    f'<span style="padding:3px 10px;border-radius:999px;background:#fde8e4;color:#9a3d2f;font-size:var(--wfm-fs-xs);font-weight:700">Yayından önce zorunlu</span></div>'
                    '<div class="wfm-note" style="margin-top:6px">Bu personel Mesai Kuralları\'nda çağrı kapasitesinden hariç tutulduğu için çalışma günlerine otomatik vardiya yazılmaz. '
                    'Aşağıdaki formdan bu günlere vardiya ya da OFF gir; tamamlanmadan plan yayınlanamaz.</div>',unsafe_allow_html=True)
        for eid,days in by_person.items():
            person=names.get(eid,{});label=escape(str(person.get('full_name',eid)))
            text=', '.join(f'{d:%d.%m} {DAY_NAMES[d.weekday()][:3]}' for d in sorted(days))
            left,right=st.columns([4,1.2],vertical_alignment='center')
            left.markdown(f'<b>{label}</b> <small style="color:#6b808b">· {len(days)} gün</small><br><small style="color:#6b808b">{escape(text)}</small>',unsafe_allow_html=True)
            if right.button('Forma ekle',key=f'pending_pick_{eid}',use_container_width=True):
                state['manual_pick_mode']='Personel seç'
                state['manual_people_v2']=list(dict.fromkeys([*state.get('manual_people_v2',[]),eid]))
                st.rerun()


def _record_table(rows):
    return pd.DataFrame([{'Personel':r.get('full_name',r['employee_id']),'Tarih':r['date'],
                          'Kayıt':SHIFT_LABELS.get(r.get('shift_code'),r.get('shift_code')),
                          'Saat':f"{r['start']}–{r['end']}" if r.get('start') and r.get('end') else 'Tüm gün',
                          'Kaynak':SOURCE_LABELS.get(r.get('source'),r.get('source')),'Not':r.get('note','')} for r in rows])


def _edit_controls(state,result):
    a,b=st.columns([1,3])
    if a.button('Son Elle İşlemi Geri Al',disabled=not state.get('shift_edit_history'),key='shift_undo'):
        try:
            undo_edit(state);state['shift_notice']='Son elle işlem geri alındı.';st.rerun()
        except ValueError as exc:st.error(str(exc))
    b.caption('Kesin gece/izin ve onaylı talep kayıtları kaynaklarından değiştirilir. Elle girişler aşağıdan seçilerek silinebilir.')
    with st.expander('Elle Girişleri Seç ve Sil'):
        rows=[r for r in result['source_rows'] if r.get('source') in {'manual','manual_single','manual_template'}]
        if not rows:
            st.caption('Seçili dönemde elle girilmiş kayıt yok.');return
        table=_record_table(rows)
        event=st.dataframe(table,hide_index=True,use_container_width=True,on_select='rerun',selection_mode='multi-row',key='manual_delete_rows')
        indices=[i for i in event.selection.rows if i<len(rows)]
        if st.button('Seçilen Elle Girişleri Sil',disabled=not indices,key='shift_delete'):
            try:
                edit_shifts(state,deletions=[(rows[i]['employee_id'],rows[i]['date']) for i in indices])
                state['shift_notice']=f'{len(indices)} elle giriş silindi.';st.rerun()
            except ValueError as exc:st.error(str(exc))


def render():
    state=st.session_state
    st.subheader('Vardiya Saatleri ve Yerleştirmeler')
    context=period_banner(state)
    if not context:return
    state['planning_languages']=plan_scope()
    coverage_controls(state)
    state['planning_exam_hours']=st.toggle('Sınav saatleri dışında vardiya yazılabilsin',value=state.get('planning_exam_hours',False),key='manual_exam_hours_toggle')
    from ortak.calisma_alani_deposu import save_keys
    save_keys(state)
    planner_people(state)
    try:result=preview_plan(state,include_auto=True)
    except (ValueError,KeyError) as exc:
        st.info(str(exc));return
    if state.get('shift_notice'):st.success(state.pop('shift_notice'))
    from ortak.donem_kilitleri import render_guard
    coverage_summary(result)
    if not render_guard(state):return
    _pending_manual(state,result)
    _manual_form(state,result,context)
    # Dil planının sayacını değiştirmeden kapsam dışı manuel kayıtları da takvimde göster.
    present={str(p['employee_id']) for p in result['staff']}
    extra=[r for r in state.get('draft_shift_plan',[]) if r.get('source') in {'manual','manual_single','manual_template'}
           and str(r['employee_id']) not in present and str(context['start'])<=str(r['date'])<=str(context['end'])]
    names={str(p['employee_id']):p for p in planner_people(state)}
    extra_ids={str(r['employee_id']) for r in extra}
    display=dict(result,staff=result['staff']+[p for eid,p in names.items() if eid in extra_ids],
                 source_rows=result['source_rows']+[dict(r,full_name=names[str(r['employee_id'])]['full_name']) for r in extra if str(r['employee_id']) in names])
    _edit_controls(state,display)
    def show_calendar():
        st.markdown('### Seçili Dönem Takvimi')
        query=st.text_input('Takvimde personel ara',key='shift_calendar_search')
        grid=calendar_grid(display,context)
        if query:grid=grid[grid.Personel.str.contains(query,case=False,regex=False)]
        dates=[c for c in grid if c not in {'Personel','Sicil no','Kullanıcı adı'}]
        st.dataframe(grid.style.map(_cell_style,subset=dates),hide_index=True,use_container_width=True,height=570)
    def show_night():
        rows=[r for r in result['source_rows'] if r.get('shift_code')=='GECE']
        st.markdown('### Gece Vardiyasına Yerleştirilmiş Personel')
        if rows:
            ids={r['employee_id'] for r in rows}
            grid=calendar_grid({**result,'staff':[e for e in result['staff'] if str(e['employee_id']) in ids],'source_rows':rows},context)
            st.dataframe(grid.style.map(_cell_style,subset=[c for c in grid if c not in {'Personel','Sicil no','Kullanıcı adı'}]),hide_index=True,use_container_width=True,height=500)
        else:st.warning('Bu dönem için gece vardiyası kaydı yok.')
        night_issues=[r for r in result['issues'] if 'Gece' in r.get('Sorun','') or 'gece' in r.get('Sorun','')]
        if night_issues:render_issues({**result,'issues':night_issues})
        elif state['shift_rules'].get('night',{}).get('enabled'):st.success('Tanımlı gece kontrolleri sağlanıyor.')
    sections('nav_shift_workbench',{'Takvim':show_calendar,'Gece Kontrolü':show_night,'Kalan İhtiyaç':lambda:render_shortages(result,'manual_gaps')})
    # Show actual errors immediately, even when another subview is selected.
    if result['issues']:
        with st.expander("Kayıtlardaki uyuşmazlıklar ve düzeltme adımları",expanded=True):render_issues(result)
        from ortak.cakisma_temizleme import propose_cleanup
        propose_cleanup(state,[(r.get('employee_id'),r.get('date')) for r in result['issues']],'issues')
