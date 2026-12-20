"""Personel özeti, mesai grubu ve hafta sonu kesin görevleri."""
from datetime import date
from pathlib import Path
import sqlite3
import tempfile
import unittest

from streamlit.testing.v1 import AppTest
from test_round5 import make_state
from test_planning import demand, rules, row
from modules.ajanda import _team
from modules.vardiya_plani.planlama_verileri import collect_inputs, validate_employees
from modules.vardiya_plani.vardiya_motoru import bounds, generate_plan
from ortak.calisma_alani_deposu import hydrate, put_request, save_keys
from ortak.hafta_sonu import assignments, save_weekend, weekends
from ortak.il_merkezleri import CITIES, city_name
from ortak.kurumsal_baglanti import normalize_person
from ortak.personel import personnel_summary
from ortak.personel_deposu import list_people
from ortak.personel_esleme import staff_record
from ortak.personel_grafikleri import city_table, map_svg, palette
from ortak.vardiya_gorunumu import shift_stats

DAY = date(2026,11,7)


class StaffTests(unittest.TestCase):
    def test_city_counts_and_dialects(self):
        self.assertEqual(len(CITIES),81)
        self.assertEqual(city_name('IGDIR'),'Iğdır')
        staff = [dict(location=c,language='tr',work_type='Chronos') for c in CITIES]
        staff += [dict(location='Izmir',language='İngilizce',work_type='Mavi'),
                  dict(location='İZMİR',language='ar',work_type='Turuncu')]
        summary = personnel_summary(staff)
        self.assertEqual(summary['work_type'],{'Chronos':81,'Mavi':1,'Turuncu':1})
        cities, languages = summary['city_languages'], summary['language']
        self.assertEqual(cities['İzmir'],{'tr':1,'en':1,'ar':1})
        self.assertEqual(map_svg(cities,languages).count('<title>'),81)
        self.assertEqual(city_table(cities,languages)['Toplam'].sum(),83)
        self.assertEqual(len(set(palette(15))),15)

    def test_source_groups(self):
        for name,group in [('CHRONOS','fulltime'),('AKADEMİ','akademi'),('Ulak','dis_kaynak'),
                           ('Teleperformance','dis_kaynak'),(' ','fulltime'),(None,'fulltime')]:
            person = normalize_person(dict(username='a',sicil_no='01',full_name='A',work_type='fulltime',
                                           calisma_turu=name,manager='Eski Yönetici'))
            self.assertEqual(validate_employees([person])[0]['work_type'],group)
            if group=='dis_kaynak':
                self.assertEqual(person['manager'],'Halil İbrahim Şahin')
                self.assertEqual(person['access_manager'],'Eski Yönetici')
        self.assertEqual(staff_record(dict(position='tl',work_type='dis_kaynak',manager='Y'))['manager'],'Y')

    def test_language_scope(self):
        from ortak.donem_kilitleri import planning_problem
        people = [dict(employee_id=str(i), username=f'u{i}', position='agent', full_name=f'Kişi {i}',
                       work_type='Chronos', language=lang) for i,lang in enumerate(('tr','en','ar','training','outbound','Almanca'))]
        s = dict(employees_cache=people, planning_languages={'tr':False,'en':True,'ar':False},
                 published_shift_plan=[row(eid='3',day=DAY)], plan_ctx=dict(start=DAY,end=DAY))
        self.assertEqual([p['language'] for p in collect_inputs(s)[0]], ['en'])
        self.assertIsNone(planning_problem(s))

    def test_categories(self):
        for name,code in [('DIŞ ARAMA','outbound'),('Eğitim','training'),('Diğer','other'),('Almanca','Almanca')]:
            self.assertEqual(staff_record({'Çağrı Dili':name})['language'],code)

    def test_untimed_labels_and_timed_training(self):
        labels=['C.İ','T.İ','FAZLA ÇA.','EĞİTİM','İSTİFA','EGITIM','FAZLA_CA']
        items=[dict(date=str(DAY),shift_code=c) for c in labels]
        stats=shift_stats(items,DAY,DAY)
        self.assertEqual((stats['total_hours'],stats['work_days']),(0,0))
        self.assertEqual(shift_stats([row(code='EĞİTİM',day=DAY)],DAY,DAY)['total_hours'],9)
        with self.assertRaises(ValueError):
            bounds(row(start='bozuk'))


class WeekendTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        self.state=make_state(root/'workspace.db',root/'auth.db')
        with sqlite3.connect(self.state['auth_db_path']) as db:
            db.execute("INSERT INTO employees(employee_id,full_name,position) VALUES(9,'Lead','tl')")
            db.execute("INSERT INTO users(username,password_hash,employee_id,is_active) VALUES('lead','!',9,1)")
            db.execute("UPDATE employees SET work_type_name='Ulak' WHERE employee_id=3")
        self.state['plan_ctx']={'start':DAY,'end':DAY}
        self.state['profile']={'position':'wfm','username':'p'}

    def test_directory_manager_does_not_expand_or_shrink_agenda(self):
        agent=next(p for p in list_people(self.state) if p['employee_id']==3)
        self.assertEqual(agent['manager'],'Halil İbrahim Şahin')
        self.assertEqual(agent['work_type'],'dis_kaynak')
        self.assertEqual(len(_team(self.state,dict(position='manager',full_name='Manager'))),3)

    def test_dates_and_same_person(self):
        self.assertEqual([d.day for d in weekends(2026,11)],[1,7,8,14,15,21,22,28,29])
        with self.assertRaisesRegex(ValueError,'farklı'):
            save_weekend(self.state,DAY,9,1,1)
        with self.assertRaisesRegex(ValueError,'Cumartesi'):
            save_weekend(self.state,date(2026,11,9),9,1,2)
        with self.assertRaisesRegex(ValueError,'lideri'):
            save_weekend(self.state,DAY,3,1,2)
        self.state['profile']['position']='agent'
        with self.assertRaisesRegex(ValueError,'yetkiniz'):
            save_weekend(self.state,DAY,9,1,2)

    def test_overlap_and_leave(self):
        s=self.state
        for field in ('fixed_shift_records','published_shift_plan','shift_overrides'):
            s[field]=[row(day=DAY)]
            with self.assertRaisesRegex(ValueError,'aynı gün'):
                save_weekend(s,DAY,9,1,2)
            s.pop(field)
        put_request(dict(id='leave',status='Onaylandı',queue='Closed',created_by='u2',
                         type='Yıllık İzin Talebi',start_date='2026-11-06',end_date='2026-11-08'),
                    path=s['workspace_db_path'])
        with self.assertRaisesRegex(ValueError,'onaylı izin'):
            save_weekend(s,DAY,9,1,2)

    def test_save_plan_edit_remove_without_changing_publication(self):
        s=self.state
        published=[row(eid='3',day=DAY)]
        s['published_shift_plan']=published
        save_keys(s)
        save_weekend(s,DAY,9,1,2)
        current={}
        hydrate(current,s['workspace_db_path'])
        pair=assignments(current['fixed_shift_records'],DAY)
        self.assertEqual([r['leader_id'] for r in pair],['9','9'])
        staff, fixed, history, _, issues = collect_inputs(s)
        self.assertFalse(issues)
        result=generate_plan(staff,demand(start=DAY,slots=range(17,49)),rules(),list(rules()['work_type']),
                             DAY,DAY,fixed=fixed,history=history,auto_fill=False)
        self.assertEqual([(r['employee_id'],r['start'],r['end'],r['source']) for r in result['plan'] if r['shift_code']=='WORK'],
                         [('1','08:00','17:00','fixed_external'),('2','17:00','00:00','fixed_external')])
        self.assertEqual(result['coverage']['Eksik'].sum(),0)
        version=pair[0]['version']
        save_weekend(s,DAY,9,2,1,expected=version)
        self.assertEqual(assignments(s['fixed_shift_records'],DAY)[0]['employee_id'],'2')
        with self.assertRaisesRegex(ValueError,'değişti'):
            save_weekend(s,DAY,remove=True,expected=version)
        save_weekend(s,DAY,remove=True,expected=s['fixed_shift_records'][0]['version'])
        hydrate(current,s['workspace_db_path'])
        self.assertEqual(current['fixed_shift_records'],[])
        self.assertEqual(current['published_shift_plan'],published)

    def test_weekend_ui(self):
        app=AppTest.from_string('from modules.tum_vardiyalar.hafta_sonu_sorumlu import render\nrender()')
        for k,v in self.state.items():
            app.session_state[k]=v
        app.run()
        self.assertFalse(app.exception)
        for widget, value in zip(app.selectbox[-3:],('9','1','2')):
            widget.select(value)
        app.run()
        app.button(key='weekend_save').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.session_state['fixed_shift_records']),2)
        app.button(key='weekend_remove').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.session_state['fixed_shift_records'])
