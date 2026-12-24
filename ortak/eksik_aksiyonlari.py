# Ortak / Eksik Aksiyonlari — bu ekranın / servisin uygulama kodu.
"""Eksik İhtiyaç Aksiyonları — kural ihlali olmadan uygulanabilen somut öneriler."""
import pandas as pd
from ortak.planlama import preview_plan
from modules.vardiya_plani.planlama_verileri import collect_inputs,fingerprint
from modules.vardiya_plani.vardiya_motoru import generate_plan,bounds


def suggestions(state,day,start_slot,end_slot,source_mode='Her ikisi',allowed_groups=None,partial_block=False,exact_window=False):
    from ortak.donem_kilitleri import assert_can_plan
    assert_can_plan(state);current=preview_plan(state,True)
    staff,fixed,history,unavailable,_=collect_inputs(state)
    existing={(str(r['employee_id']),str(r['date'])):r for r in current['source_rows'] if not(r.get('source')=='auto' and r.get('shift_code')=='OFF')}
    capacity=state.get('shift_rules',{}).get('capacity',{});allow=int(capacity.get('max_overstaff',2));minimum=float(capacity.get('min_overtime_hours',.5));a=(int(start_slot)-1)*30;b=int(end_slot)*30;accepted=[];rejected=[]
    target_day = pd.Timestamp(day).normalize()
    daily = current['coverage'][pd.to_datetime(current['coverage']['Tarih']).dt.normalize()==target_day]
    slot_minutes = (daily.Slot.to_numpy()-1)*30
    available = daily['Atanan'].to_numpy()
    needed = daily['İhtiyaç'].to_numpy()
    deficit = daily['Eksik'].clip(upper=1).to_numpy()
    demand = __import__('ortak.plan_ihtiyaci',fromlist=['demand']).demand(state)
    for person in staff:
        eid=str(person['employee_id']);old=existing.get((eid,str(day)));rule=state['shift_rules']['work_type'][person['work_type']]
        if allowed_groups is not None and person['work_type'] not in allowed_groups:continue
        maximum=int(float(rule.get('shift_total_hours_max',rule.get('shift_total_hours',7)))*60)
        if old and source_mode=='Boş günü olanlar':continue
        if not old and source_mode=='Mevcut vardiyayı uzat':continue
        begin,finish=a,b if exact_window else max(b,a+round(minimum*60));kind='Boş güne blok mesai'
        if old:
            if old.get('source') in {'fixed_external','approved_request','published_fixed'} or not bounds(old):continue
            interval=bounds(old);oa=int((pd.Timestamp(interval[0])-pd.Timestamp(day)).total_seconds()/60);ob=int((pd.Timestamp(interval[1])-pd.Timestamp(day)).total_seconds()/60)
            if a>ob+60 or b<oa-60:continue
            begin=min(a,oa);finish=max(ob,finish);kind='Mevcut vardiyaya ek mesai'
            if person['work_type']=='fulltime' and capacity:maximum=max(maximum,round((float(rule.get('shift_total_hours',9))+float(capacity.get('max_extension_hours',3)))*60))
        if finish-begin>maximum:finish=begin+maximum
        if finish<=begin or (finish<b and not partial_block):continue
        # Aynı başlangıçla, grubun izin verdiği en uzun süreye kadar alternatif
        # bitişler denenir. Böylece akademi gibi esnek gruplar yalnızca ilk açık
        # kapanınca durmaz; +5 kişiye kadar kontrollü fazlayla bloğu tamamlar.
        oldspan=bounds(old) if old else None;best=None
        for candidate_finish in ([finish] if exact_window else range(finish,min(1440,begin+maximum)+1,30)):
            row={'employee_id':eid,'date':str(day),'shift_code':'MESAI','start':f'{begin//60:02d}:{begin%60:02d}','end':f'{candidate_finish//60%24:02d}:{candidate_finish%60:02d}','source':'capacity_candidate','note':'Eksik ihtiyaç için blok mesai'}
            added = (slot_minutes>=begin)&(slot_minutes+30<=candidate_finish)
            if oldspan:
                added &= (slot_minutes<oa)|(slot_minutes+30>ob)
            gain = float(deficit[added & (slot_minutes>=a) & (slot_minutes<b)].sum()) if exact_window else float(deficit[added].sum())
            bad = (available[added]+1>needed[added]+allow).any()
            if not bad and gain and (best is None or gain>best[0] or gain==best[0] and candidate_finish>best[1]):best=(gain,candidate_finish,row)
        if best is None:continue
        gain,_,row=best
        base=[r for (i,d),r in existing.items() if i==eid and d!=str(day)]
        ctx=state['plan_ctx'];result=generate_plan([person],demand,state['shift_rules'],list(state['shift_rules']['work_type']),ctx['start'],ctx['end'],fixed=base+[row],history=[r for r in history if str(r['employee_id'])==eid],unavailable=unavailable,auto_fill=False,hour_targets=state.get('group_hour_targets',[]),reject_invalid_sources=('capacity_candidate',))
        candidate_issues=[r for r in result['issues'] if r.get('source')=='capacity_candidate'];errors=[r for r in candidate_issues if r.get('severity')!='warning'];rejected.extend(errors)
        if exact_window and not old and b-a<round(minimum*60):
            candidate_issues.append({'severity':'warning','Sorun':f'Yeni ek mesai için en az {minimum:g} saat gerekli.'})
        accepted.append({'row':row,'before':old,'person':person,'kind':kind,'gain':gain/2,
                         'rule_status':'Kural dışı · onay gerekli' if candidate_issues else 'Kurallara uygun','violations':candidate_issues})
    return sorted(accepted,key=lambda p:(bool(p['violations']),-p['gain'])),rejected


