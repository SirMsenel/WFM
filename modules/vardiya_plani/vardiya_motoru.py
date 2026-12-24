# Vardiya Plani / Vardiya Motoru — bu ekranın / servisin uygulama kodu.
"""Data-source-independent, deterministic half-hour demand scheduler.

Greedy coverage maximisation, not a proof of a globally optimal roster.
All timestamps are local, naive datetimes, as in the source application.
"""
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
import math

import numpy as np
import pandas as pd
from ortak.personel_esleme import key as normalized_key, staff_record, text


MANUAL_PENDING_NOTE = "Elle vardiya bekleniyor"
NON_WORK = {"TASINMA_IZNI", "OFF", "YILLIK_IZIN", "EVLILIK_IZNI", "MAZERET_IZNI", "RAPOR", "UCRETSIZ_IZIN", "DOGUM_IZNI", "SINAV", "DERS", "BAYRAM"}


def minutes(value):
    h, m = map(int, str(value).strip().split(":"))
    if not 0 <= h <= 24 or not 0 <= m < 60 or (h == 24 and m):
        raise ValueError(f"Geçersiz saat: {value}")
    return h * 60 + m


def untimed_status(row):
    code = str(row.get("shift_code", "")).strip()
    if code in NON_WORK:
        return True
    if code in {"WORK", "GECE", "MESAI"}:
        return False
    if normalized_key(code) not in {"ci", "ti", "fazlaca", "egitim", "istifa"}:
        return False
    return any(text(row.get(k)) in ("", "-", "—") for k in ("start","end"))


def bounds(row):
    if untimed_status(row):
        return None
    day = date.fromisoformat(str(row["date"])[:10])
    start, end = minutes(row["start"]), minutes(row["end"])
    if start == end:
        raise ValueError("Başlangıç ve bitiş aynı olamaz.")
    if end < start:
        # Eski, başlangıç tarihli arşivler değişmez. Yeni GECE kaydı çıkış günündedir.
        if row.get('shift_code') == 'GECE' and row.get('night_exit'):
            day -= timedelta(days=1)
        end += 1440
    base = datetime.combine(day, time())
    return base + timedelta(minutes=start), base + timedelta(minutes=end)


def _overlap(a, b):
    return a[0] < b[1] and b[0] < a[1]


def _limit(value):
    result = minutes(value)
    return result + 1440 if result < 8 * 60 else result


def weekly_work_days(group, rule):
    """Grup kuralındaki OFF sayısından haftalık çalışma günü sayısı."""
    limit = min(int(rule.get('max_days_per_week',rule.get('max_days_per_week_default',7))),7-int(rule.get('min_off_days',0)))
    if group == 'fulltime':
        return min(6,7-int(rule.get('min_off_days',1))) if rule.get('allow_6th_day',False) else min(5,limit)
    return limit


