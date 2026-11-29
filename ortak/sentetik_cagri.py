"""Gün toplamı ile 48 dilimin toplamını eşleyen sentetik çağrı profili."""
import numpy as np

DAILY=(14000,13300,12600,11900,11200,8750,6500)


def sample(day):
    from ortak.senaryolar import inverse_erlang_calls
    rng=np.random.default_rng(day.toordinal()+20260101)
    total=round(DAILY[day.weekday()]*(1+.012*np.sin(day.dayofyear/28)+rng.uniform(-.012,.012)))
    aht=round(290+8*np.sin(day.dayofyear/33),1)
    hours=np.arange(48)/2
    weights=np.interp(hours,[0,2.5,3,7,8,12,14,15.5,16,19,23.5],
                      [.15,.07,.03,.12,.29,.96,1,.97,.87,.65,.16])
    night=(hours>=3)&(hours<7)
    counts=np.zeros(48,dtype=int)
    counts[night]=int(inverse_erlang_calls(5,aht,.8,20,.85))
    allocation=weights[~night]/weights[~night].sum()*(total-counts.sum())
    rest=allocation.astype(int)
    rest[np.argsort(-(allocation-rest),kind='stable')[:total-counts.sum()-rest.sum()]]+=1
    counts[~night]=rest
    stamp=str(day.date())
    return (stamp,total,aht),[(stamp,i+1,int(n),aht) for i,n in enumerate(counts)]


def migrate_history(db,end):
    """Yalnızca eski üreticinin 48 dilimiyle birebir eşleşen demo günlerini yenile."""
    from datetime import timedelta
    import pandas as pd
    if db.execute("SELECT 1 FROM metadata WHERE key='demo_curve_nov29'").fetchone():return
    first=db.execute('SELECT MIN(tarih) FROM calls_daily').fetchone()[0]
    if not first:return
    first=pd.Timestamp(first)
    seq=np.random.default_rng(20261107)
    hours=np.arange(48)/2
    weights=.025+np.exp(-((hours-11)/3.5)**2)+.82*np.exp(-((hours-17)/3.7)**2)
    weights/=weights.sum()
    for i,day in enumerate(pd.date_range(first,end)):
        rng=seq if i<730 else np.random.default_rng(20261107+day.toordinal())
        weekly=[1.12,1.06,1.02,1.,1.08,.69,.53][day.weekday()]
        annual=1+.08*np.sin(2*np.pi*day.dayofyear/365.25)
        billing=1.08 if day.day in (9,16,24,31) else 1
        total=int(max(1000,12500*weekly*annual*billing*(1+i*.00012 if i<730 else 1)+rng.normal(0,480)))
        aht=round(290+18*np.sin(2*np.pi*day.dayofyear/365)+rng.normal(0,7),1)
        counts=rng.multinomial(total,weights)
        legacy=[(j+1,int(n),round(aht+rng.normal(0,4),1)) for j,n in enumerate(counts)]
        stamp=str(day.date())
        stored=[tuple(r) for r in db.execute('SELECT slot,cagri_sayisi,aht_sec FROM calls_interval WHERE tarih=? ORDER BY slot',(stamp,))]
        if stored!=legacy:continue
        if stamp<'2026-01-01':
            db.execute('DELETE FROM calls_interval WHERE tarih=?',(stamp,))
            db.execute('DELETE FROM calls_daily WHERE tarih=?',(stamp,))
            continue
        daily,slots=sample(day)
        db.execute('INSERT OR REPLACE INTO calls_daily VALUES(?,?,?)',daily)
        db.executemany('INSERT OR REPLACE INTO calls_interval VALUES(?,?,?,?)',slots)
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='interval_operations'").fetchone():
            for (_,slot,new,_),(_,old,_) in zip(slots,legacy):
                # Preserve observed service/answer ratios when scaling the demo calls.
                if old:
                    db.execute('UPDATE interval_operations SET answered=round(answered*?),answered_target=round(answered_target*?),staffed=? WHERE tarih=? AND slot=?',(new/old,new/old,5 if 7<=slot<=14 else max(1,round(new*daily[2]/1800*1.2)),stamp,slot))
    db.execute("INSERT OR REPLACE INTO metadata VALUES('demo_curve_nov29','1')")
