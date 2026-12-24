"""Personel düzenleme, ulaşım bilgisi ve ana plan kapsamı."""
import sqlite3
from datetime import datetime, time, timedelta

import pytest
from streamlit.testing.v1 import AppTest
from test_planning import DAY, demand, row
from test_round4 import draft
from test_round5 import make_state
from modules.vardiya_plani.planlama_verileri import collect_inputs
from modules.vardiya_plani.vardiya_motoru import bounds
from ortak.calisma_alani_deposu import connect, loads, save_keys
from ortak.okul_gorunumu import transport_rows
from ortak.personel_bilgi import snapshot, save_change, changes, preview
from ortak.personel_deposu import list_people
from ortak.personel_esleme import plan_scope
from ortak.personel_is_akisi import proposals, decide
from ortak.vardiya_kosullari import respects, TIME_REQUEST
from ortak.yayin_onaylari import submit, vote


@pytest.fixture
def s(tmp_path):
    return make_state(tmp_path/'workspace.db',tmp_path/'auth.db')


def wfm(state,username='wfm1'):
    state['profile']={'position':'wfm','username':username,'full_name':'Planlama'}


def test_planning_changes_audit_and_outdated_snapshot(s):
    wfm(s)
    first=snapshot(list_people(s)[0])
    fields=dict(location='İzmir',work_type_name='Akademi',language='Eğitim',sicil_no='SC987')
    diff=changes(first,preview(first,fields))
    assert {x['Alan'] for x in diff}=={'Şehir / lokasyon','Kaynak çalışma türü','Çağrı dili','Mesai grubu','Sicil no'}
    saved=save_change(s,first,fields,'Kaynak listesi yenilendi')
    assert saved['stage']=='Tamamlandı'
    updated=list_people(s)[0]
    assert (updated['work_type'],updated['location'],updated['language'])==('akademi','İzmir','training')
    with pytest.raises(ValueError,match='oturum'):
        save_change(s,first,dict(company='Yeni firma'),'Başka oturum')
    with connect(s['workspace_db_path']) as db:
        events=db.execute('SELECT actor,payload FROM audit_events').fetchall()
        assert len(events)==1 and events[0]['actor']=='wfm1'
        payload=loads(events[0]['payload'])
        assert payload['before']['location']=='Ankara' and payload['values']['location']=='İzmir'


def test_duplicate_and_permissions(s):
    people=list_people(s)
    with pytest.raises(ValueError,match='ekibiniz'):
        save_change(s,snapshot(people[2]),dict(location='İzmir'),'Başka ekip')
    with pytest.raises(ValueError,match='Organizasyon'):
        save_change(s,snapshot(people[0]),dict(team_lead='Other'),'Ekip')
    with pytest.raises(ValueError,match='sicil'):
        save_change(s,snapshot(people[1]),dict(sicil_no=' sc001 '),'Sicil')
    s['profile']=people[0]
    with pytest.raises(ValueError,match='yetkiniz'):
        save_change(s,snapshot(people[0]),dict(company='ABC'),'Şirket')
    assert not proposals(s)


def test_team_manager_planning_approval(s):
    first=snapshot(list_people(s)[0])
    change=save_change(s,first,dict(company='Ulak'),'Şirket güncelleme')
    assert change['stage']=='Yönetici onayı'
    s['profile']=dict(position='manager',username='m',full_name='Manager')
    change=decide(s,change,True)
    assert change['stage']=='Planlama onayı' and not list_people(s)[0]['company']
    wfm(s)
    assert decide(s,change,True)['stage']=='Tamamlandı'
    assert list_people(s)[0]['company']=='Ulak'


def test_duplicate_rechecked_at_approval(s):
    a,b,_=map(snapshot,list_people(s))
    change=save_change(s,a,dict(sicil_no='SC9'),'Yeni sicil')
    s['profile']=dict(position='manager',username='m',full_name='Manager')
    change=decide(s,change,True)
    wfm(s)
    save_change(s,b,dict(sicil_no='SC9'),'Başka personel')
    with pytest.raises(ValueError,match='sicil'):
        decide(s,change,True)
    assert list_people(s)[0]['sicil_no']=='SC001'


def test_hr_screen_selection_and_save(s):
    wfm(s)
    app=AppTest.from_string('from modules.personel_takip.personel_yasam_dongusu import render\nrender()',default_timeout=15)
    for k,v in s.items():app.session_state[k]=v
    app.run()
    app.radio(key='hr_kind').set_value('Bilgi Değişikliği').run()
    app.text_input(key='hr_edit_search').set_value('sc001').run()
    assert len(app.selectbox(key='hr_edit_target').options)==1
    app.selectbox(key='hr_edit_target').select('1').run()
    assert not app.exception
    app.text_input(key='hr_edit_1_1_company').set_value('ABC').run()
    assert len(app.dataframe)==1
    app.text_area(key='hr_edit_1_1_reason').set_value('Düzeltme').run()
    app.button(key='hr_edit_save').click().run()
    assert not app.exception and list_people(s)[0]['company']=='ABC'


