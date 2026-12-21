from datetime import timedelta
import pandas as pd
import pytest
from test_planning import DAY,demand,emp
from modules.vardiya_plani.vardiya_motoru import generate_plan
from ortak.varsayilan_kurallar import default_shift_rules
from ortak.erlang_gunluk import scenario


def test_weekly_night_slots_stay_with_two_people_even_when_more_available():
    rules=default_shift_rules()
    rules['night'].update(weekly_pattern_enabled=True,weekly_pattern_hard=True,normal={'tr':1,'en':0,'ar':0})
    people=[dict(emp(str(i),'akademi'),language='tr',sicil_no=str(i)) for i in range(1,7)]
    tuesday=DAY+timedelta(days=1)
    result=generate_plan(people,demand(start=tuesday,days=7,count=1,slots=range(1,49)),rules,list(rules['work_type']),tuesday,tuesday+timedelta(days=6),auto_night=True)
    table=pd.DataFrame(result['plan'])
    nights=table[table.shift_code=='GECE'].groupby('employee_id').size()
    assert sorted(nights.tolist())==[3,4]
    for eid,count in nights.items():
        off=table[(table.employee_id==eid)&(table.shift_code=='OFF')]
        expected={4,5,6} if count==3 else {1,2,3}
        assert expected <= {pd.Timestamp(d).weekday() for d in off.date}


def test_erlang_uses_original_team_after_language_deduction():
    frame=pd.DataFrame([{'Planlanan Agent':8,'Net Agent':6,'Toplam brüt ihtiyaç':12,'Toplam net ihtiyaç':10,'Tahmin Çağrı':48,'AHT (sn)':300,'Hedef süre (sn)':20}])
    values=scenario(frame)
    assert values['occ']==pytest.approx(80)
    assert values['busy']+values['ready']+values['secondary']==values['planned']==360