def rule_badge(status):
    """Uygun öneri yeşil, kural dışı öneri kırmızı; renk tek başına anlam taşımaz, simge ve yazı da vardır."""
    from html import escape
    ok=status=='Kurallara uygun'
    ink,fill,edge,icon=('#17653f','#dff4e7','#8fd0a9','✓') if ok else ('#a32a21','#fde4e1','#eda39b','✕')
    return (f'<div class="wfm-rule-badge" style="display:flex;align-items:center;gap:8px;padding:7px 11px;border-radius:9px;background:{fill};'
            f'border:1px solid {edge};color:{ink};font-size:var(--wfm-fs-md);font-weight:700"><span aria-hidden="true">{icon}</span>{escape(str(status))}</div>')


def _suggestion_card(column,details):
    from html import escape
    card=column.container(border=True)
    left,right=card.columns([1.5,1],gap='small')
    left.markdown(f'<strong>{escape(str(details["Personel"]))}</strong><div style="font-size:var(--wfm-fs-xl);font-weight:700;color:#276572">{escape(details["Yeni saat"])}</div>',unsafe_allow_html=True)
    right.markdown(f'<div style="width:100%;height:38px;display:grid;place-items:center;background:#e8f2f4;color:#315f68;border-radius:9px;font-size:var(--wfm-fs-md);font-weight:650">{escape(str(details["Grup"]))}</div>',unsafe_allow_html=True)
    if details.get('Aksiyon'):card.caption(str(details['Aksiyon']))
    if details.get('Kural'):card.markdown(rule_badge(details['Kural']),unsafe_allow_html=True)
    if 'Kapatılacak personel-saat' in details:card.caption(f"{details['Kapatılacak personel-saat']:.1f} kişi-saat açık")
    return card,right


