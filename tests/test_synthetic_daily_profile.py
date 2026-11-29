import pandas as pd

from ortak.sentetik_cagri import sample
from ortak.statu_kapasite_raporu import line_staff


def test_demo_week_totals_and_half_hour_shape():
    totals = []
    for day in pd.date_range('2026-11-09', periods=7):
        (_, total, _), rows = sample(day)
        counts = [calls for _, _, calls, _ in rows]
        assert len(counts) == 48 and sum(counts) == total
        assert counts[16:25] == sorted(counts[16:25])
        assert 24 <= counts.index(max(counts)) < 32
        assert counts[38:] == sorted(counts[38:], reverse=True)
        totals.append(total)
    assert totals == sorted(totals, reverse=True)
    assert 8500 <= totals[5] <= 9000
    assert 6300 <= totals[6] <= 6700


def test_one_person_stays_online_through_staggered_breaks():
    day = '2026-11-09'
    shifts = [dict(employee_id=i, date=day, shift_code='WORK', start='08:00', end='16:00') for i in ('a','b')]
    items = [dict(employee_id=i, kind='Mola', start=day+' '+a, end=day+' '+b)
             for i,a,b in [('a','10:00','10:10'),('b','10:10','10:20')]]
    report = line_staff(shifts,items,day)
    assert list(report.loc[day+' 10:00']) == [2,1]
    items[1]['start'] = day+' 10:05'
    assert line_staff(shifts,items,day).loc[day+' 10:00','Hatta kalan en az kişi'] == 0
