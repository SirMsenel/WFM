"""Yabancı dil kuralları, toplu güncelleme, ulaşım ve kapasite sayımı."""
import unittest
from datetime import datetime, time, timedelta

import pandas as pd
from streamlit.testing.v1 import AppTest
from test_planning import DAY, demand, emp
from ortak.varsayilan_kurallar import default_shift_rules
from modules.takip.ders_programi import clean_schedule
from modules.vardiya_plani.planlama_verileri import collect_inputs
from modules.vardiya_plani.vardiya_motoru import generate_plan
from modules.vardiya_plani.yabanci_dil_plani import _apply_changes, _build, bulk_changes, reset_plan
from ortak.eksik_aksiyonlari import rule_badge
from ortak.planlama_gorunumu import headcount


def state_for(people, days=7, count=1):
    rules = default_shift_rules()
    rules['night']['enabled'] = False
    rules['work_type']['fulltime'].update(min_off_days=2, preferred_off_days=[5,6])
    rules['work_type']['akademi']['min_off_days'] = 1
    end = DAY+timedelta(days=days-1)
    need = demand(days=days,count=count,slots=range(1,49))
    need.loc[need.Slot<17,'Planlanan Agent'] = 0
    return {'employees_cache':people,'shift_rules':rules,'plan_ctx':{'start':DAY,'end':end},'plan_ctx_confirmed':True,
            'plan_group_priority':list(rules['work_type']),'planning_languages':{'tr':True,'en':False,'ar':False},
            'draft_shift_plan':[],'fixed_shift_records':[],'shift_overrides':[],'published_shift_plan':[],'trk_requests':[],
            'group_hour_targets':[],'status_rules':{'enabled':False},'sp_staffing_result_df':need,'language_demands':{'en':need}}


def team(fulltime=5, academy=8):
    groups = ['fulltime']*fulltime+['akademi']*academy
    return [dict(emp(str(i),g),language='en') for i,g in enumerate(groups,1)]