def _range_suggestions(st,key,day,selected,groups,slot_label,limit=6):
    """Seçili günün eksik bloklarını tarih ve saat aralığı öneri kartları olarak göster.

    Kartın düğmesi aralığı aşağıdaki başlangıç/bitiş seçimlerine yazar. Bu kartlar
    seçim kutularından önce çizildiği için oturum değerini burada değiştirmek güvenlidir.
    """
    from html import escape
    from ortak.cagri_tahmin_servisi import DAY_NAMES
    blocks=[]
    for first,last in groups:
        part=selected[selected.Slot.between(first,last)]
        blocks.append({'first':int(first),'last':int(last),'hours':float(part.Eksik.sum())/2,'peak':int(part.Eksik.max()),
                       'label':slot_label(first).split('–')[0]+'–'+slot_label(last).split('–')[1]})
    blocks=sorted(blocks,key=lambda b:(-b['hours'],b['first']))[:limit]
    if not blocks:return
    stamp=pd.Timestamp(day)
    st.markdown(f'**Önerilen saat aralıkları** · {stamp.strftime("%d.%m.%Y")} {DAY_NAMES[stamp.weekday()]}')
    st.caption('Eksik yarım saatler bloklara ayrıldı ve en çok açığı olandan başlayarak sıralandı. Bir aralığı seçince başlangıç ve bitiş saati doldurulur.')
    chosen=(st.session_state.get(key+'_from'),st.session_state.get(key+'_until'))
    palette=['#258f94','#7c69b0','#c07845','#398a60','#b06999','#5878aa']
    for offset in range(0,len(blocks),3):
        for col,(index,block) in zip(st.columns(3),enumerate(blocks[offset:offset+3],start=offset)):
            accent=palette[index%len(palette)];active=chosen==(block['first'],block['last'])
            with col.container(border=True):
                st.markdown(
                    f'<div style="display:flex;justify-content:space-between;align-items:center;color:{accent};font-size:var(--wfm-fs-sm);font-weight:700">'
                    f'<span>{escape(stamp.strftime("%d.%m.%Y"))} · {escape(DAY_NAMES[stamp.weekday()])}</span>'
                    f'<span style="padding:2px 8px;border-radius:999px;background:{accent}18">{index+1}. öncelik</span></div>'
                    f'<div style="margin-top:8px;padding:10px;border-radius:12px;background:#fff;border:1px solid {accent}33;text-align:center">'
                    f'<div style="font-size:var(--wfm-fs-2xl);font-weight:800;color:#294c5b;font-variant-numeric:tabular-nums">{escape(block["label"])}</div>'
                    f'<div style="font-size:var(--wfm-fs-xs);color:{accent};font-weight:700;margin-top:2px">{block["hours"]:.1f} kişi-saat açık · en yoğun {block["peak"]} kişi</div></div>',
                    unsafe_allow_html=True)
                if st.button('Seçili aralık' if active else 'Bu aralığı seç',key=f'{key}_pick_{day}_{block["first"]}_{block["last"]}',
                             use_container_width=True,disabled=active,type='secondary'):
                    st.session_state[key+'_from']=block['first'];st.session_state[key+'_until']=block['last'];st.rerun()


