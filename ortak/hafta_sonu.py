"""Hafta sonu sorumluluğu, tarih başına iki kesin vardiya ve bir sorumlu lider."""
import calendar
from datetime import date
from hashlib import sha256
from uuid import uuid4

from ortak.calisma_alani_deposu import connect, dumps, loads
from ortak.personel import get_people, planner_people
from ortak.planlama import REQUEST_CODES
from ortak.roller_ve_yetkiler import append_audit, require
from ortak.sabit_demo import history_rows

DUTIES = {'sabah': ('08:00', '17:00'), 'aksam': ('17:00', '00:00')}


def weekends(year, month):
    return [d for d in calendar.Calendar().itermonthdates(year, month)
            if d.month == month and d.weekday() >= 5]


def assignments(records, day):
    return [r for r in records if r.get('source') == 'weekend_owner' and r['date'] == str(day)]


def available(person, day):
    return (person.get('is_active', True)
            and (not person.get('employment_start') or str(person['employment_start'])[:10] <= str(day))
            and (not person.get('employment_end') or str(person['employment_end'])[:10] > str(day)))


def _conflicts(state, day, people, fixed):
    def check(record, reason):
        first = str(record.get('date') or record.get('start_date') or '')[:10]
        last = str(record.get('end_date') or first)[:10]
        if not first or not first <= day <= last:
            return
        who = str(record.get('employee_id') or record.get('employee') or record.get('created_by') or '')
        for p in people:
            if who and who in (str(p['employee_id']), p.get('username')):
                raise ValueError(f"{p['full_name']} için aynı gün {reason} var.")

    for row in fixed:
        check(row, 'kesin vardiya veya izin')
    for row in history_rows(state, day, day):
        check(row, 'yayımlanmış vardiya')
    for row in state.get('shift_overrides', []):
        check(row, 'kesin kayıt')
    requests = {r.get('id',i): r for i,r in enumerate(state.get('trk_requests', []))}
    for decision in state.get('plan_overrides', []):
        rid = decision.get('request_id')
        original = requests.get(rid) or decision.get('request') or decision
        requests[rid] = dict(original, status=decision.get('result'), queue='Closed')
    for req in requests.values():
        if req.get('queue') in ('TL','TL_SWAP','WFM') or req.get('status') not in ('Onaylandı','Uygulandı'):
            continue
        if req.get('type') in REQUEST_CODES:
            check(req, 'onaylı izin veya vardiya talebi')
        for row in req.get('resolved_assignments', []):
            check(row, 'onaylı değişiklik')


def save_weekend(state, day, leader=None, morning=None, evening=None, *, remove=False, expected=None):
    require(state, 'vardiya_degistir')
    if state['profile'].get('position') == 'agent':
        raise ValueError('Temsilciler hafta sonu listesinde yalnızca görüntüleme yapabilir.')
    day = date.fromisoformat(str(day))
    if day.weekday() < 5:
        raise ValueError('Cumartesi veya pazar gününü seçin.')
    day = day.isoformat()
    new = []
    if not remove:
        ids = [str(v) for v in (leader, morning, evening)]
        if len(set(ids)) != 3:
            raise ValueError('Sabah ve akşam için farklı temsilciler seçin.')
        directory = {str(r['employee_id']):r for r in get_people(state) if available(r, day)}
        planner_people(state)
        if any(directory.get(i, {}).get('position') != role for i, role in zip(ids, ('tl','agent','agent'))):
            raise ValueError('Bu tarihte aktif bir takım lideri ve iki temsilci seçin.')
        tl, am, pm = (directory[i] for i in ids)
        version = uuid4().hex
        for person, (duty, (start, end)) in zip((am, pm), DUTIES.items()):
            new.append(dict(id=f'weekend-{day}-{duty}', version=version, source='weekend_owner',
                            date=day, employee_id=str(person['employee_id']), full_name=person['full_name'],
                            shift_code='WORK', start=start, end=end, duty=duty,
                            leader_id=ids[0], leader_name=tl['full_name'],
                            note='Hafta sonu sorumlusu · '+tl['full_name']))

    # Başka bir oturumun kesin kayıtlarını ezmeden iki görevi birlikte değiştir.
    with connect(state['workspace_db_path']) as db:
        db.execute('BEGIN IMMEDIATE')
        snapshot = dict(state)
        for k in ('fixed_shift_records','published_shift_plan','shift_overrides','plan_overrides'):
            row = db.execute('SELECT payload FROM work_state WHERE key=?', (k,)).fetchone()
            if row:
                snapshot[k] = loads(row[0])
        records = snapshot.get('fixed_shift_records', [])
        previous = assignments(records, day)
        if (previous[0]['version'] if previous else None) != expected:
            raise ValueError('Bu günün görevi değişti. Listeyi yenileyip tekrar deneyin.')
        if remove and not previous:
            raise ValueError('Bu tarihte kaldırılacak görev yok.')
        remaining = [r for r in records if r not in previous]
        if new:
            requests = {r.get('id',i):r for i,r in enumerate(state.get('trk_requests', []))}
            for row in db.execute('SELECT id,payload FROM requests'):
                requests[row['id']] = loads(row['payload'])
            snapshot['trk_requests'] = list(requests.values())
            _conflicts(snapshot, day, (tl, am, pm), remaining)
        payload = dumps(remaining + new)
        db.execute("INSERT OR REPLACE INTO work_state(key,payload) VALUES('fixed_shift_records',?)", (payload,))
        append_audit(db, 'Hafta sonu sorumluluğu', state['profile'],
                     {'date':day, 'before':previous, 'after':new})
    state['fixed_shift_records'] = remaining + new
    state['workspace_baseline'] = {**state.get('workspace_baseline', {}),
                                   'fixed_shift_records':sha256(payload.encode()).hexdigest()}
