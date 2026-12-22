from datetime import timedelta
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest
from test_planning import DAY, demand, emp, row, rules
from test_round5 import make_state
from modules.vardiya_plani.vardiya_motoru import generate_plan, bounds
from modules.vardiya_plani.planlama_verileri import collect_inputs
from modules.vardiya_plani.yabanci_dil_plani import _build
from ortak.elle_yerlestirme import prepare_manual
from ortak.gece_kontrolleri import night_gaps
from ortak.kesin_kayit_deposu import fixed_calendar_rows
from ortak.plan_ihtiyaci import transferred_capacity
from ortak.statu_haklari import entitlements
from ortak.statu_planlayici import plan
from ortak.talep_servisi import create_team_requests, act, refresh
from ortak.talep_simulasyonu import finalize_in_memory
from ortak.vardiya_kosullari import TIME_REQUEST, counts, respects, annual_off


def state_for(people, days=1):
    return dict(employees_cache=people,shift_rules=rules(),plan_ctx={'start':DAY,'end':DAY+timedelta(days=days-1)},
                sp_staffing_result_df=demand(days=days,slots=range(1,49)),plan_ctx_confirmed=True)


def test_any_exclusion_list_removes_person_from_call_capacity():
    p=dict(emp(),location='İzmir',language='tr')
    r={'call_capacity':{}}
    assert counts(p,DAY,r)
    for cfg in ({'languages':{'tr':False}},{'locations':{'İzmir':False}},{'people':{'1':False}}):
        r['call_capacity']=cfg
        assert not counts(p,DAY,r)
    r['call_capacity']={'languages':{'en':False},'locations':{'Ankara':False}}
    assert counts(p,DAY,r)


def test_off_line_vs_support():
    people=[dict(emp(str(i)),language='tr') for i in range(1,4)]
    s=state_for(people,2)
    r=s['shift_rules']
    r.update(call_capacity={'people':{'1':False}},support_days={str(DAY):['2']})
    # Hatta sayılmayan 1 numaranın ilk günü elle girildi; ikinci gün elle kayıt bekler.
    manual=[{'employee_id':'1','date':str(DAY),'shift_code':'WORK','start':'08:00','end':'17:00','source':'manual_single'}]
    result=generate_plan(people,s['sp_staffing_result_df'],r,list(r['work_type']),DAY,DAY+timedelta(days=1),fixed=manual)
    first=[x for x in result['plan'] if x['date']==str(DAY)]
    assert all(bounds(x) for x in first)
    second=next(x for x in result['plan'] if x['employee_id']=='1' and x['date']!=str(DAY))
    assert second.get('manual_required') or second['shift_code']=='OFF'
    assert next(x for x in first if x['employee_id']=='2')['support']
    assert all(not x.get('support') for x in result['plan'] if x['date']!=str(DAY))
    frame=result['coverage']
    assert frame[frame.Tarih==DAY]['Atanan'].sum()==18
    s['status_rules']={'enabled':True,'groups':{'fulltime':{'meal_minutes':30,'break_total_minutes':20}}}
    booked,out,errors=plan(s,first,frame,people)
    assert not errors
    assert {x['employee_id'] for x in booked}=={'1','3'}
    assert out['Mola kaybı'].sum()*30==pytest.approx(50)
    for item in first:
        allowance=entitlements(s,item,people[0])
        assert sum(allowance.values())==(0 if item.get('support') else 50)
    s.update(foreign_language_plans={'en':{'plan':first}},foreign_language_transferred_ids={'en':['1','2','3']})
    assert sum(transferred_capacity(s,frame).values())==18


@pytest.mark.parametrize('group,n',[('akademi',5),('fulltime',5),('dis_kaynak',6)])
def test_annual_leave_split_and_publication(group,n):
    s=state_for([emp(group=group)],7)
    end=DAY+timedelta(days=6)
    req=dict(id='1',type='Yıllık İzin Talebi',employee_id='1',start_date=str(DAY),end_date=str(end),
             status='Simülasyonda',queue='SIMULATION')
    s['trk_requests']=[req]
    people,fixed,*_=collect_inputs(s)
    assert [r['shift_code'] for r in fixed]==['YILLIK_IZIN']*n+['OFF']*(7-n)
    assert annual_off(fixed[:n],people)==fixed
    finalize_in_memory(s,fixed,DAY,end,'planner',people)
    assert s['trk_requests'][0]['status']=='Onaylandı'
    assert fixed_calendar_rows(s,end,end)[0]['shift_code']=='OFF'
    assert annual_off(fixed[:n-1],people)==fixed[:n-1]


