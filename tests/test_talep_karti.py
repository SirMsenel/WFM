"""Takım liderinde biten talepler ve vardiya içeren taleplerde öncesi/sonrası kartı."""
import tempfile,unittest
from pathlib import Path
from datetime import timedelta
from test_round5 import make_state
from test_planning import DAY,row
from ortak.calisma_alani_deposu import save_keys
from ortak.talep_servisi import create_request,act,ends_at_tl
from ortak.talep_karti import html,label


class TeamLeadFinalTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();path=Path(self.temp.name);self.s=make_state(path/'w.db',path/'auth.db')
 def tearDown(self):self.temp.cleanup()
 def agent(self):self.s['profile']={'position':'agent','employee_id':'1','username':'u1','full_name':'Person A','team_lead':'Lead'}
 def test_cross_team_swap_is_applied_by_the_last_team_lead(self):
  self.s['published_shift_plan']=[row('1',DAY,'OFF',None,None),row('2',DAY,'WORK','08:00','17:00'),row('1',DAY+timedelta(days=1),'WORK','08:00','17:00'),row('2',DAY+timedelta(days=1),'OFF',None,None)]
  self.s['employees_cache'][1]['team_lead']='Other';save_keys(self.s);self.agent()
  req=create_request(self.s,{'type':'Vardiya Değişim Talebi','start_date':str(DAY),'end_date':str(DAY+timedelta(days=1)),'targets':[self.s['employees_cache'][1]],'note':'OFF değişimi','swap_dates':[str(DAY),str(DAY+timedelta(days=1))]})
  cards=html(self.s,req);self.assertIn('Talep edilen vardiya',cards);self.assertNotIn('Öncesi',cards);self.assertIn('08:00 – 17:00',cards);self.assertIn('Karşı taraf',cards)
  self.s['profile']={'position':'tl','username':'lead','full_name':'Lead'};req=act(self.s,req,'forward')
  self.assertEqual(req['queue'],'TL_SWAP')
  self.s['profile']={'position':'tl','username':'other','full_name':'Other'};req=act(self.s,req,'forward')
  self.assertEqual((req['status'],req['queue']),('Uygulandı','Closed'))
  plan={(r['employee_id'],r['date']):r for r in self.s['published_shift_plan']}
  self.assertEqual(plan[('1',str(DAY))]['shift_code'],'WORK');self.assertEqual(plan[('2',str(DAY))]['shift_code'],'OFF')
 def test_annual_leave_ends_at_team_lead_only_up_to_day_limit(self):
  self.s['shift_rules'].setdefault('request_routing',{})['tl_annual_leave_max_days']=2
  short={'type':'Yıllık İzin Talebi','start_date':str(DAY),'end_date':str(DAY+timedelta(days=1))}
  long={'type':'Yıllık İzin Talebi','start_date':str(DAY),'end_date':str(DAY+timedelta(days=2))}
  self.assertTrue(ends_at_tl(self.s,short));self.assertFalse(ends_at_tl(self.s,long))
  self.assertTrue(ends_at_tl(self.s,{'type':'Gece Vardiyası Talebi'}));self.assertFalse(ends_at_tl(self.s,{'type':'Mesai Talebi'}))
 def test_requested_shift_shows_current_plan_and_requested_hours(self):
  self.s['published_shift_plan']=[row('1',DAY,'WORK','08:00','17:00')]
  req={'type':'Vardiya Talebi','employee_id':'1','created_by_name':'Person A','start_date':str(DAY),'end_date':str(DAY),'overtime_start':'12:00','overtime_end':'21:00'}
  cards=html(self.s,req);self.assertNotIn('08:00 – 17:00',cards);self.assertIn('12:00 – 21:00',cards);self.assertIn('1 kişi · 1 gün',cards);self.assertNotIn('Öncesi',cards)
  self.assertEqual(label({'shift_code':'GECE','start':'00:00','end':'08:00'}),('Gece · 00:00 – 08:00','8 saat'))
  self.assertEqual(label(None)[0],'Plan yok');self.assertEqual(html(self.s,{'type':'Genel Talep'}),'')


if __name__=='__main__':unittest.main()
