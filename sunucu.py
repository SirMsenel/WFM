# Sunucu — bu ekranın / servisin uygulama kodu.
# sunucu.py
from ortak.personel_esleme import staff_record
import uuid
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, UploadFile, File, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(exist_ok=True)

app = FastAPI(title="WFM Backend - Step1")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ACTIVE_DATASET_PATH: Path | None = None


@app.get("/")
def root():
    return {"service": "wfm-sunucu", "ok": True}


@app.get("/health")
def health():
    return {"ok": True}


def _read_any(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix in [".xlsx", ".xls"]:
        return pd.read_excel(path)
    raise ValueError("Unsupported file type")


@app.post("/data/upload")
async def upload_data(file: UploadFile = File(...)):
    global ACTIVE_DATASET_PATH

    filename = file.filename or ""
    suffix = Path(filename).suffix.lower()
    if suffix not in [".csv", ".xlsx", ".xls"]:
        raise HTTPException(status_code=400, detail="Sadece CSV veya Excel kabul ediyorum.")

    safe_name = f"{uuid.uuid4().hex}{suffix}"
    dst = DATA_DIR / safe_name

    content = await file.read()
    dst.write_bytes(content)

    try:
        df = _read_any(dst)
    except Exception as e:
        dst.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Dosya okunamadı: {e}")

    ACTIVE_DATASET_PATH = dst
    return {
        "dataset_id": safe_name,
        "rows": int(df.shape[0]),
        "cols": int(df.shape[1]),
        "columns": df.columns.tolist(),
    }


@app.get("/data/preview")
def preview(n: int = 50):
    if ACTIVE_DATASET_PATH is None or not ACTIVE_DATASET_PATH.exists():
        raise HTTPException(status_code=404, detail="Aktif dataset yok. Önce upload yap.")

    df = _read_any(ACTIVE_DATASET_PATH)
    head = df.head(n)
    return {
        "path": ACTIVE_DATASET_PATH.name,
        "rows": int(df.shape[0]),
        "cols": int(df.shape[1]),
        "columns": df.columns.tolist(),
        "preview": head.to_dict(orient="records"),
    }


@app.get("/data/all")
def get_all():
    if ACTIVE_DATASET_PATH is None or not ACTIVE_DATASET_PATH.exists():
        raise HTTPException(status_code=404, detail="Aktif dataset yok. Önce upload yap.")

    df = _read_any(ACTIVE_DATASET_PATH)

    return {
        "path": ACTIVE_DATASET_PATH.name,
        "rows": int(df.shape[0]),
        "cols": int(df.shape[1]),
        "columns": df.columns.tolist(),
        "data": df.to_dict(orient="records"),
    }


@app.get("/data/query")
def query_data(
    search: str | None = None,
    limit: int = Query(100, ge=1, le=10000),
    offset: int = Query(0, ge=0),
):
    if ACTIVE_DATASET_PATH is None or not ACTIVE_DATASET_PATH.exists():
        raise HTTPException(status_code=404, detail="Aktif dataset yok. Önce upload yap.")

    df = _read_any(ACTIVE_DATASET_PATH)

    if search:
        s = str(search).lower()
        mask = df.astype(str).apply(lambda col: col.str.lower().str.contains(s, na=False))
        df = df[mask.any(axis=1)]

    total = int(df.shape[0])
    page = df.iloc[offset : offset + limit]

    return {
        "path": ACTIVE_DATASET_PATH.name,
        "total_rows": total,
        "offset": offset,
        "limit": limit,
        "columns": df.columns.tolist(),
        "rows": page.to_dict(orient="records"),
    }

@app.get("/employees/summary")
def employees_summary():
    """
    Aktif kullanıcıya sahip (users.is_active=1) çalışanların özetini döner.
    Moderator hariçtir.
    """
    with _conn() as con:
        con.row_factory = sqlite3.Row
        cur = con.cursor()

        # Toplam aktif (moderator hariç)
        cur.execute("""
            SELECT COUNT(*) AS c
            FROM employees e
            JOIN users u ON u.employee_id = e.employee_id
            WHERE u.is_active=1
              AND lower(e.position) != 'moderator'
        """)
        total = int(cur.fetchone()["c"])

        # Lokasyon kırılım
        cur.execute("""
            SELECT e.location AS k, COUNT(*) AS c
            FROM employees e
            JOIN users u ON u.employee_id = e.employee_id
            WHERE u.is_active=1
              AND lower(e.position) != 'moderator'
            GROUP BY e.location
            ORDER BY c DESC
        """)
        by_location = [{"key": r["k"], "count": int(r["c"])} for r in cur.fetchall()]

        # Dil kırılım
        cur.execute("""
            SELECT e.language AS k, COUNT(*) AS c
            FROM employees e
            JOIN users u ON u.employee_id = e.employee_id
            WHERE u.is_active=1
              AND lower(e.position) != 'moderator'
            GROUP BY e.language
            ORDER BY c DESC
        """)
        by_language = [{"key": r["k"], "count": int(r["c"])} for r in cur.fetchall()]

        # Çalışma biçimi kırılım
        cur.execute("""
            SELECT COALESCE(NULLIF(TRIM(e.work_type_name),''), e.work_type) AS k, COUNT(*) AS c
            FROM employees e
            JOIN users u ON u.employee_id = e.employee_id
            WHERE u.is_active=1
              AND lower(e.position) != 'moderator'
            GROUP BY k
            ORDER BY c DESC
        """)
        by_work_type = [{"key": r["k"], "count": int(r["c"])} for r in cur.fetchall()]

    return {
        "total_active": total,
        "by_location": by_location,
        "by_language": by_language,
        "by_work_type": by_work_type,
    }

@app.get("/employees/query")
def employees_query(
    search: str | None = None,
    position: str | None = None,
    location: str | None = None,
    work_type: str | None = None,
    language: str | None = None,
    limit: int = Query(100, ge=1, le=5000),
    offset: int = Query(0, ge=0),
):
    """
    Employees tablosunu listeler (sayfalı + filtreli).
    Not: Şimdilik demo olduğu için auth zorunlu yapmadım.
    İstersen sonra Depends(_auth_required) ile kilitleriz.
    """
    where = []
    params = []

    if search:
        s = f"%{search.strip().lower()}%"
        where.append("(lower(full_name) LIKE ? OR lower(team_lead) LIKE ? OR lower(manager) LIKE ?)")
        params.extend([s, s, s])

    if position:
        where.append("lower(position) = ?")
        params.append(position.strip().lower())

    if location:
        where.append("lower(location) = ?")
        params.append(location.strip().lower())

    if work_type:
        where.append("lower(work_type) = ?")
        params.append(work_type.strip().lower())

    if language:
        where.append("lower(language) = ?")
        params.append(language.strip().lower())

    # moderator hariç (her durumda)
    base_condition = "lower(position) != 'moderator' AND EXISTS (SELECT 1 FROM users u WHERE u.employee_id = employees.employee_id AND u.is_active=1)"

    if where:
        where_sql = " WHERE " + base_condition + " AND " + " AND ".join(where)
    else:
        where_sql = " WHERE " + base_condition

    with _conn() as con:
        con.row_factory = sqlite3.Row
        cur = con.cursor()

        cur.execute(f"SELECT COUNT(*) as c FROM employees{where_sql}", params)
        total = int(cur.fetchone()["c"])

        cur.execute(
            f"""
            SELECT employee_id, sicil_no, employment_start, employment_end, full_name, team_lead, manager, location, work_type, work_type_name, position, language,
                   (SELECT username FROM users u WHERE u.employee_id = employees.employee_id AND u.is_active=1 LIMIT 1) AS username
            FROM employees
            {where_sql}
            ORDER BY employee_id ASC
            LIMIT ? OFFSET ?
            """,
            params + [int(limit), int(offset)],
        )
        rows = [staff_record(r) for r in cur.fetchall()]

    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "items": rows,
    }