def test_extra_night_uses_exit_date_and_does_not_fill_quota():
    people=[dict(emp('1','dis_kaynak'),language='tr'),dict(emp('2','akademi'),language='tr')]
    s=state_for(people,2)
    day=DAY+timedelta(days=1)
    r=s['shift_rules']
    r['night'].update(extra_outsource={str(day):'1'},normal={'tr':1})
    r['general'].update(night_window_start='22:00',night_window_end='06:00')
    staff,fixed,*_=collect_inputs(s)
    assert bounds(fixed[0])[0].date()==DAY and bounds(fixed[0])[1].date()==day
    assert night_gaps(s)[1]['Eksik']==1
    res=generate_plan(staff,s['sp_staffing_result_df'],r,list(r['work_type']),DAY,day,fixed=fixed,auto_night=True)
    assert len([x for x in res['plan'] if x['date']==str(day) and x['shift_code']=='GECE'])==2
    assert not [x for x in res['issues'] if x['date']==str(day)]


def test_friday_priority_preserves_minutes():
    day=DAY+timedelta(days=4)
    people=[dict(emp('1'),gender='Erkek'),dict(emp('2'),gender='Kadın')]
    rows=[row(eid=i,day=day,start='09:00',end='18:00') for i in ('1','2')]
    frame=demand(start=day,count=0,slots=range(1,49)).rename(columns={'Planlanan Agent':'İhtiyaç'}).assign(Atanan=2)
    cfg={'enabled':True,'groups':{'fulltime':{'meal_minutes':30,'break_total_minutes':10}},'friday':{'priority_enabled':True}}
    booked,_,issues=plan({'status_rules':cfg},rows,frame,people)
    assert not issues
    assert len(booked)==4
    for item in booked:
        start,end=pd.Timestamp(item['start']),pd.Timestamp(item['end'])
        assert (end-start).total_seconds()/60==(30 if item['kind']=='Yemek' else 10)
        assert ('12:30'<=start.strftime('%H:%M') and end.strftime('%H:%M')<='14:00')==(item['employee_id']=='1')


def test_lead_batch_validated_then_applied(tmp_path):
    s=make_state(tmp_path/'w.db',tmp_path/'a.db')
    payload=dict(type=TIME_REQUEST,start_date=str(DAY),time_condition={'avoid':['08:00','12:00']})
    with pytest.raises(ValueError):create_team_requests(s,payload,['1','3'])
    assert not refresh(s)
    requests=create_team_requests(s,payload,['1','2','2'])
    assert len(requests)==len(refresh(s))==2
    assert all(x['queue']=='WFM' and x['submitted_by']=='lead' for x in requests)
    from ortak.personel import planner_people
    planner_people(s)
    assert not any(p.get('time_requests') for p in collect_inputs(s)[0])
    s['profile']={'position':'wfm','username':'planner'}
    act(s,requests[0],'apply')
    staff,fixed,*_=collect_inputs(s)
    assert not fixed
    r=s['shift_rules']
    res=generate_plan(staff,demand(count=3,slots=range(1,49)),r,list(r['work_type']),DAY,DAY)
    person=next(x for x in res['plan'] if x['employee_id']=='1')
    assert person['start']>='12:00'


@pytest.mark.parametrize('op,expected',[('>',False),('<',False),('≥',True),('≤',True),('=',True)])
def test_clock_comparisons(op,expected):
    req=dict(start_date=str(DAY),end_date=str(DAY),time_condition={'start':[op,'08:00'],'end':[op,'17:00']})
    assert respects(req,row(),bounds(row())) is expected


def test_manual_cross_language_respects_busy_days_and_rebuild():
    people=[dict(emp(str(i)),language=k) for i,k in enumerate(('tr','en','ar','training','outbound'),1)]
    s=state_for(people)
    s.update(foreign_language_reserved_ids={'en':['2']},planning_languages={'tr':True,'en':False,'ar':False},
             draft_shift_plan=[row('3')])
    added,warnings=prepare_manual(s,['1','2','3','4','5'],DAY,DAY,'WORK','09:00','18:00')
    assert {r['employee_id'] for r in added}=={'1','2','4','5'}
    assert warnings[0]['employee_id']=='3'
    s['draft_shift_plan'].extend(added)
    result=_build(s,'en',s['sp_staffing_result_df'])
    assert [(r['employee_id'],r['start']) for r in result['plan']]==[('2','09:00')]


def test_team_screen(tmp_path):
    s=make_state(tmp_path/'w.db',tmp_path/'a.db')
    app=AppTest.from_string('from modules.takip.talep_ilet import render\nrender()',default_timeout=15)
    for k,v in s.items():app.session_state[k]=v
    app.run()
    assert not app.exception
    app.selectbox(key='new_request_type').select(TIME_REQUEST)
    app.multiselect(key='request_locations').select('Ankara')
    app.checkbox(key='request_team_all').check()
    app.run()
    app.button(key='request_send').click().run()
    assert not app.exception
    assert len(refresh(s))==2