class ForeignRules(unittest.TestCase):
    def test_minimum_two_active_between_eight_and_midnight(self):
        s = state_for(team())
        result = _build(s,'en',s['language_demands']['en'])
        window = result['coverage'][result['coverage'].Slot.between(17,48)]
        self.assertGreaterEqual(window.Atanan.min(),2)
        self.assertFalse([i for i in result['issues'] if 'Yabancı dil kuralı' in i['Sorun']])
        # Gece saatlerine kural uygulanmaz.
        self.assertEqual(result['coverage'][result['coverage'].Slot<7]['İhtiyaç'].sum(),0)

    def test_missing_people_is_reported_as_hard_rule(self):
        s = state_for(team(1,0),days=1)
        result = _build(s,'en',s['language_demands']['en'])
        found = [i for i in result['issues'] if 'Yabancı dil kuralı' in i['Sorun']]
        self.assertEqual([i['severity'] for i in found],['error'])

    def test_preferred_off_days_are_not_added_twice(self):
        s = state_for(team())
        result = _build(s,'en',s['language_demands']['en'])
        for eid in map(str,range(1,6)):
            off = sorted(r['date'] for r in result['plan'] if r['employee_id']==eid and r['shift_code']=='OFF')
            self.assertEqual([pd.Timestamp(d).weekday() for d in off],[5,6])

    def test_off_count_comes_from_group_rule_in_every_language(self):
        # İhtiyaç bir kişiyle dolsa da herkes grubunun kuralındaki kadar OFF yapar.
        people = [dict(p,language='tr') for p in team(3,2)]+[dict(emp('6','dis_kaynak'),language='tr')]
        s = state_for(people)
        s['shift_rules']['work_type']['dis_kaynak']['min_off_days'] = 1
        s['shift_rules']['work_type']['akademi']['min_off_days'] = 3
        staff,fixed,history,unavailable,_ = collect_inputs(s)
        plan = generate_plan(staff,s['sp_staffing_result_df'],s['shift_rules'],s['plan_group_priority'],DAY,s['plan_ctx']['end'],
                             fixed=fixed,history=history,unavailable=unavailable)['plan']
        off = {p['employee_id']:sum(r['shift_code']=='OFF' for r in plan if r['employee_id']==str(p['employee_id'])) for p in people}
        self.assertEqual([off[p['employee_id']] for p in people],[2,2,2,3,3,1])
        # Dönemin son gecesi, ihtiyacı bilinmeyen ertesi güne taşılmaz.
        last = [r for r in plan if r['date']==str(s['plan_ctx']['end']) and r['start']]
        self.assertTrue(all(r['end']=='00:00' or r['end']>r['start'] for r in last))

    def test_bulk_update_skips_locked_rows_and_reset_keeps_need(self):
        s = state_for(team(2,2),days=2)
        s['draft_shift_plan'] = [dict(employee_id='1',date=str(DAY),shift_code='WORK',start='08:00',end='17:00',source='manual_single')]
        plan = _build(s,'en',s['language_demands']['en'])
        s['foreign_language_plans'] = {'en':plan,'ar':{'plan':[]}}
        days = [str(DAY),str(DAY+timedelta(days=1))]
        changes,locked = bulk_changes(plan,['1','2'],days,'WORK','10:00','19:00')
        self.assertEqual((len(changes),locked),(3,1))
        _apply_changes(s,'en',plan,s['language_demands']['en'],changes)
        rows = {(r['employee_id'],r['date']):r for r in s['foreign_language_plans']['en']['plan']}
        self.assertEqual([rows[c['employee_id'],c['date']]['start'] for c in changes],['10:00']*3)
        self.assertEqual(rows['1',days[0]]['start'],'08:00')
        s.update(foreign_language_transferred_ids={'en':['1'],'ar':['9']},foreign_language_reserved_ids={'en':['1']})
        reset_plan(s,'en')
        self.assertEqual(list(s['foreign_language_plans']),['ar'])
        self.assertEqual(s['foreign_language_transferred_ids'],{'ar':['9']})
        self.assertIn('en',s['language_demands'])
        self.assertEqual(len(s['draft_shift_plan']),1)

    def test_bulk_and_reset_buttons_work_on_screen(self):
        s = state_for(team(2,2),days=2)
        app = AppTest.from_string('from modules.vardiya_plani.yabanci_dil_plani import render\nrender()',default_timeout=30)
        for k,v in s.items():app.session_state[k]=v
        app.run().button(key='foreign_generate_en').click().run()
        self.assertFalse(app.exception)
        app.multiselect(key='foreign_bulk_en_groups').select('fulltime').run()
        app.multiselect(key='foreign_bulk_en_days_'+str(DAY)).select(str(DAY)).run()
        app.button(key='foreign_bulk_en_apply').click().run()
        self.assertFalse(app.exception)
        rows = [r for r in app.session_state['foreign_language_plans']['en']['plan'] if r['source']=='foreign_manual']
        self.assertEqual({(r['employee_id'],r['start'],r['end']) for r in rows},{('1','08:00','17:00'),('2','08:00','17:00')})
        app.button(key='foreign_reset_en').click().run()
        self.assertFalse(app.exception)
        self.assertNotIn('en',app.session_state['foreign_language_plans'])

    def test_rule_screen_saves_foreign_section(self):
        s = state_for(team(1,1))
        app = AppTest.from_string('from modules.vardiya_kurallari import render\nrender()',default_timeout=30)
        for k,v in s.items():app.session_state[k]=v
        app.run()
        app.number_input(key='foreign_min_active').set_value(3)
        app.button(key='rules_apply').click().run()
        self.assertFalse(app.exception)
        saved = app.session_state['shift_rules']['foreign_language']
        self.assertEqual((saved['min_active'],saved['min_start'],saved['min_end']),(3,'08:00','00:00'))