def render_actions(state,result,key):
    import streamlit as st
    from modules.vardiya_plani.taslak_aksiyonlari import preview_draft_edit,apply_draft_edit
    ctx=state.get('plan_ctx',{})
    applied=state.setdefault(key+'_applied_'+str(ctx.get('start'))+'_'+str(ctx.get('end')), {})
    visible_count=0
    for ident,entry in list(applied.items()):
        before,after=entry[:2]
        current=next((r for r in state.get('draft_shift_plan',[]) if str(r['employee_id'])==str(after['employee_id']) and str(r['date'])==str(after['date'])),None)
        if current!=after:
            applied.pop(ident);continue
        if visible_count%3==0:columns=st.columns(3)
        details=entry[2] if len(entry)>2 else {'Personel':after.get('full_name') or after['employee_id'],'Grup':after.get('group','—'),'Yeni saat':after['start']+'–'+after['end'],'Aksiyon':after['date']}
        _,button=_suggestion_card(columns[visible_count%3],details)
        visible_count+=1
        if button.button('Kaldır',key=key+'_remove_'+ident,use_container_width=True):
            restored=before or dict(after,source='auto',shift_code='OFF',start=None,end=None,note='')
            checked,hard,soft=preview_draft_edit(state,restored)
            if hard:st.warning('Önceki vardiya güncel kurallarla çakışıyor. Taslak takviminde düzenleyin.')
            else:
                apply_draft_edit(state,restored,(),checked)
                applied.pop(ident);state.pop(key+'_action_result',None);st.rerun()
    missing=result['coverage'];missing=missing[missing.Eksik>0]
    if missing.empty:return
    draft=key=='draft_action_gaps'
    cards=None if draft else st.container()
    with st.expander('Uygun personel bul · Gün ve saat seçimi',expanded=True):
        limit=int(state.get('shift_rules',{}).get('capacity',{}).get('max_overstaff',2))
        if not draft:st.caption(f'Öneri, eksik bloğu kapatırken dilim başına en fazla +{limit} fazla personele geçebilir. Boş gün ve mevcut vardiya seçenekleri; okul, 11 saat dinlenme, 6 gün üst üste çalışma ve dönem saat sınırlarını korur.')
        day_order=missing.groupby(missing.Tarih.astype(str)).Eksik.sum().sort_values(ascending=False).index.tolist()
        day=st.selectbox('Aksiyon günü',day_order,key=key+'_action_day')
        selected=missing[missing.Tarih.astype(str)==day].sort_values('Slot')
        groups=[];begin=previous=None
        for slot in selected.Slot.astype(int):
            if previous is None or slot>previous+1+int(state.get('shift_rules',{}).get('capacity',{}).get('bridge_gap_slots',1)):
                if previous is not None:groups.append((begin,previous))
                begin=slot
            previous=slot
        if previous is not None:groups.append((begin,previous))
        from ortak.saat_etiketleri import slot_label
        if draft:_range_suggestions(st,key,day,selected,groups,slot_label)
        mode='Özel saat aralığı' if draft else st.segmented_control('Saat seçimi',['Otomatik eksik blok','Tek yarım saat','Özel saat aralığı'],default='Otomatik eksik blok',key=key+'_time_mode') or 'Otomatik eksik blok'
        if mode=='Otomatik eksik blok':
            gap=st.selectbox('Tamamlanacak eksik blok',groups,format_func=lambda g:slot_label(g[0]).split('–')[0]+'–'+slot_label(g[1]).split('–')[1],key=key+'_action_gap')
        elif mode=='Tek yarım saat':
            slot=st.selectbox('Eksik yarım saat',selected.Slot.astype(int).tolist(),format_func=slot_label,key=key+'_single_slot');gap=(slot,slot)
        elif draft:
            left,right=st.columns(2)
            first=left.selectbox('Başlangıç saati',range(1,49),index=None,format_func=lambda slot:slot_label(slot).split('–')[0],key=key+'_from')
            last=right.selectbox('Bitiş saati',range(first or 1,49),index=None,format_func=lambda slot:slot_label(slot).split('–')[1],key=key+'_until')
            if first is None or last is None:
                st.caption('Önerileri görmek için başlangıç ve bitiş saatini seçin.')
                return
            gap=(first,last)
            if not selected.Slot.between(first,last).any():
                st.info('Bu saat aralığında açık yok.')
                return
        else:
            left,right=st.columns(2);first=left.selectbox('Başlangıç',list(range(1,49)),format_func=lambda value:slot_label(value).split('–')[0],key=key+'_custom_start');last=right.selectbox('Bitiş',list(range(1,49)),index=max(0,int(first)-1),format_func=lambda value:slot_label(value).split('–')[1],key=key+'_custom_end')
            if last<first:st.warning('Bitiş dilimi başlangıçtan önce olamaz.');return
            gap=(first,last)
        simulated=[r for r in state.get('trk_requests',[]) if r.get('queue')=='SIMULATION' and str(r.get('start_date',''))<=day<=str(r.get('end_date') or r.get('start_date','')) and r.get('type') in {'Yıllık İzin Talebi','Mazeret İzni Talebi','Ücretsiz İzin Talebi'}]
        if simulated and state.get('profile',{}).get('position')=='wfm':
            st.markdown('**İzin talebini yeniden değerlendirme seçenekleri**')
            for col,req in zip(st.columns(min(3,len(simulated))),simulated[:3]):
                with col.container(border=True):
                    st.markdown('**'+req.get('created_by_name',req.get('created_by','Personel'))+'**');st.caption(req['type']+' · '+day);reason=st.text_input('İptal gerekçesi',key=key+'_cancel_reason_'+req['id'])
                    if st.button('Talebi İptal Et ve Mesaiyi Yeniden Değerlendir',key=key+'_cancel_req_'+req['id']):
                        try:
                            from ortak.talep_servisi import act
                            act(state,req,'cancel_planning',reason);state.pop(key+'_action_result',None);st.success('Talep iptal edildi. Aşağıdan uygun aksiyonları yeniden hesaplayın.');st.rerun()
                        except ValueError as e:st.warning(str(e))
        source_mode=st.segmented_control('Personel kaynağı',['Boş günü olanlar','Mevcut vardiyayı uzat','Her ikisi'],default='Her ikisi',key=key+'_source_mode') or 'Her ikisi'
        from ortak.personel import WORK_LABELS
        work_types=list(state.get('shift_rules',{}).get('work_type',{}));allowed=st.multiselect('Çalışma grubu',work_types,default=work_types,format_func=lambda value:WORK_LABELS.get(value,value),key=key+'_work_groups')
        signature=fingerprint(state)+str((day,gap,source_mode,allowed));cachekey=key+'_action_result'
        find_clicked=st.button('Önerileri Yeniden Hesapla',key=key+'_find_actions')
        current=state.get(cachekey)
        if find_clicked or not current or current.get('signature')!=signature:
            try:
                with st.spinner('Uygunluklar kontrol ediliyor…'):options,rejected=suggestions(state,day,*gap,source_mode=source_mode,allowed_groups=set(allowed),partial_block=mode=='Otomatik eksik blok',exact_window=draft)
                state[cachekey]={'signature':signature,'options':options,'rejected':rejected}
            except ValueError as exc:st.error(str(exc))
        data=state.get(cachekey)
        if not data or data['signature']!=signature:return
        options=data['options']
        if not options:
            st.warning('Bu blok için personel veya vardiya adayı üretilemedi. Saat aralığını, personel kaynağını ya da çalışma grubunu genişletin.')
            if data['rejected']:
                from collections import Counter
                st.dataframe([{'Neden':r,'Personel sayısı':n} for r,n in Counter(x['Sorun'] for x in data['rejected']).items()],hide_index=True,use_container_width=True)
            return
        rows=[{'Personel':p['person']['full_name'],'Sicil':p['person'].get('sicil_no',p['row']['employee_id']),'Kullanıcı adı':p['person'].get('username'),'Grup':WORK_LABELS.get(p['person'].get('work_type'),p['person'].get('work_type','—')),'Aksiyon':p['kind'],'Yeni saat':p['row']['start']+'–'+p['row']['end'],'Kapatılacak personel-saat':p['gain'],'Kural':p['rule_status']} for p in options]
        from html import escape
        reason=st.text_input('Aksiyon gerekçesi',value='Seçili saat aralığındaki açığı kapatmak',key=key+'_action_reason')
        with (st.container() if draft else cards):
            for offset in range(0,len(rows),3):
                for index,(col,row) in enumerate(zip(st.columns(3),rows[offset:offset+3]),start=offset):
                    card,action=_suggestion_card(col,row)
                    option=options[index];new=dict(option['row'],source='manual_single',note=reason)
                    ident=f"{new['employee_id']}_{new['date']}_{new['start']}_{new['end']}"
                    override=card.checkbox('Kural uyarılarını kabul et',key=key+'_override_'+ident) if option['violations'] else False
                    if action.button('Uygula',use_container_width=True,key=key+'_apply_'+ident,disabled=not reason.strip() or (bool(option['violations']) and not override)):
                        try:
                            checked,hard,soft=preview_draft_edit(state,new)
                            if (hard or soft) and not override:raise ValueError('Güncel kural uyarılarını kontrol edip onaylayın.')
                            before=next((r for r in state.get('draft_shift_plan',[]) if str(r['employee_id'])==str(new['employee_id']) and str(r['date'])==str(new['date'])),option['before'])
                            apply_draft_edit(state,new,(),checked,bool(hard),bool(soft))
                            applied[ident]=(before,new,dict(row));state.pop(cachekey,None);st.rerun()
                        except ValueError as exc:col.warning(str(exc))
