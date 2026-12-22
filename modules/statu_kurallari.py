"""Statü odaklı süre hakları; saatleri kapasite planlayıcısı seçer."""
from copy import deepcopy
import math
import pandas as pd
import streamlit as st
from ortak.zorunlu_alanlar import number,clock
from ortak.statuler import defaults
from ortak.personel import WORK_LABELS
from ortak.calisma_alani_deposu import save_keys


def validate(cfg):
    if not 0<=float(cfg.get('coaching_share_rate',.05))<=1:raise ValueError('Koçluk payı %0–100 arasında olmalı.')
    for group,r in cfg['groups'].items():
        for key in ['meal_minutes','break_minutes','coaching_monthly_minutes','coaching_chunk_minutes']:
            value=r.get(key,0)
            if value is None or not math.isfinite(float(value)):raise ValueError(WORK_LABELS.get(group,group)+': süre alanı boş kalamaz. Lütfen doldurun.')
            if float(value)<0:raise ValueError('Süre negatif olamaz.')
        if not 1<=int(r.get('break_preferred_minutes',10))<=min(15,int(r.get('break_minutes',15))):raise ValueError(WORK_LABELS[group]+': tercih edilen mola parçası tek mola üst sınırını aşamaz.')
        if any(not all(pd.notna(row.get(c)) for c in ['min_hours','max_hours','minutes']) for row in r.get('break_rules',[])):raise ValueError(WORK_LABELS[group]+': mola tablosunda boş alan var. Çalışma sınırlarını ve toplam mola süresini doldurun.')
        ranges=r.get('break_rules',[])
        if 'break_rules' in r and not ranges:raise ValueError(WORK_LABELS[group]+': mola tablosu boş; molasız çalışma için açıkça 0 dakika tanımlayın.')
        for row in ranges:
            if not math.isfinite(float(row['minutes'])) or float(row['minutes'])<0 or not float(row['minutes']).is_integer():raise ValueError(WORK_LABELS[group]+': mola süresi negatif olmayan tam dakika olmalı.')
        from ortak.statuler import break_rule_problems
        problems=break_rule_problems(ranges)
        if problems:raise ValueError(WORK_LABELS[group]+': '+problems[0])
    return cfg


GROUPS=('fulltime','akademi','dis_kaynak')


def _break_rules(s,cfg):
    """Çalışma süresine göre toplam mola hakkı; her grubun kendi aralıkları vardır."""
    st.markdown('#### Çalışma süresine göre toplam mola hakkı')
    st.caption('Her sınırda dahil mi değil mi seçilir: ≥ ve ≤ sınır dahil, > ve < sınır dahil değil. '
               'Örneğin “≥ 7” ile “≤ 9” satırı 7 ve 9 saatlik vardiyaları da kapsar; ∞ üst sınır yok demektir. Aralıklar boşluksuz ve çakışmasız olmalı.')
    # Dar ekranda ve yakınlaştırmada kutular alt alta geçer.
    with st.container(key='wfm_wrap_break_rules'):
        for col,group in zip(st.columns(3),GROUPS):
            with col.container(border=True):
                st.markdown('**'+WORK_LABELS[group]+'**')
                _break_table(s,cfg['groups'].setdefault(group,{}),group)