class SchoolTravel(unittest.TestCase):
    def blocks(self, transport):
        s = state_for([dict(emp('1','akademi'),language='tr')],days=1)
        s['acad_schedules'] = {'u1':{'2026-Güz':{'Saat':['14:00-16:00'],'Pazartesi':['Ders']}}}
        s['academic_transport'] = {'u1':transport} if transport else {}
        return collect_inputs(s)[3]['1']

    def test_office_to_school_time_is_reserved_before_class(self):
        def at(hour,minute=0):return datetime.combine(DAY,time(hour,minute))
        self.assertIn((at(12),at(14)),self.blocks({'travel':True,'travel_hours':1,'to_school_hours':2}))
        # Alanı olmayan eski kayıt dönüş süresini kullanır.
        self.assertIn((at(13),at(14)),self.blocks({'travel':True,'travel_hours':1}))
        # Ulaşım sorunu girilmediyse yalnızca ders saati kapalıdır.
        for transport in (None,{'travel':False,'travel_hours':0,'dorm':False}):
            self.assertEqual(self.blocks(transport),[(at(14),at(16))])

    def test_schedule_accepts_unlimited_rows_and_explains_bad_time(self):
        rows = [{'Saat':f'{h}:00–{h+1}:00','Pazartesi':'Ders','Salı':None} for h in range(8,20)]
        cleaned = clean_schedule(pd.DataFrame(rows+[{'Saat':None,'Pazartesi':None,'Salı':None}]))
        self.assertEqual(len(cleaned),12)
        self.assertEqual(cleaned.iloc[0]['Saat'],'08:00-09:00')
        with self.assertRaisesRegex(ValueError,'2. satırda'):
            clean_schedule(pd.DataFrame([rows[0],{'Saat':'sabah','Pazartesi':'Ders'}]))

    def test_student_saves_more_than_six_rows(self):
        s = state_for([emp('1','akademi')])
        s['profile'] = dict(s['employees_cache'][0])
        s['acad_schedules'] = {'u1':{'2026-Bahar':{'Saat':[f'{h:02d}:00-{h+1:02d}:00' for h in range(8,18)],'Pazartesi':['Ders']*10}}}
        app = AppTest.from_string('from modules.takip.ders_programi import render\nrender()',default_timeout=30)
        for k,v in s.items():app.session_state[k]=v
        app.run()
        self.assertFalse(app.exception)
        app.button(key='save_bahar_2026-Bahar').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.session_state['acad_schedules']['u1']['2026-Bahar']['Saat']),10)

    def test_transport_form_asks_office_to_school_only_with_travel(self):
        s = state_for([emp('1','akademi')])
        s['profile'] = dict(s['employees_cache'][0])
        s['academic_transport'] = {'u1':{'travel':True,'travel_hours':1.5,'dorm':False}}
        app = AppTest.from_string('from modules.takip.ders_programi import render\nrender()',default_timeout=30)
        for k,v in s.items():app.session_state[k]=v
        app.run()
        self.assertFalse(app.exception)
        # Eski kayıtta alan yoksa dönüş süresi önerilir.
        self.assertEqual(app.number_input(key='travel_to_school_hours').value,1.5)


class TimeCondition(unittest.TestCase):
    def test_midnight_exit_is_later_than_evening_limit(self):
        from modules.vardiya_plani.vardiya_motoru import bounds
        from ortak.vardiya_kosullari import respects
        def ok(start,end,op,value):
            row = dict(date=str(DAY),shift_code='WORK',start=start,end=end)
            req = dict(start_date=str(DAY),end_date=str(DAY),time_condition={'end':[op,value]})
            return respects(req,row,bounds(row))
        self.assertFalse(ok('14:00','00:00','≤','18:00'))
        self.assertFalse(ok('20:00','03:00','≤','18:00'))
        self.assertTrue(ok('08:00','18:00','≤','18:00'))
        self.assertTrue(ok('14:00','00:00','≤','00:00'))
        self.assertTrue(ok('08:00','17:00','≤','02:00'))
        self.assertFalse(ok('20:00','03:00','≤','02:00'))


class ManualAndCards(unittest.TestCase):
    def test_manual_finish_follows_rule_maximum(self):
        s = state_for([emp('1','fulltime'),emp('2','akademi')],days=1)
        app = AppTest.from_string('from modules.vardiya_plani.vardiya_saatleri import render\nrender()',default_timeout=30)
        for k,v in {**s,'profile':{'position':'wfm'}}.items():app.session_state[k]=v
        app.run()
        app.multiselect(key='manual_people_v2').select('1').run()
        app.radio(key='manual_timing').set_value('Başlangıç ve bitişi seç').run()
        self.assertFalse(app.exception)
        self.assertEqual(app.time_input(key='manual_finish_WORK').value,time(17))
        app.time_input(key='manual_begin_WORK').set_value(time(10)).run()
        self.assertEqual(app.time_input(key='manual_finish_WORK').value,time(19))
        app.multiselect(key='manual_people_v2').select('2').run()
        self.assertEqual(app.time_input(key='manual_finish_WORK').value,time(17))
        app.time_input(key='manual_finish_WORK').set_value(time(16)).run()
        self.assertEqual(app.time_input(key='manual_finish_WORK').value,time(16))

    def test_headcount_adds_up_and_badges_differ(self):
        work = dict(date=str(DAY),shift_code='WORK',start='08:00',end='17:00')
        result = {'staff':[emp(str(i)) for i in range(1,5)],'plan':[
            dict(work,employee_id='1'),dict(work,employee_id='2',call_capacity=False),
            dict(work,employee_id='3',support=True,call_capacity=False),
            dict(employee_id='4',date=str(DAY),shift_code='OFF',start=None,end=None)]}
        included,excluded = headcount(result)
        self.assertEqual(included,['1'])
        self.assertEqual(excluded,{'2':'Çağrı kapasitesine sayılmıyor','3':'Çağrı kapasitesine sayılmıyor','4':'Vardiya yazılmadı'})
        self.assertIn('#17653f',rule_badge('Kurallara uygun'))
        self.assertIn('#a32a21',rule_badge('Kural dışı · onay gerekli'))


if __name__ == '__main__':
    unittest.main()
