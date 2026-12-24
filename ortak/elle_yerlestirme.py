# Ortak / Elle Yerlestirme — bu ekranın / servisin uygulama kodu.
from copy import deepcopy
import pandas as pd
from ortak.planlama import LEAVE_LABELS
from modules.vardiya_plani.planlama_verileri import collect_inputs
from modules.vardiya_plani.vardiya_motoru import generate_plan


def max_shift_hours(rules,group,kind='WORK'):
    """Kural setinde bu grup için izin verilen en uzun vardiya (saat)."""
    rule=rules['work_type'][group]
    hours=float(rule.get('shift_total_hours_max',rule.get('shift_total_hours',7)))
    if kind=='MESAI' and group=='fulltime' and rules.get('capacity'):
        hours=max(hours,float(rule.get('shift_total_hours',9))+float(rules['capacity'].get('max_extension_hours',3)))
    return hours


def add_hours(clock,hours):
    minute=clock.hour*60+clock.minute+round(hours*60)
    return type(clock)(minute//60%24,minute%60)


def prepare_manual(state,employee_ids,start,end,kind,begin=None,finish=None,note=''):
    from ortak.donem_kilitleri import assert_can_plan
    employee_ids = list(map(str,employee_ids))
    selected = set(employee_ids)
    langs = {p.get('language') or 'tr' for p in state.get('employees_cache',[]) if str(p['employee_id']) in selected}
    scope = {lang:lang in langs for lang in {'tr','en','ar','training','outbound','other'}|langs}
    manual = dict(state,planning_languages=scope,foreign_language_reserved_ids={},foreign_language_transferred_ids={})
    assert_can_plan(manual)
    if pd.Timestamp(start)>pd.Timestamp(end) or pd.Timestamp(start)<pd.Timestamp(state['plan_ctx']['start']) or pd.Timestamp(end)>pd.Timestamp(state['plan_ctx']['end']):
        raise ValueError('Elle giriş seçili plan dönemi içinde olmalı.')
    staff,fixed,history,unavailable,source_issues=collect_inputs(manual)
    people={str(e['employee_id']):e for e in staff}
    rows={}
    foreign_rows = [r for plan in (state.get('foreign_language_plans') or {}).values() for r in plan.get('plan',[])]
    for r in [*foreign_rows,*state.get('published_shift_plan',[]),*state.get('draft_shift_plan',[]),*fixed]:
        if str(r['employee_id']) not in people:continue
        if r.get('source')=='auto' and r.get('shift_code')=='OFF':continue
        rows[(str(r['employee_id']),str(r['date']))]=deepcopy(r)
    warnings=[];candidates=[]
    for eid in dict.fromkeys(map(str,employee_ids)):
        if eid not in people:raise ValueError('Seçili personel planlama listesinde bulunamadı.')
        person=people[eid];rule=state['shift_rules']['work_type'][person['work_type']]
        for day in pd.date_range(start,end):
            key=(eid,str(day.date()))
            if key in rows:
                old=rows[key];label=(f"{old['start']}–{old['end']}" if old.get('start') and old.get('end') else old.get('shift_code','Kayıt'))
                warnings.append({'Personel':person['full_name'],'employee_id':eid,'Sicil no':people[eid].get('sicil_no',eid),'Kullanıcı adı':people[eid].get('username',''),'Tarih':key[1],'Vardiya':label,'Neden yazılmadı?':'Bu gün zaten dolu; mevcut kayıt korundu.','Tür':'Engel'});continue
            a,b=None,None
            if kind in {'WORK','GECE','MESAI'}:
                if begin is None:a=state['shift_rules']['general'].get('night_window_start','00:00') if kind=='GECE' else state['shift_rules']['general'].get('weekend_general_start' if day.weekday()>=5 else 'weekday_general_start','08:00')
                else:a=begin.strftime('%H:%M') if hasattr(begin,'strftime') else str(begin)
                if finish is not None:b=finish.strftime('%H:%M') if hasattr(finish,'strftime') else str(finish)
                elif kind=='GECE':b=state['shift_rules']['general']['night_window_end']
                else:
                    minute=int(a[:2])*60+int(a[3:])+int(60*float(rule.get('shift_total_hours',rule.get('shift_total_hours_max',7))))
                    b=f'{minute//60%24:02d}:{minute%60:02d}'
            candidates.append({'employee_id':eid,'date':key[1],'shift_code':kind,'start':a,'end':b,'source':'manual_candidate','note':note,**({'night_exit':True} if kind=='GECE' else {})})
    if not candidates:return [],warnings
    result=generate_plan(staff,__import__('ortak.plan_ihtiyaci',fromlist=['demand']).demand(state),state['shift_rules'],list(state['shift_rules']['work_type']),
                         state['plan_ctx']['start'],state['plan_ctx']['end'],fixed=list(rows.values())+candidates,
                         history=history,unavailable=unavailable,auto_fill=False,hour_targets=state.get('group_hour_targets',[]),
                         languages=scope,exclude_early_hours=state.get('planning_exclude_early_hours',False),reject_invalid_sources=('manual_candidate',))
    for issue in result['issues']:
        if issue.get('source')=='manual_candidate':
            eid=issue['employee_id'];warnings.append({'Personel':people[eid]['full_name'],'employee_id':eid,'Sicil no':people[eid].get('sicil_no',eid),'Kullanıcı adı':people[eid].get('username',''),'Tarih':issue['date'],'Vardiya':f"{issue.get('start') or '—'}–{issue.get('end') or '—'}",'Neden yazılmadı?':issue['Sorun'],'Tür':'Uyarı' if issue.get('severity')=='warning' else 'Engel'})
    additions=[dict(r,source='manual_single') for r in result['plan'] if r.get('source')=='manual_candidate']
    return additions,warnings