def test_transport_visibility_and_zero_return(s):
    s['academic_transport']={user:dict(travel=True,travel_hours=.5,dorm=True,dorm_hours=0,dorm_curfew='22:00')
                             for user in ['u1','u2','u3']}
    rows=transport_rows(s,s['profile'])
    assert {x['Kullanıcı adı'] for x in rows}=={'u1','u2'}
    assert rows[0]['Ofis → yurt']=='0 dk' and rows[0]['Okul → ofis']=='30 dk'
    wfm(s)
    assert len(transport_rows(s,s['profile']))==3
    from ortak.personel import planner_people
    planner_people(s)
    assert (datetime.combine(DAY,time(22)),datetime.combine(DAY+timedelta(days=1),time(6))) in collect_inputs(s)[3]['1']


def test_dorm_ui_no_implicit_curfew(s):
    s['profile']=dict(s['employees_cache'][0],work_type='akademi')
    app=AppTest.from_string('from modules.takip.ders_programi import render\nrender()',default_timeout=15)
    for k,v in s.items():app.session_state[k]=v
    app.run()
    assert not app.exception and 'Yurt ve Ulaşım' in [t.label for t in app.tabs]
    app.toggle(key='travel_flag').set_value(True)
    app.toggle(key='travel_dorm_flag').set_value(True).run()
    assert app.number_input(key='travel_hours').min==.5
    assert app.number_input(key='travel_dorm_hours').min==0
    assert app.selectbox(key='travel_dorm_curfew').value is None
    assert app.number_input(key='travel_hours').value is None
    app.button(key='travel_save').click().run()
    assert not app.session_state['academic_transport']['u1'].get('travel')
    app.number_input(key='travel_hours').set_value(1.)
    app.number_input(key='travel_to_school_hours').set_value(.5).run()
    app.button(key='travel_save').click().run()
    assert not app.session_state['academic_transport']['u1'].get('dorm_curfew')
    app.selectbox(key='travel_dorm_curfew').select('22:00').run()
    app.button(key='travel_save').click().run()
    assert not app.exception
    assert app.session_state['academic_transport']['u1']['dorm_curfew']=='22:00'


def test_main_plan_covers_training_outbound_through_publication(s):
    wfm(s)
    with sqlite3.connect(s['auth_db_path']) as db:
        db.execute("UPDATE employees SET language='training' WHERE employee_id=2")
        db.execute("UPDATE employees SET language='outbound' WHERE employee_id=3")
    s.update(planning_languages=plan_scope(),plan_ctx={'start':DAY,'end':DAY},employees_cache=list_people(s),
             plan_group_priority=list(s['shift_rules']['work_type']),sp_staffing_result_df=demand(count=3))
    s['shift_rules']['publication_approvals']={'enabled':True}
    save_keys(s)
    result=draft(s)
    assert {x['language'] for x in result['staff']}=={'training','outbound','tr'}
    assert result['coverage'].Atanan.min()==3
    ident=submit(s,result)
    assert not vote(s,ident)
    wfm(s,'wfm2')
    assert vote(s,ident)
    assert {x['language'] for x in s['published_shift_plan']}=={'training','outbound','tr'}


@pytest.mark.parametrize('start,ok',[('00:00',False),('05:59',False),('06:00',True),('12:30',True),('13:00',False)])
def test_imported_morning(s,start,ok):
    s['trk_requests']=[dict(id='old',status='Onaylandı',queue='Closed',employee_id='1',type=TIME_REQUEST,
                            start_date=str(DAY),condition_label='Sabah mesaisi',time_condition={'start':['<','13:00']})]
    people,fixed,*_=collect_inputs(s)
    assert not fixed
    req=people[0]['time_requests'][0]
    shift=row(start=start)
    assert respects(req,shift,bounds(shift))==ok


def test_tl_school_browser_shows_team_only(s):
    s['academic_transport']={u:dict(travel=True,travel_hours=.5,dorm=True,dorm_hours=0) for u in ('u1','u2','u3')}
    app=AppTest.from_string('from modules.takip.ders_programi import render\nrender()',default_timeout=15)
    for k,v in s.items():app.session_state[k]=v
    app.run()
    app.segmented_control(key='academic_staff_kind').set_value('Yurt ve Ulaşım').run()
    assert not app.exception
    assert set(app.dataframe[0].value['Kullanıcı adı'])=={'u1','u2'}
    app.text_input(key='academic_staff_search').set_value('SC001').run()
    assert list(app.dataframe[0].value['Kullanıcı adı'])==['u1']


def test_manual_screen_stays_in_main_scope(s):
    wfm(s)
    s['employees_cache'][1]['language']='training'
    s['employees_cache'][2]['language']='outbound'
    s['foreign_language_plans']={'en':{}}
    app=AppTest.from_string('from modules.vardiya_plani.vardiya_saatleri import render\nrender()',default_timeout=15)
    for k,v in s.items():app.session_state[k]=v
    app.run()
    assert not app.exception
    assert set(app.multiselect(key='manual_language_filter').value)=={'tr','training','outbound'}
    assert app.session_state['planning_languages']==plan_scope()


def test_ordinary_time_comparison_does_not_trigger_morning_rule():
    req=dict(start_date=str(DAY),time_condition={'start':['<','13:00']})
    shift=row(start='04:00')
    assert respects(req,shift,bounds(shift))
    assert not respects(dict(req,shift_preference='Sabah'),shift,bounds(shift))


def test_corporate_directory_is_read_only(s,monkeypatch):
    wfm(s)
    first=snapshot(list_people(s)[0])
    monkeypatch.setenv('WFM_DEMO_MODE','false')
    with pytest.raises(ValueError,match='salt okunur'):
        save_change(s,first,dict(location='İzmir'),'Test')
    assert snapshot(list_people(s)[0])==first