def _break_table(s,rule,group):
    from ortak.statuler import BREAK_RULES,lower_inclusive,upper_inclusive,break_rule_problems
    lows=[(i/2,inc) for i in range(48) for inc in (True,False)]
    highs=[(i/2,inc) for i in range(1,49) for inc in (False,True)]
    minute_values=list(range(0,241,5))
    def near(values,value):
        try:return min(values,key=lambda option:abs(option-float(value)))
        except (TypeError,ValueError):return values[0]
    def pick(options,value,inclusive):
        hour=near(sorted({v for v,_ in options}),value)
        return options.index((hour,inclusive)) if (hour,inclusive) in options else 0
    key='_break_rows_'+group
    if key not in s:
        rules=sorted(rule.get('break_rules') or [dict(r) for r in BREAK_RULES],key=lambda r:(float(r.get('min_hours',0)),not lower_inclusive(r)))
        s[key]=[{'id':i+1,'min_hours':float(r.get('min_hours',0)),'min_inclusive':lower_inclusive(r),'max_hours':float(r.get('max_hours',24)),
                 'max_inclusive':upper_inclusive(r),'minutes':near(minute_values,r.get('minutes',0))} for i,r in enumerate(rules)]
    rows=list(s[key])
    widths=[1,1,.9,.55]
    for col,text in zip(st.columns(widths,gap='small'),['Alt (saat)','Üst (saat)','Mola (dk)','']):col.caption(text)
    updated=[];remove=None
    for row in rows:
        rid=int(row['id']);c1,c2,c3,c4=st.columns(widths,vertical_alignment='center',gap='small')
        low=c1.selectbox('Alt sınır',lows,index=pick(lows,row['min_hours'],row['min_inclusive']),
                         format_func=lambda o:f"{'≥' if o[1] else '>'} {o[0]:g}",
                         key=f"break_lower_{group}_{rid}_{row['min_hours']:g}_{int(row['min_inclusive'])}",label_visibility='collapsed',
                         help='≥ sınır dahil · > sınır dahil değil')
        high=c2.selectbox('Üst sınır',highs,index=pick(highs,row['max_hours'],row['max_inclusive']),
                          format_func=lambda o:'∞' if o==(24.,True) else f"{'≤' if o[1] else '<'} {o[0]:g}",
                          key=f"break_upper_{group}_{rid}_{row['max_hours']:g}_{int(row['max_inclusive'])}",label_visibility='collapsed',
                          help='≤ sınır dahil · < sınır dahil değil')
        total=c3.selectbox('Toplam mola hakkı',minute_values,index=minute_values.index(near(minute_values,row['minutes'])),
                           format_func=str,key=f'break_total_{group}_{rid}',label_visibility='collapsed')
        if c4.button('×',key=f'break_delete_{group}_{rid}',help='Satırı sil',disabled=len(rows)==1):remove=rid
        updated.append({'id':rid,'min_hours':low[0],'min_inclusive':low[1],'max_hours':high[0],'max_inclusive':high[1],'minutes':total})
    if st.button('＋ Yeni aralık',key='break_add_'+group,use_container_width=True):
        last=max(updated,key=lambda r:(r['max_hours'],r['max_inclusive']))
        if last['max_hours']>=24:
            # Son satır ikiye bölünür: yeni satır kalan üst kısmı alır.
            last['max_hours']=max(last['min_hours']+.5,round(last['min_hours']+24)/2);last['max_inclusive']=True
        updated.append({'id':max(r['id'] for r in updated)+1,'min_hours':last['max_hours'],'min_inclusive':not last['max_inclusive'],
                        'max_hours':24.,'max_inclusive':True,'minutes':last['minutes']})
        s[key]=updated;st.rerun()
    if remove is not None:s[key]=[r for r in updated if r['id']!=remove];st.rerun()
    updated.sort(key=lambda r:(r['min_hours'],not r['min_inclusive']))
    s[key]=updated
    rule['break_rules']=[{k:r[k] for k in ('min_hours','min_inclusive','max_hours','max_inclusive','minutes')} for r in updated]
    for problem in break_rule_problems(rule['break_rules']):st.warning(problem)