def test_exit_blocks_across_two_weeks_with_following_tuesday_off():
    people=[dict(emp(str(i),'akademi'),language='tr') for i in range(1,7)]
    r=rules()
    r['night'].update(weekly_pattern_enabled=True,weekly_pattern_hard=True,normal={'tr':1})
    result=generate_plan(people,demand(days=9,count=2,slots=range(1,49)),r,list(r['work_type']),DAY,DAY+timedelta(days=8),auto_night=True)
    by_day={(x['employee_id'],pd.Timestamp(x['date']).date()):x['shift_code'] for x in result['plan']}
    night={pd.Timestamp(x['date']).date():x['employee_id'] for x in result['plan'] if x['shift_code']=='GECE'}
    assert len(night)==9
    early,late=night[DAY+timedelta(days=1)],night[DAY+timedelta(days=4)]
    assert [by_day[early,DAY+timedelta(days=i)] for i in range(1,7)]==['GECE']*3+['OFF']*3
    assert [by_day[late,DAY+timedelta(days=i)] for i in range(9)]==['OFF']*4+['GECE']*4+['OFF']
    assert night[DAY+timedelta(days=8)]!=late
    monday=DAY+timedelta(days=7)
    previous=[x for x in result['plan'] if x['date']<str(monday)]
    follow=generate_plan(people,demand(start=monday,days=2,count=1,slots=range(1,49)),r,list(r['work_type']),
                         monday,monday+timedelta(days=1),history=previous,auto_night=True)
    assert [x['shift_code'] for x in follow['plan'] if x['employee_id']==late]==['GECE','OFF']


def test_capacity_and_support_ui():
    from ortak.varsayilan_kurallar import default_shift_rules
    s=state_for([dict(emp(),location='Ankara'),emp('2','dis_kaynak')])
    s['shift_rules']=default_shift_rules()
    app=AppTest.from_string('''import streamlit as st
from modules.vardiya_kurallari import render
from modules.vardiya_plani.olustur_kontrol_yayinla import daily_duties
render()
daily_duties(st.session_state, st.session_state["plan_ctx"], st.session_state["employees_cache"])
''',default_timeout=15)
    for k,v in s.items():app.session_state[k]=v
    app.run()
    assert not app.exception
    app.multiselect(key='line_languages_False').select('tr')
    app.multiselect(key='line_locations_False').select('Ankara')
    app.button(key='rules_apply').click().run()
    assert not app.exception
    app.multiselect(key='daily_support_'+str(DAY)).select('1')
    app.selectbox(key='daily_extra_'+str(DAY)).select('2')
    app.button(key='save_daily_duties').click().run()
    assert not app.exception
    saved=app.session_state['shift_rules']
    assert saved['call_capacity']['locations']=={'Ankara':False}
    assert saved['call_capacity']['languages']=={'tr':False}
    assert saved['support_days']=={str(DAY):['1']}
    assert saved['night']['extra_outsource']=={str(DAY):'2'}


def test_foreign_approval_ignores_other_languages_daily_duties():
    from ortak.yayin_onaylari import approval_signature
    s=state_for([dict(emp(),language='tr'),dict(emp('2','dis_kaynak'),language='en')])
    en=approval_signature(s,{'en'})
    tr=approval_signature(s,{'tr'})
    s['shift_rules']['support_days']={str(DAY):['1']}
    assert en==approval_signature(s,{'en'})
    assert tr!=approval_signature(s,{'tr'})
    s['shift_rules']['night']['extra_outsource']={str(DAY):'2'}
    assert en!=approval_signature(s,{'en'})


def test_batch_quota_is_atomic(tmp_path):
    s=make_state(tmp_path/'w.db',tmp_path/'a.db')
    s['shift_rules']['night'].update(allowed_work_types=['fulltime'],normal={'tr':1})
    s['shift_rules']['work_type']['fulltime']['night_allowed']=True
    with pytest.raises(ValueError,match='liste'):
        create_team_requests(s,dict(type='Gece Vardiyası Talebi',start_date=str(DAY)),['1','2'])
    assert not refresh(s)


@pytest.mark.parametrize('period,begin,finish',[('Sabah','08:00','17:00'),('Öğlen','13:00','22:00'),('Akşam','17:00','00:00')])
def test_period_starts_and_adjacent_midnight(period,begin,finish):
    req=dict(start_date=str(DAY),end_date=str(DAY),time_condition={'period':period})
    shift=row(start=begin,end=finish)
    assert respects(req,shift,bounds(shift))
    previous=row(day=DAY-timedelta(days=1),start='21:00',end='02:00')
    req['time_condition']={'avoid':['01:00','03:00']}
    assert not respects(req,previous,bounds(previous))


def test_foreign_manual_edits_survive_multiple_rebuilds():
    p=dict(emp(),language='en')
    s=state_for([p])
    s['foreign_language_plans']={'en':{'plan':[row(start='10:00',end='19:00',source='foreign_manual')]}}
    for _ in range(2):
        result=_build(s,'en',s['sp_staffing_result_df'])
        s['foreign_language_plans']['en']=result
        first=result['plan'][0]
        assert (first['source'],first['start'],first['end'])==('foreign_manual','10:00','19:00')
