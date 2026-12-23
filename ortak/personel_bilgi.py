"""Personel bilgisi önizlemesi, yetkili kayıt ve eşzamanlı değişiklik kontrolü."""
import os
from datetime import date, datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from ortak.calisma_alani_deposu import connect, dumps
from ortak.calisma_modu import demo_enabled
from ortak.personel_deposu import auth_path, ensure_identity
from ortak.personel_esleme import LANG_LABELS, WORK_LABELS, staff_record, text
from ortak.roller_ve_yetkiler import append_audit, init_governance, require
from ortak.talep_servisi import now

KIND = 'Bilgi Değişikliği'
LABELS = {'full_name':'Ad soyad', 'sicil_no':'Sicil no', 'location':'Şehir / lokasyon',
          'company':'Şirket', 'work_type_name':'Kaynak çalışma türü', 'work_type':'Mesai grubu',
          'language':'Çağrı dili', 'gender':'Cinsiyet', 'employment_start':'İşe giriş tarihi',
          'team_lead':'Takım lideri', 'manager':'Yönetici'}
ORG_FIELDS = {'team_lead','manager'}


def snapshot(person):
    # Görünen dış kaynak yöneticisi ile yetkiyi belirleyen kaynak alanı ayrıdır.
    original = {k:text(person.get(k)) for k in [*LABELS,'employee_id','username','employment_end']}
    original['manager'] = text(person.get('access_manager',person.get('manager')))
    return original


def preview(before, fields):
    if set(fields)-LABELS.keys():
        raise ValueError('Bu alanda hesap kimliği veya yetki değiştirilemez.')
    proposed = {**before, **{k:text(value) for k,value in fields.items()}}
    if any(not proposed[k] for k in ('full_name','sicil_no','language','location')):
        raise ValueError('Ad soyad, sicil, dil ve lokasyon zorunludur.')
    if not proposed['work_type_name'] and proposed['work_type'] not in WORK_LABELS:
        raise ValueError('Geçerli bir mesai grubu seçin.')
    if proposed['employment_start']:
        try:
            start = date.fromisoformat(proposed['employment_start'])
            if proposed['employment_end'] and start >= date.fromisoformat(proposed['employment_end']):
                raise ValueError
        except ValueError:
            raise ValueError('Geçerli bir işe giriş tarihi seçin.') from None
    normalized = staff_record(proposed)
    proposed.update(work_type=normalized['work_type'], language=normalized['language'])
    return proposed


def changes(before, after):
    def label(field, value):
        values = {'language':LANG_LABELS,'work_type':WORK_LABELS}.get(field,{})
        return values.get(value, value or '—')
    return [{'Alan':title,'Eski değer':label(k,before[k]),'Yeni değer':label(k,after[k])}
            for k,title in LABELS.items() if before[k]!=after[k]]


def _check(db, before, after):
    row = db.execute("""SELECT e.*,u.username FROM kimlik.employees e
                       JOIN kimlik.users u ON e.employee_id=u.employee_id
                       WHERE e.employee_id=? AND e.position='agent' AND u.is_active=1""",
                     (before['employee_id'],)).fetchone()
    today = datetime.now(ZoneInfo('Europe/Istanbul')).date().isoformat()
    if not row or (row['employment_end'] and row['employment_end']<=today):
        raise ValueError('Aktif temsilci bulunamadı.')
    if snapshot(staff_record(row)) != before:
        raise ValueError('Personel bilgileri başka bir oturumda değişti. Kaydı yeniden açın.')
    others = db.execute('SELECT sicil_no FROM kimlik.employees WHERE employee_id<>?',(before['employee_id'],))
    if any(text(r[0]).casefold()==after['sicil_no'].casefold() for r in others):
        raise ValueError('Bu sicil numarası başka bir personelde kayıtlı.')


def apply_change(db, item):
    before = item['before']
    after = item['values']
    _check(db,before,after)
    changed = [k for k in LABELS if before[k]!=after[k]]
    # Sütunlar sadece sabit izin listesinden gelir.
    assignments = ','.join(f'{k}=?' for k in changed)
    db.execute(f'UPDATE kimlik.employees SET {assignments} WHERE employee_id=?',
               [after[k] or None for k in changed]+[before['employee_id']])


def save_change(state, before, fields, reason):
    profile = state['profile']
    role = profile.get('position')
    if role not in {'tl','wfm'}:
        raise ValueError('Bu işlem için yetkiniz yok.')
    require(state,'personel_talebi' if role=='tl' else 'personel_onayla')
    if not demo_enabled() or os.getenv('WFM_PERSONNEL_API_URL'):
        raise ValueError('Kurumsal kaynak salt okunur. Değişiklik için İK yazma bağlantısı gereklidir.')
    if not reason.strip():
        raise ValueError('Değişiklik gerekçesi gerekli.')
    if role=='tl':
        if not profile.get('full_name') or before['team_lead']!=profile['full_name']:
            raise ValueError('Yalnızca kendi ekibiniz için değişiklik önerebilirsiniz.')
        if not profile.get('manager') or ORG_FIELDS.intersection(fields):
            raise ValueError('Yönetici tanımı gerekli. Organizasyon değişikliklerini Planlama yapar.')
    after = preview(before,fields)
    if not changes(before,after):
        raise ValueError('Değişiklik bulunamadı.')
    path = state['workspace_db_path']
    identity = auth_path(state)
    init_governance(path)
    ensure_identity(identity)
    stamp = now()
    item = dict(id='HR-'+uuid4().hex[:12],kind=KIND,before=before,
                values=dict(after,effective_date=stamp[:10]),employee_id=before['employee_id'],
                reason=reason.strip(),created_by=profile['username'],created_at=stamp,
                team_lead=before['team_lead'],manager=profile.get('manager') if role=='tl' else after['manager'],
                stage='Yönetici onayı' if role=='tl' else 'Tamamlandı',events=[])
    with connect(path) as db:
        db.execute('ATTACH DATABASE ? AS kimlik',(identity,))
        db.execute('BEGIN IMMEDIATE')
        if role=='tl':
            _check(db,before,after)
        else:
            apply_change(db,item)
            db.execute("INSERT OR REPLACE INTO metadata(key,value) VALUES('directory_revision',?)",(uuid4().hex,))
        db.execute('INSERT INTO personnel_workflows VALUES(?,?,?)',(item['id'],1,dumps(item)))
        append_audit(db,'Personel bilgisi değişiklik talebi' if role=='tl' else 'Personel bilgisi değiştirildi',profile,item)
    if role=='wfm':
        state.pop('personnel_cache',None)
        state.pop('employees_cache',None)
    return dict(item,version=1)