def render():
    s=st.session_state;cfg=deepcopy(s.get('status_rules_edit') or s.get('status_rules') or defaults());cfg.update(automatic=True,shrinkage_included=True,coaching_by_leader=True);cfg['enabled']=True
    st.info('Yemek ve mola hakları vardiya oluşturulurken tamamen ve otomatik dağıtılır. Koçluk kalan kapasiteden ayrılır.')
    def panel(kind):
        cols=st.columns(3)
        for col,group in zip(cols,['fulltime','akademi','dis_kaynak']):
            rule=cfg['groups'].setdefault(group,{})
            with col.container(border=True):
                st.markdown('#### '+WORK_LABELS[group])
                if kind=='Yemek':
                    choice=st.radio('Yemek hakkı',['Var','Yok'],index=1 if rule.get('meal_disabled') else 0,horizontal=True,key='meal_choice_'+group);rule['meal_disabled']=choice=='Yok'
                    if rule['meal_disabled']:rule.update(meal_minutes=0,min_shift_hours=0,meal_day_overrides=[]);st.caption('Yemek molası ve minimum çalışma koşulu kapalı.')
                    else:
                        rule['meal_minutes']=number('Yemek süresi (dk)',5,120,max(5,int(rule.get('meal_minutes',30))),5,key='meal_d_'+group);rule['min_shift_hours']=number('Yemek hakkı için en az çalışma (saat)',0.,12.,float(rule.get('min_shift_hours',4)),.5,key='meal_min_'+group)
                        from ortak.cagri_tahmin_servisi import DAY_NAMES
                        old=rule.get('meal_day_overrides',[{}]);selected=st.multiselect('Farklı yemek süresi uygulanacak günler',list(range(7)),default=old[0].get('weekdays',[]) if old else [],format_func=lambda x:DAY_NAMES[x],key='meal_special_days_'+group)
                        duration=number('Seçili günlerde yemek (dk)',5,180,int(old[0].get('minutes',60)) if old else 60,5,key='meal_special_minutes_'+group) if selected else 0
                        rule['meal_day_overrides']=[{'weekdays':selected,'minutes':duration}] if selected else []
                elif kind=='Mola':
                    rule['break_first_minutes']=number('Mesai başlangıcından itibaren en erken mola süresi (dk)',0,180,int(rule.get('break_first_minutes',60)),15,key='break_first_'+group);rule['break_last_minutes']=number('Mesai bitiminden önce mola verilmeyecek süre (dk)',0,180,int(rule.get('break_last_minutes',60)),15,key='break_last_'+group)
                    rule['break_minutes']=number('Tek mola en fazla (dk)',1,15,min(15,int(rule.get('break_minutes',15))),5,key='break_d_'+group);rule['break_per_hour_max']=number('Bir saat içinde en fazla mola (dk)',5,60,int(rule.get('break_per_hour_max',15)),5,key='break_hour_'+group)
                    rule['break_min_gap_minutes']=number('İki mola arasında en az süre (dk)',0,180,int(rule.get('break_min_gap_minutes',15)),5,key='break_gap_'+group)
                    rule['break_preferred_minutes']=number('Tercih edilen mola parçası (dk)',1,min(15,int(rule['break_minutes'])),min(int(rule.get('break_preferred_minutes',10)),int(rule['break_minutes'])),1,key='break_preferred_'+group)

                else:
                    rule['coaching_multiple_per_week']=st.checkbox('Aynı hafta birden fazla koçluk yapılabilir',value=rule.get('coaching_multiple_per_week',False),key='coach_multiple_'+group)
                    rule['coaching_monthly_minutes']=number('Aylık kişi başı koçluk (dk)',0,480,int(rule.get('coaching_monthly_minutes',60)),15,key='coach_month_'+group);rule['coaching_chunk_minutes']=number('Her görüşme parçası (dk)',5,60,int(rule.get('coaching_chunk_minutes',15)),5,key='coach_chunk_'+group)
        if kind=='Mola':_break_rules(s,cfg)
        if kind=='Koçluk':
            cfg['coaching_share_rate']=number('Yemek/mola sonrası açıkta kalan sürenin koçluğa ayrılacak payı (%)',0.,100.,float(cfg.get('coaching_share_rate',.05))*100,1.,key='coaching_share_percent')/100
            cfg['coaching_slot_minutes']=15
            st.caption('Takım lideri uygun 15 dakikalık saat kutularından seçim yapar ve onaylar.')
        if kind=='Koçluk':st.caption('Önce yemek ve mola haklarının tamamı dağıtılır. Çağrı ihtiyacı ve statüler düşüldükten sonra her yarım saatte açıkta kalan kişi-dakikanın belirtilen yüzdesi ortak koçluk kontenjanı olur; gerisi hatta kalır. Örneğin 13:00–13:30 arasında ortalama 100 kişi boştaysa %5 ile 150 dakika, yani 15 dakikalık 10 koçluk koltuğu açılır. Takım lideri kendi vardiyası ve kişinin uygunluğuna göre atar; aylık kişi sınırı atama sırasında korunur.')
        if kind=='Yemek':st.caption('Yemek saatlerini sistem vardiya içinde hat durumuna göre seçer; yayınlandığında personelin takvimine düşer.')
    with st.container(key='status_kind_section_tabs'):
        kind=st.segmented_control('Statü',['Yemek','Mola','Koçluk','Cuma'],default='Yemek',key='status_kind',label_visibility='collapsed') or 'Yemek'
    if kind=='Cuma':
        f=cfg.setdefault('friday',{});f['enabled']=False;f['male_only']=False
        f['priority_enabled']=st.toggle('Cuma 12:30–14:00 · erkek personelin yemek ve molalarına öncelik ver',
                                        value=f.get('priority_enabled',False),key='friday_status_priority')
        st.caption('Mevcut süreler korunur. Uygun yer yoksa haklar vardiyanın diğer saatlerine dağıtılır.')
        st.info('Cuma öğlen ayrı bir süre/statü olarak düşülmez. Seçtiğin gruplarda 12:00–14:00 aralığını kapsayan vardiyalar kadın personele yönlendirilir.')
        cols=st.columns(3);group_rules=f.setdefault('group_rules',{})
        for col,group in zip(cols,['fulltime','akademi','dis_kaynak']):
            current=group_rules.setdefault(group,{})
            with col.container(border=True):
                st.markdown('#### '+WORK_LABELS[group])
                current['avoid_male_midday']=st.toggle('Erkek personele Cuma öğlen vardiyası yazma',current.get('avoid_male_midday',group=='akademi'),key='friday_avoid_'+group)
                if current['avoid_male_midday']:
                    current['hard']=st.segmented_control('Kural tipi',['Esnek','Kesin'],default='Kesin' if current.get('hard') else 'Esnek',key='friday_strength_'+group)=='Kesin'
                    st.caption('Esnek kural ihtiyaç halinde aşılır ve yayın öncesi uyarı verir.' if not current['hard'] else 'Kesin kural uygun olmayan vardiyayı engeller.')
        f['prefer_women_midday']=any(r.get('avoid_male_midday') for r in group_rules.values());f['block_men_midday']=False
    else:panel(kind)
    # Keep edits when switching between status windows; persist only on explicit save.
    s['status_rules_edit']=cfg
    if st.button('Statü Kurallarını Kaydet',key='status_save'):
        try:
            validate(cfg);s['status_rules']=cfg;s['shift_rules']['friday']={'prefer_women_midday':cfg['friday'].get('prefer_women_midday',True),'block_men_midday':False,'group_rules':cfg['friday'].get('group_rules',{})};save_keys(s)
            for group in GROUPS:s.pop('_break_rows_'+group,None)
            st.success('Statü hakları kaydedildi. Saatler yeni vardiya planıyla otomatik oluşur.')
        except (ValueError,TypeError,KeyError) as e:st.warning(str(e))
