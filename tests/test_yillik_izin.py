import unittest
from datetime import date
from ortak.yillik_izin import entitlement


class AnnualLeaveTests(unittest.TestCase):
    def test_default_tiers_follow_service_years(self):
        s={}
        self.assertEqual(entitlement(s,'2026-03-01',date(2026,11,16))['days'],0)
        first=entitlement(s,'2026-03-01',date(2026,11,16));self.assertEqual((first['next_date'],first['next_days']),(date(2027,3,1),14))
        self.assertEqual(entitlement(s,'2024-03-01',date(2026,11,16))['days'],14)
        self.assertEqual(entitlement(s,'2020-03-01',date(2026,11,16))['days'],20)
        self.assertEqual(entitlement(s,'2010-03-01',date(2026,11,16))['days'],26)

    def test_rules_from_shift_rules_and_leave_year(self):
        s={'shift_rules':{'annual_leave':{'min_service_years':0,'tiers':[{'years':0,'days':10},{'years':2,'days':18}]}}}
        info=entitlement(s,'2025-06-10',date(2026,11,16))
        self.assertEqual(info['days'],10);self.assertEqual((info['period_start'],info['period_end']),(date(2026,6,10),date(2027,6,10)))
        self.assertIsNone(entitlement(s,None,date(2026,11,16)))

    def test_shift_rules_screen_shows_annual_leave_card(self):
        from streamlit.testing.v1 import AppTest
        from ortak.ornek_veri import default_shift_rules
        at=AppTest.from_string('from modules.yillik_izin_kurallari import render\nrender()',default_timeout=30)
        at.session_state['shift_rules']=default_shift_rules();at.run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.data_editor),3)  # her kaynak grubunun kendi kademe tablosu
        self.assertTrue(any('Kullanım kriterleri' in m.value for m in at.markdown))


if __name__=='__main__':unittest.main()


class AnnualLeaveGroupRuleTests(unittest.TestCase):
    def test_groups_have_own_entitlement_and_usage_criteria(self):
        from ortak.yillik_izin import rules,request_problem
        s={'shift_rules':{'annual_leave':{'groups':{'dis_kaynak':{'tiers':[{'years':1,'days':10}],'max_days_per_request':5,'notice_days':7}}}},'workspace_db_path':':memory:'}
        self.assertEqual(entitlement(s,'2024-03-01',date(2026,11,16),'dis_kaynak')['days'],10)
        self.assertEqual(entitlement(s,'2024-03-01',date(2026,11,16),'fulltime')['days'],14)
        outsource={'employee_id':'x','work_type':'dis_kaynak','employment_start':'2024-03-01'}
        self.assertIn('en fazla 5',request_problem(s,outsource,'2026-12-01','2026-12-07',date(2026,11,16)))
        self.assertIn('7 gün önceden',request_problem(s,outsource,'2026-11-18','2026-11-19',date(2026,11,16)))

    def test_old_single_table_applies_to_every_group(self):
        from ortak.yillik_izin import rules
        s={'shift_rules':{'annual_leave':{'min_service_years':2,'tiers':[{'years':2,'days':16}]}}}
        self.assertEqual({rules(s,g)['tiers'][0]['days'] for g in ('fulltime','akademi','dis_kaynak')},{16})
