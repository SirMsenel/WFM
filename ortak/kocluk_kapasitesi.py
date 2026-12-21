"""Tam yemek/mola dağıtımından sonra operasyon payı ve ortak koçluk kontenjanı."""
import numpy as np
import pandas as pd
from modules.vardiya_plani.vardiya_motoru import bounds


def reserve_pool(state,rows,coverage,people,scheduled,net_need,by_person,used,allow=True):
    # Koçluk payı: çağrı ihtiyacı ve yemek/mola düşüldükten sonra açıkta kalan sürenin yüzdesi.
    cfg=state.get('status_rules',{});rate=float(cfg.get('coaching_share_rate',.05));minutes=int(cfg.get('coaching_slot_minutes',15))
    if not 0<=rate<=1 or minutes not in range(5,61,5):raise ValueError('Koçluk payı %0–100, koçluk dilimi 5–60 dakika / 5 dakika adımı olmalı.')
    reserve=np.zeros(len(coverage));pool_loss=np.zeros(len(coverage));output=[]
    if coverage.empty:return output,reserve,pool_loss
    starts=pd.to_datetime(coverage.Tarih)+pd.to_timedelta((coverage.Slot-1)*30,unit='min');mapping={t:i for i,t in enumerate(starts)}
    ticks=pd.date_range(starts.min(),starts.max()+pd.Timedelta(minutes=25),freq='5min');index=np.array([mapping.get(t.floor('30min'),-1) for t in ticks]);valid=index>=0
    counted=coverage['Sayaca Dahil'].to_numpy(bool) if 'Sayaca Dahil' in coverage else np.ones(len(coverage),bool)
    lookup={str(p['employee_id']):p for p in people};on_shift={};eligible={};blocked={};n=len(ticks)
    for eid,items in by_person.items():
        mask=np.zeros(n,bool)
        for item in items:
            a,b=pd.Timestamp(item['start']),pd.Timestamp(item['end']);mask|=(ticks<b)&(ticks+pd.Timedelta(minutes=5)>a)
        blocked[eid]=mask
    for row in state.get('_coaching_roster',rows):
        if row.get('support') or not row.get('call_capacity',True):continue
        span=bounds(row)
        if not span:continue
        eid=str(row['employee_id']);a,b=map(pd.Timestamp,span);mask=(ticks>=a)&(ticks+pd.Timedelta(minutes=5)<=b)
        on_shift[eid]=on_shift.get(eid,np.zeros(n,bool))|mask
        rule=cfg.get('groups',{}).get(lookup.get(eid,{}).get('work_type'),{});target=int(rule.get('coaching_monthly_minutes',60))
        permitted=(ticks>=a+pd.Timedelta(minutes=60))&(ticks+pd.Timedelta(minutes=5)<=b-pd.Timedelta(minutes=60))
        monthly=np.array([target-used.get((eid,t.strftime('%Y-%m')),0)>=minutes for t in ticks])
        eligible[eid]=eligible.get(eid,np.zeros(n,bool))|(mask&permitted&monthly)
    workers=np.zeros(n);busy=np.zeros(n)
    for eid,mask in on_shift.items():workers+=mask;busy+=mask&blocked.get(eid,np.zeros(n,bool))
    need=np.zeros(n);need[valid]=net_need[index[valid]];room=np.maximum(0,workers-busy-need)
    active=valid.copy();active[valid]&=counted[index[valid]];room[~active]=0
    protected={}
    for eid,a,b in state.get('_status_call_reserve_windows',[]):
        mask=(ticks<pd.Timestamp(b))&(ticks+pd.Timedelta(minutes=5)>pd.Timestamp(a));protected[str(eid)]=protected.get(str(eid),np.zeros(n,bool))|mask
    extra=sum(protected.values(),np.zeros(n))
    # Korunan çağrı pencereleri rezervde kalır. Koçluk, yarım saatte açıkta kalan
    # kişi-dakikanın belirtilen yüzdesidir: 13:00–13:30'da ortalama 100 kişi boştaysa
    # 100×30×%5=150 dk, yani 10 adet 15 dakikalık koltuk açılır. Gerisi hatta kalır.
    hold=np.minimum(room,extra)
    for j in np.flatnonzero(valid):reserve[index[j]]+=hold[j]/6
    if not allow:return output,reserve,pool_loss
    free=np.floor(np.maximum(0,room-hold)+1e-8).astype(int)
    budget={}
    for j in np.flatnonzero(active):budget[index[j]]=budget.get(index[j],0.)+free[j]*5*rate
    # 15 dakikaya tamamlanmayan küsurat aynı gün bir sonraki yarım saate taşınır; böylece
    # gün toplamı açık sürenin belirtilen yüzdesine oturur, boşluğu olmayan dilime koltuk yazılmaz.
    seats_left={};carry=0.;last_day=None
    for slot in sorted(budget):
        day=starts.iloc[slot].date()
        if day!=last_day:carry=0.;last_day=day
        total=budget[slot]+(carry if budget[slot]>0 else 0.)
        seats_left[slot]=int(np.floor(total/minutes+1e-8));carry=total-seats_left[slot]*minutes if budget[slot]>0 else carry
    length=minutes//5
    # Non-overlapping time windows; each row is one seat, not one predetermined person.
    for begin in range(0,n,length):
        end=begin+length
        if end>n:break
        window=slice(begin,end);a=ticks[begin];b=a+pd.Timedelta(minutes=minutes)
        if a.month!=(b-pd.Timedelta(seconds=1)).month or not active[window].all():continue
        if any(a<pd.Timestamp(y) and pd.Timestamp(x)<b for x,y in state.get('_coaching_closed_windows',[])):continue
        slot=index[begin]
        if index[end-1]!=slot or not seats_left.get(slot):continue
        # Yarım saatin payı, içindeki 15 dakikalık pencerelere eşit bölünür.
        windows_left=max(1,(30-(a-a.floor('30min')).seconds//60)//minutes)
        share=-(-seats_left[slot]//windows_left)
        ids=[eid for eid,mask in eligible.items() if mask[window].all() and not blocked.get(eid,np.zeros(n,bool))[window].any()]
        capacity=min(len(ids),int(free[window].min()),share)
        if capacity:
            output.append({'employee_id':'*','eligible_employee_ids':ids,'pool':True,'capacity':capacity,'remaining_capacity':capacity,'languages':sorted({lookup.get(eid,{}).get('language') or 'tr' for eid in ids}),'date':str(a.date()),'kind':'Koçluk Alanı','start':str(a),'end':str(b),'status':'Açık','operation_reserve_count':float(hold[window].max())})
            np.add.at(pool_loss,index[window],capacity/6)
            free[window]-=capacity;seats_left[slot]-=capacity
    return output,reserve,pool_loss
