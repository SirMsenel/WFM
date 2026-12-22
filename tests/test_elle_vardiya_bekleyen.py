"""Çağrı kapasitesinden hariç tutulan personel ve yeni statü varsayılanları."""
from datetime import timedelta
import unittest

from test_planning import DAY, demand, emp, rules, row
from modules.vardiya_plani.vardiya_motoru import generate_plan, bounds
from ortak.vardiya_kosullari import manual_pending


def plan_for(fixed=(), days=3):
    r = rules()
    r['call_capacity'] = {'people': {'2': False}}
    people = [emp('1'), emp('2')]
    return generate_plan(people, demand(days=days, count=1), r, ['fulltime', 'akademi', 'dis_kaynak'],
                         DAY, DAY+timedelta(days=days-1), fixed=list(fixed))


class ManualPendingTests(unittest.TestCase):
    def test_excluded_person_gets_no_automatic_work_only_pending_days(self):
        result = plan_for()
        mine = [x for x in result['plan'] if x['employee_id'] == '2']
        self.assertFalse(any(bounds(x) for x in mine))
        pending = manual_pending(result['plan'])
        self.assertTrue(pending)
        self.assertTrue(all(p['employee_id'] == '2' and p['shift_code'] == 'OFF' for p in pending))
        self.assertTrue(any('elle vardiya bekleniyor' in i['Sorun'] for i in result['issues']))

    def test_manual_entry_clears_pending_day(self):
        before = {p['date'] for p in manual_pending(plan_for()['plan'])}
        day = sorted(before)[0]
        after = plan_for([row('2', day=day, start='09:00', end='18:00')])
        self.assertNotIn(day, {p['date'] for p in manual_pending(after['plan'])})
        entry = next(x for x in after['plan'] if x['employee_id'] == '2' and x['date'] == day)
        self.assertEqual((entry['start'], entry['end'], entry.get('call_capacity')), ('09:00', '18:00', False))

    def test_publication_is_blocked_while_manual_days_are_pending(self):
        from ortak.yayin_servisi import publish_plan
        result = plan_for()
        result.update(staff=[emp('1'), emp('2')], period={'start': str(DAY), 'end': str(DAY+timedelta(days=2))})
        with self.assertRaisesRegex(ValueError, 'elle vardiya girilmedi'):
            publish_plan({'planning_languages': {'tr': True}}, result)

    def test_calendar_marks_pending_day(self):
        from ortak.planlama import calendar_grid
        result = plan_for(days=1)
        grid = calendar_grid({'staff': [emp('1'), emp('2')], 'source_rows': result['plan'], 'exam_keys': set()},
                             {'start': DAY, 'end': DAY})
        cells = grid[grid.Personel == 'Person 2'].iloc[0].tolist()
        self.assertTrue(any('Elle vardiya bekliyor' in str(c) for c in cells))


class StatusDefaultTests(unittest.TestCase):
    def test_break_and_meal_defaults(self):
        from ortak.statuler import defaults
        from ortak.statu_planlayici import allowance
        groups = defaults()['groups']
        for group in groups.values():
            # 0 ≤ s < 3 : 20 · 3 ≤ s ≤ 5 : 30 · 5 < s < 7 : 35 · 7 ≤ s ≤ 9 : 40 · 9 < s : 50
            self.assertEqual([allowance(group, h) for h in (2, 3, 4, 5, 6, 7, 8, 9, 9.5)],
                             [20, 30, 30, 30, 35, 40, 40, 40, 50])
        self.assertEqual((groups['fulltime']['meal_minutes'], groups['fulltime']['meal_day_overrides']),
                         (60, [{'weekdays': [4], 'minutes': 90}]))
        self.assertEqual((groups['dis_kaynak']['meal_minutes'], groups['dis_kaynak']['meal_day_overrides']),
                         (30, [{'weekdays': [4], 'minutes': 75}]))
        self.assertTrue(groups['akademi']['meal_disabled'])

    def test_break_rule_problems_find_gap_and_overlap(self):
        from ortak.statuler import BREAK_RULES, break_rule_problems
        self.assertEqual(break_rule_problems([dict(r) for r in BREAK_RULES]), [])
        gap = [dict(r) for r in BREAK_RULES]; gap[1]['max_inclusive'] = False
        self.assertIn('5 saatlik vardiya hiçbir satıra girmiyor', break_rule_problems(gap)[0])
        overlap = [dict(r) for r in BREAK_RULES]; overlap[3]['min_inclusive'] = False; overlap[2]['max_inclusive'] = True
        self.assertEqual(break_rule_problems(overlap), [])  # 7 bu kez üstteki satıra geçti
        overlap[3]['min_inclusive'] = True
        self.assertIn('çakışıyor', break_rule_problems(overlap)[0])
        # Dahil/hariç alanı olmayan eski kayıtlar: alt sınır hariç, üst sınır dahil.
        old = [{'min_hours': 0, 'max_hours': 3.5, 'minutes': 15}, {'min_hours': 3.5, 'max_hours': 24, 'minutes': 30}]
        self.assertEqual(break_rule_problems(old), [])


if __name__ == '__main__':
    unittest.main()