# ----------------------------
# AUTH (Demo) - Employees + Users (SQLite)
# ----------------------------
import os
import sqlite3
import random
import re
from datetime import datetime, timedelta
from typing import Optional, Dict, Any

from fastapi import Depends, Header
from jose import jwt, JWTError
from passlib.context import CryptContext


AUTH_DB_PATH = Path(os.environ.get("WFM_AUTH_DB_PATH",str(DATA_DIR / "auth_demo.db")))

JWT_SECRET = os.environ.get("WFM_JWT_SECRET", "dev_secret_change_me")
JWT_ALG = "HS256"
JWT_EXPIRE_MINUTES = 60 * 12  # 12 saat

pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")

LOCATIONS = ["Ankara", "Istanbul", "Izmir", "Konya", "Diyarbakir", "Adana"]
WORK_TYPES = ["fulltime", "akademi", "dis_kaynak"]
LANGS = ["tr", "ar", "en"]
FIRST_NAMES = [
    "Ahmet","Mehmet","Ayse","Fatma","Zeynep","Ali","Mustafa","Elif","Merve","Can",
    "Ece","Burak","Cem","Seda","Derya","Hakan","Emre","Deniz","Esra","Kaan",
    "Irem","Omer","Gizem","Serkan","Melis","Yusuf","Sinem","Berk","Asli","Eren"
]
LAST_NAMES = [
    "Yilmaz","Kaya","Demir","Sahin","Celik","Yildiz","Aydin","Ozdemir","Arslan","Dogan",
    "Kilic","Aslan","Cetin","Koc","Kurt","Ozkan","Simsek","Polat","Tas","Guler"
]