def generate_plan(employees, demand, rules, group_order, start, end, fixed=(),
                  history=(), unavailable=None, auto_fill=True, strict_capacity=True, hour_targets=(), languages=None, exclude_early_hours=False, reject_invalid_sources=(), auto_night=False,auto_excluded_ids=(),gap_overstaff_limit=None,prioritize_first_seat=False):
    """Return plan/coverage/issues. Never mutates caller-owned rows or tables.

    Fixed rows are ordered by source precedence. Conflicting rows are reported
    and the earlier row wins. Outside-period history supplies week/rest limits.
    Unavailable maps employee IDs to absolute datetime intervals.
    """
    start, end = pd.Timestamp(start).date(), pd.Timestamp(end).date()
    fixed, history = list(fixed), list(history);auto_excluded_ids={str(eid) for eid in auto_excluded_ids}
    if start > end or (end - start).days > 92:
        raise ValueError("Plan dönemi 1–93 gün arasında olmalı.")
    groups = rules.get("work_type", {})
    if len(group_order) != len(groups) or set(group_order) != set(groups):
        raise ValueError("Tüm çalışma grupları birer kez sıralanmalı.")
    staff = {}
    for emp in employees:
        if emp.get("position", "agent") != "agent":
            continue
        emp = staff_record(emp)
        eid = str(emp["employee_id"])
        if eid in staff:
            raise ValueError(f"Tekrarlanan personel kimliği: {eid}")
        if emp.get("work_type") not in groups:
            raise ValueError(f"Personel {eid}: çalışma grubu kurallarda yok.")
        staff[eid] = emp
    if not staff:
        raise ValueError("Planlanabilecek agent bulunamadı.")
    from ortak.vardiya_kosullari import annual_off, counts, respects, support, night_block
    fixed = annual_off(fixed, staff.values())
    def on_line(eid, day):
        return counts(staff[eid], day, rules)

    df = demand.copy()
    if not {"Tarih", "Slot", "Planlanan Agent"} <= set(df):
        raise ValueError("İhtiyaç tablosunda Tarih, Slot, Planlanan Agent gerekli.")
    df["Tarih"] = pd.to_datetime(df["Tarih"], errors="raise").dt.date
    df = df[df["Tarih"].between(start, end)].sort_values(["Tarih", "Slot"]).reset_index(drop=True)
    if df.empty or df.duplicated(["Tarih", "Slot"]).any():
        raise ValueError("İhtiyaç tablosu boş veya aynı tarih/slot birden fazla kez var.")
    slots = pd.to_numeric(df["Slot"], errors="raise").to_numpy(dtype=float)
    required = pd.to_numeric(df["Planlanan Agent"], errors="raise").to_numpy(dtype=float)
    if (not np.isfinite(slots).all() or not np.isfinite(required).all()
            or ((slots < 1) | (slots > 48) | (slots % 1 != 0)).any()
            or (required < 0).any()):
        raise ValueError("Slot 1–48 arası tamsayı, ihtiyaç sonlu ve negatif olmayan sayı olmalı.")
    required = np.ceil(required).astype(int)
    ceiling=df["Kapasite tavanı"].to_numpy(float) if "Kapasite tavanı" in df else None
    # "Taban": fazla personel sınırından bağımsız, her dilimde bulunması gereken en az kişi.
    floor=df["Taban"].to_numpy(float) if "Taban" in df else None
    df["Slot"] = slots.astype(int)
    slot_starts = [datetime.combine(d, time()) + timedelta(minutes=(int(s)-1)*30)
                   for d, s in zip(df["Tarih"], slots)]
    stamp = np.array(slot_starts, dtype="datetime64[m]")
    covered = np.zeros(len(df), dtype=int)
    effective=~df['Slot'].between(7,16).to_numpy() if exclude_early_hours else np.ones(len(df),dtype=bool)
    unavailable = {str(eid): list(intervals) for eid, intervals in (unavailable or {}).items()}
    # A day off/leave is a full calendar-day exclusion, including work which
    # started on the previous date and continues past midnight.
    adjacent_history = [r for r in history if not str(start) <= str(r.get("date", ""))[:10] <= str(end)]
    for raw in fixed + adjacent_history:
        if untimed_status(raw):
            try:
                day = date.fromisoformat(str(raw["date"])[:10])
                base = datetime.combine(day, time())
                unavailable.setdefault(str(raw.get("employee_id")), []).append((base, base+timedelta(days=1)))
            except (ValueError, KeyError, TypeError):
                pass  # Invalid rows are reported by the regular input pass.
    plan, issues = [], []
    by_employee = defaultdict(list)
    occupied = set()
    general = rules.get("general", {})
    boost = rules.get("boosts", {})

    def night_pattern_days(eid):
        token=str(staff.get(str(eid),{}).get('sicil_no') or eid)
        return {1,2,3} if sum(map(ord,token))%2==0 else {4,5,6,0}

    def standard_night(row):
        return row.get('shift_code')=='GECE' and not row.get('extra_night')

    def friday_rule(group):
        cfg=rules.get('friday',{});specific=cfg.get('group_rules',{}).get(group)
        if specific is not None:return specific
        return {'avoid_male_midday':cfg.get('prefer_women_midday',False) or cfg.get('block_men_midday',False),'hard':cfg.get('block_men_midday',False)}

    def friday_priority(eid,day):
        emp=staff[eid];return day.weekday()==4 and friday_rule(emp.get('work_type')).get('avoid_male_midday') and emp.get('gender')=='Kadın'

    def issue(row, reason):
        issues.append({"source":row.get("source"),"start":row.get("start"),"end":row.get("end"),"shift_code":row.get("shift_code"),"employee_id": str(row.get("employee_id", "")),
                       "date": str(row.get("date", "")), "Sorun": reason,"severity":"warning" if str(reason).startswith("Soft kural:") else "error","override_required":bool(groups.get(staff.get(str(row.get("employee_id")),{}).get("work_type"),{}).get("override_required_if_violate",True))})

    index_cache={}
    def indices(interval):
        a, b = map(lambda x: np.datetime64(x, "m"), interval)
        key=(int(a.astype('int64')),int(b.astype('int64')))
        cached=index_cache.get(key)
        if cached is None:
            cached=np.flatnonzero((stamp >= a) & (stamp + np.timedelta64(30, "m") <= b));index_cache[key]=cached
        return cached

    def violations(row, prior):
        eid = str(row["employee_id"])
        emp = staff[eid]
        group = emp["work_type"]
        rule = groups[group]
        day = date.fromisoformat(str(row["date"])[:10])
        interval = bounds(row)
        if interval is None:
            return []
        problems = []
        for req in emp.get('time_requests', []):
            if not respects(req, row, interval):
                problems.append('Saat koşulu karşılanmıyor · '+req['condition_label'])
        duration = (interval[1] - interval[0]).total_seconds() / 3600
        max_hours = float(rule.get("shift_total_hours_max", rule.get("shift_total_hours", 24)))
        if group=='fulltime' and row.get('shift_code')=='MESAI' and rules.get('capacity'):
            max_hours=max(max_hours,float(rule.get('shift_total_hours',9))+float(rules['capacity'].get('max_extension_hours',3)))
        if row.get('shift_code')=='GECE':
            ns=minutes(general.get('night_window_start','00:00'));ne=minutes(general.get('night_window_end','08:00'))
            max_hours=((ne-ns)%1440 or 1440)/60
        if emp.get('employment_start') and day<date.fromisoformat(str(emp['employment_start'])[:10]):problems.append('İşe giriş tarihinden önce çalışma yazılamaz')
        if emp.get('employment_end') and day>=date.fromisoformat(str(emp['employment_end'])[:10]):problems.append('Ayrılma tarihinde veya sonrasında çalışma yazılamaz')
        if duration > max_hours:
            problems.append(f"Günlük süre sınırı aşılıyor: {duration:g} saat; izin verilen en fazla {max_hours:g} saat")
        if row.get("shift_code") not in {"MESAI", "GECE"} and "shift_total_hours" in rule and not rule.get("allow_flexible_hours") and not row.get("attendance_adjusted") and duration != float(rule["shift_total_hours"]):
            problems.append("Sabit vardiya süresi sağlanmıyor")
        night = row.get("shift_code") == "GECE"
        if night:
            nr = rules.get("night", {})
            extra = row.get('extra_night') and group == 'dis_kaynak'
            if not nr.get("enabled", True) or (not extra and (group not in nr.get("allowed_work_types", ["akademi"]) or not rule.get("night_allowed", False))):
                problems.append("Bu grup için gece vardiyasına izin yok")
            if 'night_window_start' in general and 'night_window_end' in general:
                begin=minutes(row['start']);finish=begin+duration*60
                ns,ne=minutes(general['night_window_start']),minutes(general['night_window_end'])
                if ne<=ns:
                    ne+=1440
                if begin<ns or finish>ne:
                    problems.append('Gece vardiyası tanımlı gece saatleri dışında')
        nr = rules.get('night', {})
        if nr.get('weekly_pattern_enabled'):
            off = night_block(day)[1] if standard_night(row) else ()
            if any((other_day in off and bounds(other)) or
                   (standard_night(other) and day in night_block(other_day)[1])
                   for other in prior
                   for other_day in [date.fromisoformat(str(other['date'])[:10])]):
                message='Gece bloğuna bağlı OFF gününde çalışma var'
                problems.append(message if nr.get('weekly_pattern_hard') else 'Soft kural: '+message)
        if not night:
            earliest = minutes(general.get("weekend_general_start" if day.weekday() >= 5 else "weekday_general_start", "08:00"))
            begin = minutes(row["start"])
            early_boost = (group == "fulltime" and day.weekday() < 5 and begin == 420
                           and boost.get("weekday_0700_fulltime_extra_enabled", False))
            if begin < earliest and not early_boost:
                problems.append("Genel başlangıç saatinden erken")
            finish = minutes(row["end"])
            if finish <= begin:
                finish += 1440
            if finish > _limit(general.get("global_latest_end", "03:00")):
                problems.append("Genel bitiş sınırı aşılıyor")
            if rule.get("max_end_time") and finish > _limit(rule["max_end_time"]):
                problems.append(("" if rule.get("max_end_is_hard",True) else "Soft kural: ")+"Grup bitiş sınırı aşılıyor")
            if not rule.get('night_allowed',False):
                ns=minutes(general.get('night_window_start','00:00'))
                night_boundary=ns if ns>=12*60 else ns+1440
                if finish>night_boundary:
                    problems.append('Gece çalışması yasak olan grup gece dilimine taşıyor')
        friday=friday_rule(group)
        if day.weekday()==4 and friday.get('avoid_male_midday') and staff[eid].get('gender')=='Erkek' and interval[0]<datetime.combine(day,time(14)) and datetime.combine(day,time(12))<interval[1]:problems.append(('' if friday.get('hard') else 'Soft kural: ')+'Cuma 12:00–14:00 erkek personel kısıtı')
        if any(_overlap(interval, block) for block in unavailable.get(eid, [])):
            problems.append("Ders/sınav, ulaşım veya yurt giriş saati kısıtıyla çakışıyor")
        week = day.isocalendar()[:2]
        working_days = {date.fromisoformat(str(r["date"])[:10]) for r in prior if bounds(r)}
        max_days = weekly_work_days(group,rule)
        if len({d for d in working_days | {day} if d.isocalendar()[:2] == week}) > max_days:
            problems.append(f"Haftalık çalışma günü sınırı aşılıyor: en fazla {max_days} gün")
        consecutive=min(6,int(rule.get('max_consecutive_days',max_days)))
        all_work=working_days|{day};left=day;right=day
        while left-timedelta(days=1) in all_work:left-=timedelta(days=1)
        while right+timedelta(days=1) in all_work:right+=timedelta(days=1)
        count=(right-left).days+1
        if count>consecutive:
            problems.append(f'Üst üste çalışma sınırı aşılıyor: {count} gün; en fazla {consecutive} gün')
        rest = max(11., float(rule.get("min_rest_hours", 11)))
        for other in prior:
            oi = bounds(other)
            if oi is None:
                continue
            if _overlap(interval, oi):
                problems.append("Başka vardiyayla çakışıyor")
                break
            gap = min(abs((interval[0]-oi[1]).total_seconds()), abs((oi[0]-interval[1]).total_seconds())) / 3600
            if gap < rest:
                problems.append(f"Minimum dinlenme süresi sağlanmıyor: {gap:g} saat; en az {rest:g} saat olmalı")
                break
        from ortak.calisma_sureleri import overlap_hours
        for target in hour_targets:
            if target['group']!=group or not overlap_hours(row,target['start'],target['end']):continue
            total=sum(overlap_hours(r,target['start'],target['end']) for r in prior)+overlap_hours(row,target['start'],target['end'])
            if total>float(target['hours'])+1e-9:
                problems.append(f"Dönem çalışma süresi aşılıyor: {total:g} saat / {float(target['hours']):g} saat")
        return problems

    for raw in history:
        row = dict(raw)
        eid = str(row.get("employee_id"))
        if eid not in staff:
            continue
        try:
            day = date.fromisoformat(str(row["date"])[:10])
            interval = bounds(row)
            if not start <= day <= end:
                by_employee[eid].append(row)
                if interval:
                    covered[indices(interval)] += int(on_line(eid,day))
        except (ValueError, TypeError, KeyError) as exc:
            issue(row, f"Geçmiş vardiya okunamadı: {exc}")

    # Adjacent fixed records also constrain weekly limits and rest, even when
    # they have never been published or copied into the draft.
    outside_fixed = set()
    for raw in fixed:
        try:
            day = date.fromisoformat(str(raw["date"])[:10])
            eid = str(raw.get("employee_id"))
            if not start <= day <= end and eid in staff:
                row = dict(raw, employee_id=eid)
                interval = bounds(row)
                key = (eid, day)
                if key in outside_fixed:
                    continue
                outside_fixed.add(key)
                kept = []
                for old in by_employee[eid]:
                    if str(old.get("date")) == str(row["date"]):
                        old_interval = bounds(old)
                        if old_interval:
                            covered[indices(old_interval)] -= int(on_line(eid,day))
                    else:
                        kept.append(old)
                by_employee[eid] = kept + [row]
                if interval:
                    covered[indices(interval)] += int(on_line(eid,day))
        except (ValueError, TypeError, KeyError) as exc:
            issue(raw, f"Komşu sabit vardiya okunamadı: {exc}")

    for raw in fixed:
        row = dict(raw)
        eid = str(row.get("employee_id"))
        try:
            day = date.fromisoformat(str(row["date"])[:10])
            if not start <= day <= end:
                continue
            if eid not in staff:
                issue(row, "Personel listesinde bulunamayan sabit kayıt")
                continue
            row.update(employee_id=eid, date=day.isoformat(), group=staff[eid]["work_type"])
            interval = bounds(row)
            key = (eid, day)
            if key in occupied:
                existing = next(r for r in plan if (r["employee_id"], r["date"]) == (eid, day.isoformat()))
                if any(existing.get(k) != row.get(k) for k in ("shift_code", "start", "end")):
                    issue(row, "Öncelikli sabit kayıtla çakışma; ilk kayıt korundu")
                continue
            problems=violations(row, by_employee[eid])
            for reason in problems:issue(row, reason)
            if any(not p.startswith("Soft kural:") for p in problems) and row.get("source") in reject_invalid_sources:continue
            plan.append(row)
            occupied.add(key)
            by_employee[eid].append(row)
            if interval:
                covered[indices(interval)] += int(on_line(eid,day))
        except (ValueError, TypeError, KeyError) as exc:
            issue(row, f"Geçersiz sabit kayıt: {exc}")

    days = [start + timedelta(days=i) for i in range((end-start).days+1)]
    night_rules=rules.get('night',{})
    blocks=night_rules.get('enabled',True) and night_rules.get('weekly_pattern_enabled')
    hard_blocks=blocks and night_rules.get('weekly_pattern_hard')

    def reserve_rest(eid, rest):
        for d in rest:
            if start<=d<=end and (eid,d) not in occupied:
                off=dict(employee_id=eid,date=str(d),group=staff[eid]['work_type'],shift_code='OFF',
                         start=None,end=None,source='auto',note='Haftalık gece bloğu')
                plan.append(off)
                by_employee[eid].append(off)
                occupied.add((eid,d))

    if auto_fill and hard_blocks:
        for eid, records in list(by_employee.items()):
            for record in list(records):
                if standard_night(record):
                    reserve_rest(eid,night_block(date.fromisoformat(str(record['date'])[:10]))[1])

    if auto_fill and auto_night and night_rules.get('enabled',True):
        quota=night_rules.get(night_rules.get('mode','normal'),{})
        allowed=set(night_rules.get('allowed_work_types',[]))
        night_start=general.get('night_window_start','00:00');night_end=general.get('night_window_end','08:00')
        if blocks:
            # Aynı blok için tek kişi seçilir. Sınırdaki devam vardiyalarında
            # önceki yayın önceliklidir. Dönem dışına yeni kayıt yazılmaz.
            for full_block,rest in dict.fromkeys(night_block(d) for d in days):
                block=[d for d in full_block if start<=d<=end]
                for language,target in quota.items():
                    if not target or languages is not None and not languages.get(language,True):continue
                    entries=[]
                    for eid,p in staff.items():
                        if eid in auto_excluded_ids or (p.get('language') or 'tr')!=language:continue
                        if p['work_type'] not in allowed or not groups[p['work_type']].get('night_allowed'):continue
                        if not all(on_line(eid,d) for d in block):continue
                        previous={str(r['date']):r for r in by_employee[eid]}
                        continuity=sum(standard_night(previous.get(str(d),{})) for d in full_block)
                        if any(bounds(previous[str(d)]) for d in rest if str(d) in previous):continue
                        if any(support(p,d,rules) for d in rest):continue
                        entries.append((-continuity,block[0].weekday() not in night_pattern_days(eid),eid))
                    remaining={d:int(target)-sum(standard_night(r) and r['date']==str(d)
                               and (staff[r['employee_id']].get('language') or 'tr')==language for r in plan)
                               for d in block}
                    for _,__,eid in sorted(entries):
                        if max(remaining.values())<=0:break
                        existing={str(r['date']):r for r in by_employee[eid]}
                        proposed=[]
                        for d in block:
                            prior=existing.get(str(d))
                            if prior and standard_night(prior):continue
                            if prior or remaining[d]<=0:break
                            row=dict(employee_id=eid,date=str(d),group=staff[eid]['work_type'],shift_code='GECE',
                                     start=night_start,end=night_end,source='auto_night',night_exit=True,note='Haftalık gece bloğu')
                            if any(not x.startswith('Soft kural:') for x in violations(row,by_employee[eid]+proposed)):break
                            proposed.append(row)
                        else:
                            for r in proposed:
                                d=date.fromisoformat(r['date'])
                                remaining[d]-=1
                                plan.append(r)
                                by_employee[eid].append(r)
                                occupied.add((eid,d))
                                covered[indices(bounds(r))]+=1
                            reserve_rest(eid,rest)
        for day in ([] if hard_blocks else days):
            for language,needed in quota.items():
                needed=int(needed or 0)
                if not needed or languages is not None and not languages.get(language,True):
                    continue
                present=sum(1 for row in plan if row.get('shift_code')=='GECE' and not row.get('extra_night') and row['date']==str(day) and staff.get(str(row['employee_id']),{}).get('language')==language)
                candidates=[eid for eid,person in staff.items()
                            if eid not in auto_excluded_ids and on_line(eid,day)
                            and person.get('language','tr')==language and person.get('work_type') in allowed
                            and groups.get(person.get('work_type'),{}).get('night_allowed',False)
                            and (eid,day) not in occupied]
                candidates.sort(key=lambda eid:(day.weekday() not in night_pattern_days(eid),sum(1 for row in by_employee[eid] if bounds(row)),eid))
                for eid in candidates:
                    if present>=needed:break
                    row={'employee_id':eid,'date':str(day),'group':staff[eid]['work_type'],'shift_code':'GECE',
                         'start':night_start,'end':night_end,'source':'auto_night','night_exit':True,'note':'Gece kotası için otomatik yerleştirme'}
                    night_problems=violations(row,by_employee[eid])
                    if any(not p.startswith('Soft kural:') for p in night_problems):continue
                    plan.append(row);occupied.add((eid,day));by_employee[eid].append(row)
                    span=bounds(row);covered[indices(span)]+=1;present+=1
                    for problem in night_problems:issue(row,problem)
    def outstanding_load():
        if gap_overstaff_limit is None:
            return None
        remaining=np.where(effective,np.maximum(required-covered,0),0)
        return pd.Series(remaining).groupby(df['Tarih']).sum().to_dict()

    # Explicit 07:00 quota is placed before ordinary group filling. Otherwise an
    # earlier-priority group can consume every day slot before Full Time is tried.
    if auto_fill and 'fulltime' in group_order and boost.get('weekday_0700_fulltime_extra_enabled'):
        from ortak.off_dagilimi import plan_off_days
        early_members=[eid for eid,e in staff.items() if e['work_type']=='fulltime' and eid not in auto_excluded_ids]
        early_off=plan_off_days(early_members,staff,days,df,plan,rules,remaining_load=outstanding_load())
        duration=round(float(groups['fulltime'].get('shift_total_hours',9))*60)
        for day in days:
            if day.weekday()>=5:continue
            quota=int(boost.get('weekday_0700_fulltime_extra_count',0))
            used=sum(r['date']==str(day) and r.get('group')=='fulltime' and r.get('start')=='07:00' for r in plan)
            for eid in sorted(early_members,key=lambda e:(0 if friday_priority(e,day) else 1,sum((b[1]-b[0]).total_seconds() for r in by_employee[e] if (b:=bounds(r))),e)):
                if not on_line(eid,day):continue
                if used>=quota:break
                if (eid,day) in occupied or (eid,day) in early_off:continue
                finish=420+duration
                row={'employee_id':eid,'date':str(day),'group':'fulltime','shift_code':'WORK','start':'07:00','end':f'{finish//60%24:02d}:{finish%60:02d}','source':'auto','note':'07:00 takviye kotası'}
                span=bounds(row);ix=indices(span);active=ix[effective[ix]]
                expected=sum(not exclude_early_hours or not 180<=((420+offset)%1440)<480 for offset in range(0,duration,30))
                caps=np.full(len(active),int(rules.get('capacity',{}).get('max_overstaff',0)),dtype=int)
                caps[np.asarray([pd.Timestamp(stamp[j]).hour==7 for j in active])]=max(int(rules.get('capacity',{}).get('max_overstaff',0)),quota)
                if strict_capacity and (len(active)!=expected or (covered[active]+1>required[active]+caps).any()):continue
                early_problems=violations(row,by_employee[eid])
                if any(not p.startswith('Soft kural:') for p in early_problems):continue
                plan.append(row);occupied.add((eid,day));by_employee[eid].append(row);covered[ix]+=1;used+=1
                for problem in early_problems:issue(row,problem)
    def shift_options(group, day, durations):
        """Grubun o gün başlayabileceği, kesin saat sınırları içindeki vardiyalar."""
        rule = groups[group]
        latest = _limit(general.get('global_latest_end','03:00'))
        if rule.get('max_end_time') and rule.get('max_end_is_hard',True):
            latest = min(latest,_limit(rule['max_end_time']))
        if not rule.get('night_allowed',False):
            night = minutes(general.get('night_window_start','00:00'))
            latest = min(latest,night if night>=12*60 else night+1440)
        first = minutes(general.get('weekend_general_start' if day.weekday()>=5 else 'weekday_general_start','08:00'))
        for begin in range(math.ceil(first/30)*30,1440,30):
            for length in durations:
                finish = begin+length
                if finish <= latest:
                    row = dict(date=day.isoformat(),group=group,shift_code='WORK',source='auto',
                               start=f'{begin//60:02d}:{begin%60:02d}',end=f'{finish//60%24:02d}:{finish%60:02d}')
                    yield begin, length, row, indices(bounds(row))

    def crowding(length, ix):
        """İhtiyaç üstü yığılma; tek saatte toplanmasın diye karesiyle ölçülür."""
        excess = np.maximum(0,covered[ix]+1-required[ix])
        return int((excess**2).sum())+(length//30-len(ix))

    def complete_floor(group_durations):
        """Taban altındaki dilimleri, fazla personel sınırına bakmadan tamamla.

        Tercih edilen OFF günleri ve bütün kesin kişisel kurallar korunur.
        """
        for day in days:
            tried = set()
            while True:
                same_day = (df['Tarih']==day).to_numpy()
                low = same_day&effective&(covered<floor)
                if not low.any():
                    break
                options = []
                for group, durations in group_durations.items():
                    if day.weekday() in groups[group].get('preferred_off_days',[]):
                        continue
                    for begin, length, row, ix in shift_options(group,day,durations):
                        gain = int(low[ix].sum())
                        if gain and (group,begin,length) not in tried:
                            options.append(((-gain,crowding(length,ix),length,begin),group,begin,length,row,ix))
                placed = False
                for _, group, begin, length, template, ix in sorted(options,key=lambda item:item[0]):
                    free = [eid for eid,e in staff.items() if e['work_type']==group and eid not in auto_excluded_ids
                            and (eid,day) not in occupied and on_line(eid,day)]
                    # Ayrılmış OFF günü olmayan ve haftada en az çalışan önce denenir.
                    for eid in sorted(free,key=lambda e:((e,day) in reserved_off.get(group,()),sum(bool(bounds(r)) for r in by_employee[e]),e)):
                        row = dict(template,employee_id=eid,note='En az aktif personel kuralı')
                        found = violations(row,by_employee[eid])
                        if any(not x.startswith('Soft kural:') for x in found):
                            continue
                        plan.append(row)
                        by_employee[eid].append(row)
                        occupied.add((eid,day))
                        covered[ix] += 1
                        for problem in found:issue(row,problem)
                        placed = True
                        break
                    if placed:
                        break
                    tried.add((group,begin,length))
                if not placed and not retime_for_floor(day,same_day,group_durations):
                    break

    def retime_for_floor(day, same_day, group_durations):
        """Boşta uygun kişi yoksa o günün otomatik bir vardiyasını kaydır.

        Yalnızca taban açığı azalıyor ve toplam eksik artmıyorsa değiştirilir.
        """
        def gaps():
            active = same_day&effective
            return (float(np.maximum(0,floor-covered)[active].sum()),float(np.maximum(0,required-covered)[effective].sum()))
        before = gaps()
        moves = []
        for old in plan:
            if old['date']!=str(day) or old.get('source')!='auto' or old.get('shift_code')!='WORK' or not on_line(old['employee_id'],day):
                continue
            eid = old['employee_id']
            old_ix = indices(bounds(old))
            others = [r for r in by_employee[eid] if r is not old]
            covered[old_ix] -= 1
            for begin, length, row, ix in shift_options(old['group'],day,group_durations.get(old['group'],())):
                covered[ix] += 1
                after = gaps()
                covered[ix] -= 1
                if after[0]<before[0] and after[1]<=before[1]:
                    moves.append(((after,crowding(length,ix),eid,begin,length),old,dict(row,employee_id=eid,note='En az aktif personel kuralı'),others,old_ix,ix))
            covered[old_ix] += 1
        for _, old, row, others, old_ix, ix in sorted(moves,key=lambda item:item[0]):
            if violations(row,others):
                continue
            covered[old_ix] -= 1
            covered[ix] += 1
            old.update(row)  # plan ve by_employee aynı kaydı paylaşır
            return True
        return False

    group_durations = {}

    def complete_weeks(group, members, off_days, durations):
        """İhtiyaç dolduğu için boş kalan günlere de vardiya yaz.

        Aksi hâlde kişinin ayrılmış OFF günlerine, ihtiyaç kalmadığı için yazılamayan
        günler de OFF olarak eklenir ve haftalık OFF sayısı kuralın üzerine çıkar.
        Vardiya, açığı en çok kapatan ve fazlayı en az yığan saate yerleştirilir.
        """
        rule = groups[group]
        weeks = defaultdict(list)
        for day in days:
            weeks[day.isocalendar()[:2]].append(day)
        for week in (w for w in weeks.values() if len(w)==7):
            target = min(6,weekly_work_days(group,rule))
            for eid in members:
                def free_days():
                    return [d for d in week if (eid,d) not in occupied and (eid,d) not in off_days and on_line(eid,d)]
                working = sum(bool(bounds(r)) for r in by_employee[eid] if date.fromisoformat(str(r['date'])[:10]) in week)
                while working < target:
                    options = []
                    blocked = Counter()
                    for day in free_days():
                        preferred = day.weekday() in rule.get('preferred_off_days',[])
                        for begin, length, row, ix in shift_options(group,day,durations):
                            # İhtiyacı bilinmeyen saate (dönemin son gecesi) taşan vardiya yazılmaz.
                            if len(ix) != length//30:
                                continue
                            active = ix[effective[ix]]
                            gain = int(np.count_nonzero(covered[active]<required[active]))
                            row.update(employee_id=eid,note='Haftalık çalışma günü tamamlandı')
                            options.append(((preferred,-gain,crowding(length,ix),day,begin,-length),row,ix))
                    for _, row, ix in sorted(options,key=lambda item:item[0]):
                        found = violations(row,by_employee[eid])
                        if any(not x.startswith('Soft kural:') for x in found):
                            blocked.update(x.split(':')[0] for x in found if not x.startswith('Soft kural:'))
                            continue
                        plan.append(row)
                        by_employee[eid].append(row)
                        occupied.add((eid,date.fromisoformat(row['date'])))
                        covered[ix] += 1
                        for problem in found:issue(row,problem)
                        break
                    else:
                        # İzinli/dolu günler değil, kuralların engellediği günler bildirilir.
                        if blocked:
                            issues.append({'employee_id':eid,'date':str(week[0]),'severity':'warning','override_required':False,
                                           'Sorun':f"Haftalık OFF sayısı {7-target} gün hedefinin üzerinde; {target-working} güne vardiya yazılamadı: "+blocked.most_common(1)[0][0]})
                        break
                    working += 1

    passes = [(group, False) for group in group_order] if auto_fill else []
    reserved_off = {}
    if auto_fill and gap_overstaff_limit is not None:
        passes.extend((group, True) for group in group_order)
    for group, recover in passes:
        rule = groups[group]
        max_hours = float(rule.get("shift_total_hours_max", rule.get("shift_total_hours", 0)))
        if not 0 < max_hours <= 24:
            raise ValueError(f"{group}: geçersiz vardiya süresi")
        if 'shift_total_hours' in rule:
            fixed_minutes = round(float(rule['shift_total_hours']) * 60)
            durations = range(fixed_minutes, round(max_hours*60)+1, 30) if rule.get('allow_flexible_hours') else [fixed_minutes]
        else:
            durations = range(max(30, round(float(rule.get('min_shift_hours', .5))*60)), round(max_hours*60)+1, 30)
        members = [eid for eid, emp in staff.items() if emp["work_type"] == group and eid not in auto_excluded_ids]
        from ortak.off_dagilimi import plan_off_days
        if not recover:
            reserved_off[group] = plan_off_days(members,staff,days,df,plan,rules,remaining_load=outstanding_load())
        off_days = reserved_off[group]
        # Hatta sayılmayan çalışanlar da normal süre, OFF, okul ve dinlenme
        # kontrollerinden geçer. Destek günü varsa o güne öncelik verilir.
        if not recover and (rules.get('support_days') or rules.get('call_capacity')):
            for eid in members:
                person = staff[eid]
                for day in sorted(days,key=lambda d:not support(person,d,rules)):
                    helping = support(person,day,rules)
                    if on_line(eid,day) or (eid,day) in occupied or ((eid,day) in off_days and not helping):
                        continue
                    if not helping:
                        # Çağrı kapasitesinden hariç tutulan personelin çalışma günü
                        # otomatik yazılmaz; planlayıcı Vardiya Saatleri'nden elle girer.
                        # Gün, elle kayıt gelene kadar yayını engelleyen bekleyen iştir.
                        plan.append(dict(employee_id=eid,date=str(day),group=group,shift_code='OFF',start=None,end=None,
                                         source='auto',note=MANUAL_PENDING_NOTE,manual_required=True))
                        occupied.add((eid,day))
                        issue(plan[-1],'Çağrı kapasitesinden hariç tutulan personel: elle vardiya bekleniyor')
                        continue
                    first = minutes(general.get('weekend_general_start' if day.weekday()>=5 else 'weekday_general_start','08:00'))
                    for begin in range(first,1440,30):
                        for length in reversed(durations):
                            finish = begin+length
                            if finish > _limit(general.get('global_latest_end','03:00')):
                                continue
                            row = dict(employee_id=eid,date=str(day),group=group,shift_code='WORK',
                                       start=f'{begin//60:02d}:{begin%60:02d}',end=f'{finish//60%24:02d}:{finish%60:02d}',
                                       source='auto',note='Destek' if helping else 'Çağrı kapasitesi dışında')
                            problems = violations(row,by_employee[eid])
                            if any(not x.startswith('Soft kural:') for x in problems):
                                continue
                            plan.append(row)
                            occupied.add((eid,day))
                            by_employee[eid].append(row)
                            for problem in problems: issue(row,problem)
                            break
                        if (eid,day) in occupied:
                            break
        if recover and not off_days:
            continue
        recovery_load=outstanding_load() if recover else None
        day_order=sorted(days,key=lambda d:-recovery_load.get(d,0)) if recovery_load else days
        for day in day_order:
            potential_start=np.datetime64(datetime.combine(day,time()),'m')
            potential_end=np.datetime64(datetime.combine(day,time())+timedelta(minutes=_limit(general.get('global_latest_end','03:00'))),'m')
            potential_ix=np.flatnonzero((stamp>=potential_start)&(stamp<potential_end)&effective)
            if not np.any(covered[potential_ix]<required[potential_ix]):continue
            # Least-worked person goes first; ties are stable between reruns.
            def worked(eid):
                return sum((b[1]-b[0]).total_seconds() for r in by_employee[eid] if (b := bounds(r)))
            ranked=None
            prefer_late=False
            for eid in sorted(members, key=lambda e: (0 if friday_priority(e,day) else 1,worked(e),e)):
                if not np.any(covered[potential_ix]<required[potential_ix]):break
                # Reconsider a provisional OFF if the employee still has enough
                # other days off. Fixed OFF entries are always occupied.
                if (eid, day) in occupied or not on_line(eid,day) or ((eid,day) in off_days) != recover:
                    continue
                if recover and day.weekday() in rule.get('preferred_off_days', []):
                    continue
                if ranked is None:
                    earliest = minutes(general.get("weekend_general_start" if day.weekday() >= 5 else "weekday_general_start", "08:00"))
                    starts = list(range(math.ceil(earliest/30)*30, 1440, 30))
                    if group == "fulltime" and day.weekday() < 5 and boost.get("weekday_0700_fulltime_extra_enabled"):
                        used = sum(r["date"] == day.isoformat() and r.get("group") == "fulltime" and r.get("start") == "07:00" for r in plan)
                        if used < int(boost.get("weekday_0700_fulltime_extra_count", 0)):
                            starts.insert(0, 420)
                    candidates = []
                    for begin in starts:
                        for duration in durations:
                            finish = begin + duration
                            if finish > _limit(general.get("global_latest_end", "03:00")):
                                continue
                            if rule.get("max_end_time") and rule.get("max_end_is_hard", True) and finish > _limit(rule["max_end_time"]):
                                continue
                            row = {"employee_id": eid, "date": day.isoformat(), "group": group,
                                   "shift_code": "WORK", "start": f"{begin//60:02d}:{begin%60:02d}",
                                   "end": f"{(finish//60)%24:02d}:{finish%60:02d}", "source": "auto", "note": ""}
                            interval = bounds(row)
                            ix = indices(interval)
                            active_ix=ix[effective[ix]]
                            gain = int(np.count_nonzero(covered[active_ix]<required[active_ix]))
                            if not gain:
                                continue
                            expected=duration//30
                            if exclude_early_hours:
                                expected=sum(not 180<=((begin+offset)%1440)<480 for offset in range(0,duration,30))
                            allowance=int(rules.get('capacity',{}).get('max_overstaff',0))
                            # Ana planda parçalı -1 açıkları kapatabilmek için,
                            # aradaki dolu dilimlerde kontrollü artıya izin verilir.
                            # Yabancı dil kendi kapasite sınırını kullanır.
                            if gap_overstaff_limit is not None:allowance=max(allowance,int(gap_overstaff_limit))
                            early_quota=group=='fulltime' and day.weekday()<5 and begin==420 and boost.get('weekday_0700_fulltime_extra_enabled')
                            caps=np.full(len(active_ix),allowance,dtype=int)
                            if early_quota:caps[np.asarray([pd.Timestamp(stamp[j]).hour==7 for j in active_ix])]=max(allowance,int(boost.get('weekday_0700_fulltime_extra_count',0)))
                            if ceiling is not None and (covered[active_ix]+1>ceiling[active_ix]).any():continue
                            if strict_capacity and (len(active_ix)!=expected or (covered[active_ix]+1>required[active_ix]+caps).any()):
                                continue
                            # Count all shift slots, including those outside the demand table.
                            excess = duration//30 - gain
                            daytime = (not rule.get("prefer_daytime") or
                                       (begin >= minutes(rule.get("daytime_window_start", "07:00"))
                                        and finish <= minutes(rule.get("daytime_window_end", "19:00"))))
                            early_needed=group=='fulltime' and day.weekday()<5 and begin==420 and boost.get('weekday_0700_fulltime_extra_enabled') and sum(r['date']==day.isoformat() and r.get('group')=='fulltime' and r.get('start')=='07:00' for r in plan)<int(boost.get('weekday_0700_fulltime_extra_count',0))
                            # Eşit kazanımlı Türkçe vardiyalarda günün iki ucunu sırayla kullan.
                            first_seats=int(np.count_nonzero((covered[active_ix]==0)&(required[active_ix]>0))) if prioritize_first_seat else 0
                            severity=float(np.minimum(1,(required[active_ix]-covered[active_ix]).clip(min=0)/np.maximum(1,required[active_ix])).sum()) if gap_overstaff_limit is not None else 0.
                            score = (first_seats,gain+len(stamp) if early_needed else gain, severity, -excess, int(daytime), begin if prefer_late else -begin)
                            candidates.append((score, row, ix))
                    ranked=sorted(candidates,key=lambda item:item[0],reverse=True)
                for score, template, ix in ranked:
                    row=dict(template,employee_id=eid)
                    problems=violations(row,by_employee[eid])
                    if any(not p.startswith('Soft kural:') for p in problems):
                        continue
                    plan.append(row)
                    by_employee[eid].append(row)
                    occupied.add((eid, day))
                    covered[ix] += 1
                    ranked=None
                    if gap_overstaff_limit is not None:prefer_late=not prefer_late
                    for problem in problems:issue(row,problem)
                    break

        group_durations[group] = durations
        if not recover:
            complete_weeks(group, members, off_days, durations)
    if auto_fill and floor is not None:
        complete_floor(group_durations)

    for eid in staff:
        for day in days:
            if (eid, day) not in occupied:
                plan.append({"employee_id": eid, "date": day.isoformat(), "group": staff[eid]["work_type"],
                             "shift_code": "OFF", "start": None, "end": None, "source": "auto", "note": ""})
    if auto_fill and boost.get('weekday_0700_fulltime_extra_enabled'):
        for day in days:
            if day.weekday()>=5:continue
            count=sum(r['date']==str(day) and r.get('group')=='fulltime' and r.get('start')=='07:00' for r in plan)
            target=int(boost.get('weekday_0700_fulltime_extra_count',0))
            if count<target:issue({'date':str(day)},f'Soft kural: 07:00 Full Time takviyesi {target} kişi; uygun yerleştirilen {count}.')
    night_rules=rules.get('night',{})
    targets=night_rules.get(night_rules.get('mode','normal'),{}) if night_rules.get('enabled') else {}
    if targets:
        for day in days:
            assigned=[r for r in plan if r['date']==day.isoformat() and r.get('shift_code')=='GECE' and not r.get('extra_night')]
            for language,needed in targets.items():
                if languages is not None and not languages.get(language,True):continue
                count=sum((staff[r['employee_id']].get('language') or 'tr')==language for r in assigned)
                if count!=int(needed):
                    issue({'date':day.isoformat()},f'Gece {language.upper()}: {needed} gerekli, {count} kesin kayıt var')
    for row in plan:
        row["full_name"] = staff[row["employee_id"]].get("full_name", row["employee_id"])
    df["İhtiyaç"] = required
    for row in plan:
        eid = str(row['employee_id'])
        if support(staff[eid],row['date'],rules):
            if bounds(row):
                row['support'] = True
            elif auto_fill:
                issue(row,'Destek görevi için uygun vardiya bulunamadı')
        else:
            row.pop('support',None)
        if not on_line(eid,row['date']):
            row['call_capacity'] = False
        else:
            row.pop('call_capacity',None)
    df["Atanan"] = covered
    df["Sayaca Dahil"] = effective
    df["Ham Eksik"] = np.maximum(0, required-covered)
    df["Eksik"] = np.where(effective,df["Ham Eksik"],0)
    df["Fazla"] = np.where(effective,np.maximum(0, covered-required),0)
    return {"plan": sorted(plan, key=lambda r: (r["date"], r["employee_id"])),
            "coverage": df, "issues": issues,"rules":rules,"history":history}
