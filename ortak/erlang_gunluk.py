"""Erlang tahmininden günlük süre bütçesi ve servis duyarlılığı."""
import pandas as pd
from modules.mesai_plani.personel_ihtiyaci import erlang_c_metrics_for_m


def scenario(frame, adjustment=0):
    total = dict(planned=0., busy=0., ready=0., secondary=0., calls=0., timely=0.)
    for row in frame.to_dict('records'):
        gross=max(0,int(row.get('Toplam brüt ihtiyaç',row['Planlanan Agent'])))
        net=min(gross,max(0,int(row.get('Toplam net ihtiyaç',row['Net Agent']))+adjustment)) if gross else 0
        calls=max(0.,float(row['Tahmin Çağrı']))
        traffic,sl,occ=erlang_c_metrics_for_m(calls,float(row['AHT (sn)']),1800,net,float(row['Hedef süre (sn)']))
        total['planned']+=gross*30
        total['busy']+=net*30*occ
        total['ready']+=net*30*(1-occ)
        total['secondary']+=(gross-net)*30
        total['calls']+=calls
        total['timely']+=calls*sl
    online=total['busy']+total['ready']
    total['occ']=100*total['busy']/online if online else None
    total['sl']=100*total['timely']/total['calls'] if total['calls'] else None
    return total


def render(frame, key, statuses=None):
    import streamlit as st
    from ortak.modern_kartlar import metric_cards
    if frame.empty:return
    required={'Tarih','Planlanan Agent','Net Agent','Tahmin Çağrı','AHT (sn)','Hedef süre (sn)'}
    if not required<=set(frame):
        st.info('Günlük süre ve servis tahmini için Erlang hesabını kaydedin.')
        return
    days=pd.to_datetime(frame['Tarih']).dt.date
    st.markdown('#### Günlük Erlang kapasitesi')
    from ortak.modern_kartlar import breakdown_cards
    daily={d:scenario(frame.loc[days==d]) for d in sorted(days.unique())}
    periods=scenario(frame)
    from ortak.modern_kartlar import hms as duration
    def label(day):return day.strftime('%d.%m')
    cards=[]
    for k,title in [('planned','Toplam planlanan süre'),('busy','Çağrıda beklenen süre'),('ready','Çağrıya hazır bekleme'),('secondary','Yan statü bütçesi')]:
        cards.append((title,duration(periods[k]),[(label(d),duration(v[k])) for d,v in daily.items()]))
    breakdown_cards(cards,total_caption='sa : dk : sn')
    def equivalent(values,k):return duration(480*values[k]/values['planned']) if values['planned'] else '—'
    breakdown_cards([(title,equivalent(periods,k),[(label(d),equivalent(v,k)) for d,v in daily.items()]) for k,title in [('busy','8 saatte çağrı'),('ready','8 saatte hazır bekleme'),('secondary','8 saatte yan statü')]],total_caption='sa : dk : sn')
    breakdown_cards([('Hatta beklenen doluluk',f"%{periods['occ']:.1f}" if periods['occ'] is not None else '—',[(label(d),f"%{v['occ']:.1f}" if v['occ'] is not None else '—') for d,v in daily.items()])],total_caption='dönem ortalaması')
    st.caption('Doluluk, çağrı süresinin çağrı ve hazır bekleme süreleri toplamına oranıdır. Hedef doluluk personel hesabında üst sınırdır.')
    budgets={k:{d:0. for d in daily} for k in ('Yemek','Mola','Koçluk Alanı')}
    for item in statuses or []:
        k=item.get('kind')
        if k not in budgets or item.get('status')=='İptal':continue
        left,right=pd.Timestamp(item['start']),pd.Timestamp(item['end'])
        for stamp in pd.date_range(left.normalize(),right.normalize()):
            if stamp.date() in daily:
                count=item.get('remaining_capacity',item.get('capacity',1)) if k=='Koçluk Alanı' else 1
                budgets[k][stamp.date()]+=max(0,(min(right,stamp+pd.Timedelta(days=1))-max(left,stamp)).total_seconds()/60)*count
    breakdown_cards([(title,duration(sum(budgets[k].values())),[(label(d),duration(v)) for d,v in budgets[k].items()]) for k,title in [('Yemek','Atanan yemek'),('Mola','Atanan mola'),('Koçluk Alanı','Atanmaya hazır koçluk süresi')]],total_caption='sa : dk : sn')