def _hash_password(p: str) -> str:
    return pwd_context.hash(p)

def _verify_password(p: str, hashed: str) -> bool:
    try:
        return pwd_context.verify(p, hashed)
    except Exception:
        return False

def _create_token(payload: Dict[str, Any]) -> str:
    exp = datetime.utcnow() + timedelta(minutes=15 if payload.get("external") else JWT_EXPIRE_MINUTES)
    to_encode = payload.copy()
    to_encode["exp"] = exp
    return jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALG)

def _decode_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
    except JWTError:
        return None

def _slug_username(full_name: str, suffix: int) -> str:
    parts = re.split(r"\\s+", full_name.strip())
    base = f"{parts[0]}.{parts[-1]}".lower()
    return f"{base}{suffix:02d}"

def _conn():
    AUTH_DB_PATH.parent.mkdir(exist_ok=True)
    return sqlite3.connect(str(AUTH_DB_PATH))

def _init_auth_db():
    with _conn() as con:
        cur = con.cursor()
        cur.execute("""
        CREATE TABLE IF NOT EXISTS employees(
            employee_id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            team_lead TEXT,
            manager TEXT,
            location TEXT,
            work_type TEXT,
            position TEXT,
            language TEXT
        )
        """)
        cur.execute("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            employee_id INTEGER NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY(employee_id) REFERENCES employees(employee_id)
        )
        """)
        con.commit()

def _seed_200_if_empty():
    TARGET_NON_MOD = 200  # moderator hariç gerçek personel

    with _conn() as con:
        cur = con.cursor()

        # moderator hariç kaç kişi var?
        cur.execute("SELECT COUNT(*) FROM employees WHERE lower(position) != 'moderator'")
        non_mod_count = int(cur.fetchone()[0] or 0)
        if non_mod_count >= TARGET_NON_MOD:
            return

        # temizle
        cur.execute("DELETE FROM users")
        cur.execute("DELETE FROM employees")
        con.commit()

        random.seed(42)

        # ---- Dağılımlar (az yönetici/TL) ----
        MANAGER_N = 3
        WFM_N = 2
        TL_N = 10

        # Agents: 200 - (manager+wfm+tl)
        AGENT_N = TARGET_NON_MOD - (MANAGER_N + WFM_N + TL_N)
        if AGENT_N <= 0:
            raise RuntimeError("Dağılım hatalı: agent sayısı <= 0")

        # ---- Managers ----
        managers = []
        for _ in range(MANAGER_N):
            full_name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
            loc = random.choice(LOCATIONS)
            cur.execute(
                "INSERT INTO employees(full_name, team_lead, manager, location, work_type, position, language) VALUES(?,?,?,?,?,?,?)",
                (full_name, "", full_name, loc, "fulltime", "manager", "tr"),
            )
            managers.append((full_name, loc))

        # ---- WFM ----
        for _ in range(WFM_N):
            full_name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
            loc = random.choice(LOCATIONS)
            cur.execute(
                "INSERT INTO employees(full_name, team_lead, manager, location, work_type, position, language) VALUES(?,?,?,?,?,?,?)",
                (full_name, "", full_name, loc, "fulltime", "wfm", "tr"),
            )

        # ---- TL ----
        tls = []
        for _ in range(TL_N):
            mgr_name, mgr_loc = random.choice(managers)
            full_name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
            cur.execute(
                "INSERT INTO employees(full_name, team_lead, manager, location, work_type, position, language) VALUES(?,?,?,?,?,?,?)",
                (full_name, full_name, mgr_name, mgr_loc, "fulltime", "tl", "tr"),
            )
            tls.append((full_name, mgr_name, mgr_loc))

        # ---- Agents (EXACT dil + EXACT akademi) ----
        # Dil: 20 en, 25 ar, kalanı tr
        langs = (["en"] * 20) + (["ar"] * 25) + (["tr"] * (AGENT_N - 45))
        random.shuffle(langs)

        # Çalışma biçimi: 85 akademi, kalanı fulltime/dis_kaynak
        work_types = (["akademi"] * 85)
        remaining = AGENT_N - 85
        # kalanları dağıtalım (örn: %70 fulltime, %30 dış kaynak)
        full_n = int(round(remaining * 0.70))
        dis_n = remaining - full_n
        work_types += (["fulltime"] * full_n) + (["dis_kaynak"] * dis_n)
        random.shuffle(work_types)

        # Lokasyon dağılımını garantiye al (round-robin)
        loc_cycle = LOCATIONS[:]  # ["Ankara", "Istanbul", ...]
        random.shuffle(loc_cycle)

        for i in range(AGENT_N):
            tl_name, mgr, _tl_loc = random.choice(tls)

            # her lokasyondan kesin olsun diye i%len(LOCATIONS)
            loc = loc_cycle[i % len(loc_cycle)]

            full_name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
            cur.execute(
                "INSERT INTO employees(full_name, team_lead, manager, location, work_type, position, language) VALUES(?,?,?,?,?,?,?)",
                (full_name, tl_name, mgr, loc, work_types[i], "agent", langs[i]),
            )

        # ---- MODERATOR (System user) ----
        # Personel sayısına dahil değil. UI zaten listelemeden hariç tutuyor.
        full_name = "System Moderator"
        cur.execute(
            "INSERT INTO employees(full_name, team_lead, manager, location, work_type, position, language) VALUES(?,?,?,?,?,?,?)",
            (full_name, "", full_name, "Istanbul", "superuser", "moderator", "tr"),
        )
        moderator_emp_id = cur.lastrowid

        cur.execute(
            "INSERT INTO users(username, password_hash, employee_id, is_active) VALUES(?,?,?,1)",
            ("moderator", _hash_password("1234"), moderator_emp_id),
        )

        # ---- USERS (diğer tüm çalışanlar) ----
        cur.execute("SELECT employee_id, full_name FROM employees")
        all_emps = cur.fetchall()

        used = set(["moderator"])
        for emp_id, full_name in all_emps:
            if int(emp_id) == int(moderator_emp_id):
                continue

            suffix = 1
            while True:
                uname = _slug_username(full_name, suffix)
                if uname not in used:
                    used.add(uname)
                    break
                suffix += 1

            cur.execute(
                "INSERT INTO users(username, password_hash, employee_id, is_active) VALUES(?,?,?,1)",
                (uname, _hash_password("1234"), emp_id),
            )

        con.commit()

@app.on_event("startup")
def _startup_auth():
    _init_auth_db()
    from ortak.calisma_modu import demo_enabled
    if demo_enabled():_seed_200_if_empty()
    from ortak.personel_deposu import ensure_identity
    ensure_identity(AUTH_DB_PATH)
    from ortak.sabit_demo import directory
    directory({"auth_db_path":str(AUTH_DB_PATH)})
    if demo_enabled():
        with _conn() as con:
            if not con.execute("SELECT 1 FROM users WHERE username='yonetici_yardimcisi'").fetchone():
                eid=con.execute("INSERT INTO employees(full_name,position,work_type,language,location,sicil_no,company,employment_start) VALUES(?,?,?,?,?,?,?,?)",("Örnek Yönetici Yardımcısı","assistant_manager","yonetim","tr","Ankara","DEMO-ASSISTANT","Ulak","2026-01-01")).lastrowid
                con.execute("INSERT INTO users(username,password_hash,employee_id,is_active) VALUES(?,?,?,1)",("yonetici_yardimcisi",_hash_password("1234"),eid))

def _get_user_by_username(username: str) -> Optional[Dict[str, Any]]:
    with _conn() as con:
        con.row_factory = sqlite3.Row
        cur = con.cursor()
        cur.execute("""
            SELECT u.username, u.is_active, e.*
            FROM users u
            JOIN employees e ON e.employee_id = u.employee_id
            WHERE u.username = ?
            LIMIT 1
        """, (username,))
        row = cur.fetchone()
        return staff_record(row) if row else None

def _get_password_hash(username: str) -> Optional[str]:
    with _conn() as con:
        cur = con.cursor()
        cur.execute("SELECT password_hash FROM users WHERE username=? AND is_active=1 LIMIT 1", (username,))
        r = cur.fetchone()
        return r[0] if r else None

def _auth_required(authorization: Optional[str] = Header(None)) -> Dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing token")
    token = authorization.split(" ", 1)[1].strip()
    payload = _decode_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid token")
    username = payload.get("sub")
    if not username:
        raise HTTPException(status_code=401, detail="Invalid token payload")
    user = payload.get("personnel") if payload.get("external") else _get_user_by_username(username)
    if user and user.get("employment_end"):
        from datetime import date
        from zoneinfo import ZoneInfo
        if str(user["employment_end"])<=datetime.now(ZoneInfo("Europe/Istanbul")).date().isoformat():raise HTTPException(status_code=401,detail="Personelin ayrılma tarihi geçmiş.")
    if not user or not int(user.get("is_active", 1)) == 1:
        raise HTTPException(status_code=401, detail="User inactive or not found")
    if payload.get('actor_sub'):user['_actor_username']=payload['actor_sub']
    return user

@app.post("/auth/login")
def auth_login(body: Dict[str, Any]):
    username = str(body.get("username", "")).strip()
    password = str(body.get("password", "")).strip()
    if not username or not password:
        raise HTTPException(status_code=400, detail="username/password gerekli")

    if os.environ.get('WFM_IDENTITY_MODE','demo')=='api':
        if JWT_SECRET=='dev_secret_change_me':raise HTTPException(status_code=503,detail='Kurumsal mod için WFM_JWT_SECRET yapılandırılmalı.')
        try:
            from ortak.kurumsal_baglanti import KurumsalKimlikSaglayici
            profile=KurumsalKimlikSaglayici().authenticate(username,password)
            token=_create_token({'sub':profile['username'],'external':True,'personnel':profile})
            return {'access_token':token,'token_type':'bearer','profile':profile}
        except Exception:raise HTTPException(status_code=401,detail='Kurumsal kimlik doğrulaması başarısız; bağlantı ve hesap bilgilerini kontrol edin.')
    pw_hash = _get_password_hash(username)
    if not pw_hash or not _verify_password(password, pw_hash):
        raise HTTPException(status_code=401, detail="Hatalı kullanıcı adı veya şifre")

    user = _get_user_by_username(username)
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    if user.get("employment_end"):
        from zoneinfo import ZoneInfo
        if str(user["employment_end"])<=datetime.now(ZoneInfo("Europe/Istanbul")).date().isoformat():raise HTTPException(status_code=401,detail="Personelin ayrılma tarihi geçmiş.")
    pos = str(user.get("position") or "").lower()
    is_superuser = pos in {"moderator", "wfm", "manager", "assistant_manager", "planning_manager"}
    is_mod = pos == "moderator"

    token = _create_token({
        "sub": username,
        "role": pos,
        "employee_id": user.get("employee_id"),
        "is_superuser": is_superuser,
    })

    # Base profile: herkes için ortak
    profile = {
        "username": username,
        "company":user.get("company"),
        "employment_start":user.get("employment_start"),
        "sicil_no":user.get("sicil_no") or str(user.get("employee_id")),
        "employee_id": user.get("employee_id"),
        "full_name": user.get("full_name"),
        "position": pos,
        "work_type": user.get("work_type"),
        "is_superuser": is_superuser,
    }

    # Moderator hariç detaylar
    if not is_mod:
        profile.update({
            "team_lead": user.get("team_lead"),
            "manager": user.get("manager"),
            "location": user.get("location"),
            "language": user.get("language"),
        })

    return {
        "access_token": token,
        "token_type": "bearer",
        "profile": profile,
    }

@app.get("/auth/me")
def auth_me(user: Dict[str, Any] = Depends(_auth_required)):
    if user.get("employment_end"):
        from zoneinfo import ZoneInfo
        if str(user["employment_end"])<=datetime.now(ZoneInfo("Europe/Istanbul")).date().isoformat():raise HTTPException(status_code=401,detail="Personelin ayrılma tarihi geçmiş.")
    pos = str(user.get("position") or "").lower()
    is_superuser = pos in {"moderator", "wfm", "manager", "assistant_manager", "planning_manager"}
    is_mod = pos == "moderator"

    base = {
        "username": user.get("username"),
        "company":user.get("company"),
        "employment_start":user.get("employment_start"),
        "sicil_no":user.get("sicil_no") or str(user.get("employee_id")),
        "employee_id": user.get("employee_id"),
        "full_name": user.get("full_name"),
        "position": pos,
        "work_type": user.get("work_type"),
        "is_superuser": is_superuser,
    }

    if not is_mod:
        base.update({
            "team_lead": user.get("team_lead"),
            "manager": user.get("manager"),
            "location": user.get("location"),
            "language": user.get("language"),
        })

    if user.get('_actor_username'):base['_actor_username']=user['_actor_username']
    return base

@app.get("/auth/demo_users")
def auth_demo_users(limit: int = 20):
    """Sadece demo amaçlı: ilk N kullanıcıyı döndürür."""
    from ortak.calisma_modu import demo_enabled
    if not demo_enabled():raise HTTPException(status_code=403,detail="Kurumsal modda demo hesap listesi kapalı.")
    with _conn() as con:
        con.row_factory = sqlite3.Row
        cur = con.cursor()
        cur.execute("""
            SELECT u.username, e.full_name, e.position, e.location, e.team_lead, e.manager
            FROM users u JOIN employees e ON e.employee_id = u.employee_id
            WHERE u.is_active=1
            ORDER BY e.employee_id ASC
            LIMIT ?
        """, (int(limit),))
        rows = [dict(r) for r in cur.fetchall()]
        return {"items": rows, "default_password": "1234"}


def _planning_role(user):
    if str(user.get('position') or '').lower() not in {'wfm','manager','assistant_manager','moderator'}:
        raise HTTPException(status_code=403,detail='Bu servis planlama rollerine açıktır.')


@app.get('/forecast-ledger/runs')
def forecast_ledger_runs(user: Dict[str,Any] = Depends(_auth_required)):
    _planning_role(user)
    from ortak.tahmin_kayit_servisi import runs
    return {'items':runs()}


@app.get('/forecast-ledger/runs/{run_id}/slots')
def forecast_ledger_slots(run_id: str,user: Dict[str,Any] = Depends(_auth_required)):
    _planning_role(user)
    import json
    from ortak.tahmin_kayit_servisi import slots
    return {'items':json.loads(slots(run_id).to_json(orient='records'))}


@app.post('/actuals/intervals')
def actual_intervals(body: Dict[str,Any],user: Dict[str,Any] = Depends(_auth_required)):
    _planning_role(user)
    import pandas as pd
    from ortak.tahmin_kayit_servisi import ingest_actuals
    try:return {'updated':ingest_actuals(pd.DataFrame(body.get('rows',[])))}
    except (ValueError,TypeError) as exc:raise HTTPException(status_code=400,detail=str(exc))

@app.get('/auth/switch-users')
def switch_users(user=Depends(_auth_required)):
    if user.get('position')!='moderator' or user.get('_actor_username'):raise HTTPException(403,'Asıl moderatör oturumu gerekli.')
    from ortak.personel_deposu import list_people
    return {'items':[{k:p.get(k) for k in ('username','full_name','position')} for p in list_people({'auth_db_path':str(AUTH_DB_PATH)}) if p['position']!='moderator']}

@app.post('/auth/switch-user')
def switch_user(body:Dict[str,Any],user=Depends(_auth_required)):
    if user.get('position')!='moderator' or user.get('_actor_username'):raise HTTPException(403,'Asıl moderatör oturumu gerekli.')
    target=_get_user_by_username(str(body.get('username','')))
    if not target or not target.get('is_active'):raise HTTPException(400,'Aktif kullanıcı seçin.')
    profile=auth_me(target);profile['_actor_username']=user['username']
    from ortak.roller_ve_yetkiler import init_governance,append_audit
    from ortak.calisma_alani_deposu import DEFAULT_DB,connect
    init_governance(DEFAULT_DB)
    with connect(DEFAULT_DB) as db:append_audit(db,'Moderatör kullanıcı görünümü',user,{'target':target['username']})
    return {'access_token':_create_token({'sub':target['username'],'actor_sub':user['username']}),'profile':profile}


@app.post('/actuals/statuses')
def actual_statuses(body:Dict[str,Any],user=Depends(_auth_required)):
    if user.get('position') not in {'wfm','planning_manager'}:raise HTTPException(403,'Statü gerçekleşmelerini Planlama besler.')
    from ortak.statu_gecmisi import ingest
    from ortak.calisma_alani_deposu import DEFAULT_DB
    try:return {'updated':ingest({'workspace_db_path':str(DEFAULT_DB),'profile':user},body.get('rows',[]))}
    except (ValueError,KeyError,TypeError) as e:raise HTTPException(400,str(e))
