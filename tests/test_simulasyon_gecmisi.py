import unittest
import pandas as pd
from ortak.simulasyon_gecmisi import daily_frame,call_levels,required_people,scenario_matrix,TABLE_COLUMNS


class SimulationHistoryTests(unittest.TestCase):
    def test_daily_frame_counts_roster_and_ratios(self):
        calls=pd.DataFrame({'tarih':['2026-11-02'],'cagri_sayisi':[100],'answered_target':[80],'aht_sec':[300],'answered':[100]})
        interval=pd.DataFrame({'tarih':pd.to_datetime(['2026-11-02 09:00','2026-11-02 09:30']),'cagri_sayisi':[50,50],'answered':[50,50],'aht_sec':[300,300],'staffed':[10,10]})
        roster=[{'date':'2026-11-02','employee_id':'1','shift_code':'WORK','start':'09:00','end':'17:00'},
                {'date':'2026-11-02','employee_id':'2','shift_code':'OFF','start':None,'end':None},
                {'date':'2026-11-02','employee_id':'3','shift_code':'RAPOR','start':None,'end':None},
                {'date':'2026-11-02','employee_id':'4','shift_code':'EVLILIK_IZNI','start':None,'end':None}]
        people=[{'employee_id':'5','position':'agent','employment_end':'2026-11-02'}]
        row=daily_frame(calls,interval,roster,people,'2026-11-02','2026-11-02').iloc[0]
        self.assertEqual(list(daily_frame(calls,interval,roster,people,'2026-11-02','2026-11-02')[TABLE_COLUMNS].columns),TABLE_COLUMNS)
        self.assertEqual((row['Gün'],row['Çalışan personel'],row['OFF'],row['Rapor'],row['Diğer kullanımlar'],row['İstifa'],row['Total personel']),('Pazartesi',1,1,1,1,1,4))
        self.assertAlmostEqual(row['Servis seviyesi (%)'],80)
        self.assertAlmostEqual(row['Doluluk (%)'],100*(100*300/3600)/10)
        self.assertTrue(pd.isna(row['Verimlilik (%)']))  # 10 saat hatta, 8 saat plan: plan eksik sayılır

    def test_scenario_rows_follow_deviation_and_columns_follow_occupancy(self):
        self.assertEqual(call_levels(300000,3.3),[280000,290000,300000,310000,320000])
        self.assertGreater(required_people(300000,300,75,30,180),required_people(300000,300,90,30,180))
        matrix,hours=scenario_matrix({'calls':300000,'cv':3.3,'aht':300,'shrink':30,'sl':80,'seconds':20,'peak_share':.002,
                                      'groups':[{'Mevcut personel':10,'Günlük çalışma (saat)':9,'Aylık çalışma günü':20}]})
        self.assertEqual(hours,180);self.assertEqual(len(matrix),5)
        self.assertTrue((matrix[75]>=matrix[90]).all() and matrix[80].is_monotonic_increasing)


if __name__=='__main__':unittest.main()


class SimulationActionReportTests(unittest.TestCase):
    def test_action_with_report_is_saved_and_explains_the_gap(self):
        import tempfile,os
        from ortak.simulasyon_gecmisi import action_report,report_lines
        from ortak.simulasyon_aksiyonlari import submit,list_actions
        p={'month':'2026-12','calls':300000,'cv':3.3,'aht':300,'shrink':30,'sl':80,'seconds':20,'peak_share':.002,'attrition':1.,
           'groups':[{'Mevcut personel':100,'Günlük çalışma (saat)':9,'Aylık çalışma günü':20}]}
        matrix,_=scenario_matrix(p)
        report=action_report(p,matrix,99,1,85)
        self.assertEqual(report['hire'],max(0,report['need']-99))
        headline,lines,advice=report_lines(report)
        self.assertIn('Ara 2026',headline);self.assertEqual(len(lines),6)
        with tempfile.TemporaryDirectory() as folder:
            state={'workspace_db_path':os.path.join(folder,'w.db'),'profile':{'position':'moderator','username':'m'}}
            records=matrix.assign(Ay='2026-12').to_dict('records')  # sayı ve yazı anahtarları karışık
            ident=submit(state,'2026-12','Personel alım önerisi','test',records,report=report)
            saved=list_actions(state)[0]
            self.assertEqual(saved['id'],ident);self.assertEqual(saved['report']['need'],report['need'])
