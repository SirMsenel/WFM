"""Sentetik geçmiş 01.01.2026'dan uygulamanın açıldığı güne kadar uzatılır. Kullanıcı planlarını ezmez."""
from ortak.demo_zamani import historical_end
from datetime import date,timedelta,datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import sqlite3,random,math
import pandas as pd
from ortak.calisma_alani_deposu import connect,dumps,loads
from ortak.personel_deposu import auth_path,ensure_identity
END=datetime.now(ZoneInfo('Europe/Istanbul')).date()-timedelta(days=1)


def directory(state=None):
    from ortak.calisma_modu import demo_enabled
    if not demo_enabled():return
    path=auth_path(state);ensure_identity(path)
    with sqlite3.connect(path) as db:
        if not db.execute("SELECT 1 FROM users WHERE username='moderator'").fetchone():return
        db.execute('CREATE TABLE IF NOT EXISTS demo_migrations(version TEXT PRIMARY KEY)')
        phase8=bool(db.execute("SELECT 1 FROM demo_migrations WHERE version='phase8'").fetchone())
        if phase8:
            if not db.execute("SELECT 1 FROM demo_migrations WHERE version='phase9_languages'").fetchone():
                _balance_demo_languages(db)
                db.execute("INSERT INTO demo_migrations VALUES('phase9_languages')")
            _set_roster_mix(db)
            return
        from passlib.context import CryptContext
        hashed=CryptContext(schemes=['pbkdf2_sha256']).hash('1234');rng=random.Random(20261109)
        companies=['Ulak','Teleperformance','Assistt','Müşteri Çözümleri AŞ']
        staff=db.execute('SELECT employee_id,company,employment_start FROM employees').fetchall()
        for eid,company,start in staff:
            db.execute('UPDATE employees SET company=?,employment_start=?,gender=COALESCE(gender,?) WHERE employee_id=?',(company or rng.choice(companies),start or str(date(2026,1,1)+timedelta(days=0 if eid<35 else rng.randrange(260))),rng.choice(['Kadın','Erkek']),eid))
        lead=db.execute("SELECT full_name,manager FROM employees WHERE position='tl' LIMIT 1").fetchone()
        for i in range(60):
            username=f'dis_kaynak_ornek_{i+1:02d}'
            if db.execute('SELECT 1 FROM users WHERE username=?',(username,)).fetchone():continue
            start=date(2026,1,1)+timedelta(days=rng.randrange(230));end=start+timedelta(days=rng.randrange(35,75)) if i<14 else None
            eid=db.execute('INSERT INTO employees(full_name,team_lead,manager,location,work_type,position,language,sicil_no,company,employment_start,employment_end,gender) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(f'Dış Kaynak Örnek {i+1:02d}',lead[0] if lead else '',lead[1] if lead else '',rng.choice(['Ankara','İstanbul','Rize','Adana','Diyarbakır']),'dis_kaynak','agent',rng.choice(['tr','tr','tr','en','ar']),f'DEMO7-{i+1:04d}',rng.choice(companies),str(start),str(end) if end else None,rng.choice(['Kadın','Erkek']))).lastrowid
            db.execute('INSERT INTO users(username,password_hash,employee_id,is_active) VALUES(?,?,?,?)',(username,hashed,eid,0 if end else 1))
        for username,name,role in [('planlama2','İkinci Planlamacı','wfm'),('planlama3','Üçüncü Planlamacı','wfm'),('planlama_yoneticisi','Planlama Yöneticisi','planning_manager')]:
            if db.execute('SELECT 1 FROM users WHERE username=?',(username,)).fetchone():continue
            eid=db.execute('INSERT INTO employees(full_name,position,work_type,language,location,sicil_no,company,employment_start) VALUES(?,?,?,?,?,?,?,?)',(name,role,'yonetim','tr','Ankara','DEMO7-'+username,'Ulak','2026-01-01')).lastrowid
            db.execute('INSERT INTO users(username,password_hash,employee_id,is_active) VALUES(?,?,?,1)',(username,hashed,eid))
        _balance_demo_languages(db)
        db.execute("INSERT INTO demo_migrations VALUES('phase8')")
        db.execute("INSERT INTO demo_migrations VALUES('phase9_languages')")
        _set_roster_mix(db)


def _balance_demo_languages(db):
    """Demo agent havuzunda 15 İngilizce, 15 Arapça; kalanlar Türkçe olsun."""
    active=[r[0] for r in db.execute("SELECT e.employee_id FROM employees e JOIN users u ON u.employee_id=e.employee_id WHERE e.position='agent' AND u.is_active=1 ORDER BY e.employee_id")]
    db.execute("UPDATE employees SET language='tr' WHERE position='agent'")
    db.executemany("UPDATE employees SET language='en' WHERE employee_id=?",[(eid,) for eid in active[:15]])
    db.executemany("UPDATE employees SET language='ar' WHERE employee_id=?",[(eid,) for eid in active[15:30]])


def _set_roster_mix(db):
    if db.execute("SELECT 1 FROM demo_migrations WHERE version='roster_mix_nov29'").fetchone():return
    people=list(db.execute("SELECT e.employee_id,u.username,e.location FROM employees e JOIN users u USING(employee_id) WHERE e.position='agent' AND u.is_active=1 AND (e.employee_id<=201 OR u.username GLOB 'dis_kaynak_ornek_[0-9][0-9]') ORDER BY e.employee_id"))
    # The shipped directory has 185 agents plus the generated outsource hires.
    # Retire surplus generated demo accounts while preserving their history.
    extra=max(0,len(people)-230)
    retired=[eid for eid,user,_ in reversed(people) if user.startswith('dis_kaynak_ornek_')][:extra]
    db.executemany("UPDATE users SET is_active=0 WHERE employee_id=?",[(eid,) for eid in retired])
    people=[p for p in people if p[0] not in retired]
    quotas=[('Ankara','akademi',25),('Konya','akademi',40),('İzmir','akademi',15),('Konya','fulltime',15),('İstanbul','fulltime',5)]
    remaining=list(people);assignments=[]
    def normalize(city):return (city or '').lower().replace('i̇','i').replace('ı','i')
    counts={'akademi':0,'fulltime':0}
    for city,group,n in quotas:
        remaining.sort(key=lambda p:(normalize(p[2])!=normalize(city),p[0]))
        take,remaining=remaining[:n],remaining[n:]
        for eid,_,_ in take:
            index=counts[group];counts[group]+=1
            limit=10 if group=='akademi' else 5
            language='en' if index<limit else 'ar' if index<2*limit else 'tr'
            assignments.append((city,group,language,eid))
    outside=['Adana','Diyarbakır','Rize']
    for i,(eid,_,city) in enumerate(remaining):
        city=next((v for v in outside if normalize(v)==normalize(city)),outside[i%len(outside)])
        assignments.append((city,'dis_kaynak','tr',eid))
    db.executemany('UPDATE employees SET location=?,work_type=?,language=? WHERE employee_id=?',assignments)
    db.execute("INSERT INTO demo_migrations VALUES('roster_mix_nov29')")


def seed_historical_requests(state, path, end):
    """Her ayın ilk iş gününe ait kapanmış örnek kaydı karar geçmişiyle sakla."""
    from ortak.personel_deposu import list_people
    with connect(path) as db:
        if not db.execute("SELECT 1 FROM metadata WHERE key='synthetic' AND value='true'").fetchone():return
        last=db.execute("SELECT value FROM metadata WHERE key='historical_requests_through'").fetchone()
        if last and last[0]==str(end):return
        people={str(p['employee_id']):p for p in list_people(state,True)}
        for month in pd.date_range('2026-01-01',end,freq='MS'):
            day=month.date()
            while day.weekday()>4:day+=timedelta(days=1)
            if day>end:continue
            row=db.execute("SELECT employee_id FROM roster_history WHERE date=? AND json_extract(payload,'$.shift_code')='WORK' ORDER BY employee_id LIMIT 1",(str(day),)).fetchone()
            person=people.get(row[0]) if row else None
            if not person:continue
            ident='DEMO-HIST-'+str(day)
            stamp=str(day)+'T08:00:00+03:00'
            event={'at':stamp,'actor':'demo-wfm','actor_name':'Planlama','action':'Talep sonuçlandı','from':'Planlamaya İletildi','to':'Uygulandı','note':'Sentetik geçmiş kaydı'}
            item=dict(id=ident,created_at=stamp,created_by=person['username'],created_by_name=person['full_name'],employee_id=person['employee_id'],type='Genel Talep',start_date=str(day),end_date=str(day),queue='Closed',status='Uygulandı',source='personel',note='Vardiya bilgisi iletildi (sentetik).',targets=[],assigned_tls=[person['team_lead']],events=[event],version=1)
            db.execute('INSERT OR IGNORE INTO requests VALUES(?,?,?)',(ident,1,dumps(item)))
            db.execute('INSERT OR IGNORE INTO request_events(request_id,sequence,payload) VALUES(?,?,?)',(ident,0,dumps(event)))
        db.execute("INSERT OR REPLACE INTO metadata VALUES('historical_requests_through',?)",(str(end),))


def init_history(path):
    with connect(path) as db:
        db.executescript('CREATE TABLE IF NOT EXISTS roster_history(employee_id TEXT NOT NULL,date TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(employee_id,date));CREATE INDEX IF NOT EXISTS roster_history_date ON roster_history(date);CREATE TABLE IF NOT EXISTS interval_operations(tarih TEXT NOT NULL,slot INTEGER NOT NULL,answered INTEGER,answered_target INTEGER,staffed REAL,PRIMARY KEY(tarih,slot));')


def history_rows(state,start=None,end=None):
    current=state.get('published_shift_plan',[]);path=state.get('workspace_db_path');output={}
    if path:
        query='SELECT payload FROM roster_history WHERE 1=1';args=[]
        if start is not None:query+=' AND date>=?';args.append(str(start)[:10])
        if end is not None:query+=' AND date<=?';args.append(str(end)[:10])
        with connect(path) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='roster_history'").fetchone():
                output={(r['employee_id'],r['date']):r for row in db.execute(query,args) if (r:=loads(row[0]))}
    for r in current:
        if (start is None or str(r['date'])>=str(start)[:10]) and (end is None or str(r['date'])<=str(end)[:10]):output[(str(r['employee_id']),str(r['date']))]=r
    return list(output.values())


def _working_window(group, employee_id, day):
    hours={'fulltime':9,'akademi':7,'dis_kaynak':10}.get(group,8)
    rotation=(int(employee_id)+day.isocalendar().week)%40
    start=0 if rotation==0 else (7,8,9,10,11,12,13)[rotation%7]
    return f'{start:02d}:00',f'{start+hours:02d}:00'


def prepare(state,path,as_of=None):
    # Tarih denetimi, demo ekranındaki geçici zamanla da çalışır.
    end=historical_end(as_of or datetime.now(ZoneInfo('Europe/Istanbul')).date())
    init_history(path)
    with connect(path) as db:
        if not db.execute("SELECT 1 FROM metadata WHERE key='synthetic' AND value='true'").fetchone():return
        if not db.execute("SELECT 1 FROM metadata WHERE key='status_history_dec01'").fetchone():
            db.execute("DELETE FROM roster_history WHERE json_extract(payload,'$.source') IN ('demo_phase7','demo_phase8')")
            db.execute("DELETE FROM metadata WHERE key IN ('phase8_history','demo_status_through')")
            db.execute("INSERT INTO metadata VALUES('status_history_dec01','1')")
        already_prepared=bool(db.execute("SELECT 1 FROM metadata WHERE key='phase8_history'").fetchone())
    from ortak.personel_deposu import list_people
    people=[p for p in list_people(state,True) if p['position']=='agent'];rng=random.Random(20260101)
    # An existing demo workspace may be opened weeks after it was first made.
    # Extend only absent synthetic historical rows; never replace a published
    # roster or actual operation record.
    if already_prepared:
        with connect(path) as db:
            last_value=db.execute('SELECT MAX(date) FROM roster_history').fetchone()[0]
            latest=date.fromisoformat(last_value) if last_value else date(2025,12,31)
            if latest>=end:return
            for day,total in db.execute('SELECT tarih,cagri_sayisi FROM calls_daily WHERE tarih>?',(str(latest),)).fetchall():
                for slot,calls in db.execute('SELECT slot,cagri_sayisi FROM calls_interval WHERE tarih=?',(day,)).fetchall():
                    local=random.Random(20260101+date.fromisoformat(day).toordinal()+int(slot))
                    answered=round(calls*(.93+local.random()*.06));within=round(answered*(.70+local.random()*.26))
                    db.execute('INSERT OR IGNORE INTO interval_operations VALUES(?,?,?,?,?)',(day,slot,answered,within,5 if 7<=slot<=14 else max(1,round(calls*300/1800*1.2))))
            rows=[]
            for person in people:
                eid=str(person['employee_id']);group=person['work_type'];off=int(person['employee_id'])%7;hire=date.fromisoformat(str(person.get('employment_start') or '2026-01-01')[:10]);exit=date.fromisoformat(person['employment_end']) if person.get('employment_end') else end+timedelta(days=1)
                for d in pd.date_range(max(latest+timedelta(days=1),date(2026,1,1),hire),min(end,exit-timedelta(days=1))):
                    d=d.date();free=d.weekday()==off or (group=='fulltime' and d.weekday()==(off+1)%7);code='OFF' if free else 'WORK'
                    if not free and d.day==20 and int(eid)%11==0:code='YILLIK_IZIN'
                    if not free and d.day==12 and int(eid)%17==0:code='RAPOR'
                    if not free and d.day==8 and (int(eid)+d.month)%83==0:code='EVLILIK_IZNI'
                    if not free and d.day==18 and (int(eid)+d.month)%97==0:code='TASINMA_IZNI'
                    a,b=_working_window(group,eid,d)
                    rows.append((eid,str(d),dumps({'employee_id':eid,'date':str(d),'shift_code':code,'scheduled_start':a,'scheduled_end':b,'start':a if code=='WORK' else None,'end':b if code=='WORK' else None,'language':person.get('language','tr'),'source':'demo_phase8'})))
            db.executemany('INSERT OR IGNORE INTO roster_history VALUES(?,?,?)',rows)
            db.execute("INSERT INTO metadata VALUES('history_end',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(str(end),))
        return
    with connect(path) as db:
        for day,total in db.execute("SELECT tarih,cagri_sayisi FROM calls_daily WHERE tarih>='2026-01-01'").fetchall():
            for slot,calls in db.execute('SELECT slot,cagri_sayisi FROM calls_interval WHERE tarih=?',(day,)).fetchall():
                answered=round(calls*(.93+rng.random()*.06));within=round(answered*(.70+rng.random()*.26));db.execute('INSERT OR IGNORE INTO interval_operations VALUES(?,?,?,?,?)',(day,slot,answered,within,5 if 7<=slot<=14 else max(1,round(calls*300/1800*1.2))))
        rows=[]
        for person in people:
            eid=str(person['employee_id']);group=person['work_type'];off=int(person['employee_id'])%7;hire=date.fromisoformat(str(person.get('employment_start') or '2026-01-01')[:10]);exit=date.fromisoformat(person['employment_end']) if person.get('employment_end') else end+timedelta(days=1)
            d=max(date(2026,1,1),hire)
            while d<=end and d<exit:
                free=d.weekday()==off or (group=='fulltime' and d.weekday()==(off+1)%7);code='OFF' if free else 'WORK'
                if not free and d.day==20 and int(eid)%11==0:code='YILLIK_IZIN'
                if not free and d.day==12 and int(eid)%17==0:code='RAPOR'
                if not free and d.day==8 and (int(eid)+d.month)%83==0:code='EVLILIK_IZNI'
                if not free and d.day==18 and (int(eid)+d.month)%97==0:code='TASINMA_IZNI'
                a,b=_working_window(group,eid,d)
                record={'employee_id':eid,'date':str(d),'shift_code':code,'scheduled_start':a,'scheduled_end':b,'start':a if code=='WORK' else None,'end':b if code=='WORK' else None,'language':person.get('language','tr'),'source':'demo_phase7'}
                rows.append((eid,str(d),dumps(record)));d+=timedelta(days=1)
        db.executemany('INSERT OR IGNORE INTO roster_history VALUES(?,?,?)',rows)
        db.execute("INSERT OR REPLACE INTO metadata VALUES('directory_revision','roster_mix_nov29') ON CONFLICT(key) DO UPDATE SET value=excluded.value")
        db.execute("INSERT INTO metadata VALUES('phase8_history',?)",('2026-01-01/'+str(end),))
        db.execute("INSERT INTO metadata VALUES('history_end',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(str(end),))
