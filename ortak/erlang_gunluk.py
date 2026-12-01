"""Erlang tahmininden günlük süre bütçesi ve servis duyarlılığı."""
import pandas as pd
from modules.mesai_plani.personel_ihtiyaci import erlang_c_metrics_for_m


def scenario(frame, adjustment=0):
    total = dict(planned=0., busy=0., ready=0., secondary=0., calls=0., timely=0.)
    for row in frame.to_dict('records'):
        gross=max(0,int(row['Planlanan Agent']))
        net=min(gross,max(0,int(row['Net Agent'])+adjustment)) if gross else 0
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
    day=st.selectbox('Kapasite günü',sorted(days.unique()),key='erlang_day_'+key,format_func=lambda d:d.strftime('%d.%m.%Y'))
    slots=frame.loc[days==day]
    base=scenario(slots)
    def duration(minutes):
        hours,rest=divmod(round(minutes),60)
        return f'{hours} saat {rest:02d} dk'
    def percent(value):
        return '—' if value is None else f'%{value:.1f}'
    metric_cards([(label,duration(base[k])) for k,label in [('planned','Toplam planlanan süre'),('busy','Çağrıda beklenen süre'),('ready','Çağrıya hazır bekleme'),('secondary','Yan statü bütçesi')]])
    st.caption('Toplam süre çağrı, hazır bekleme ve yan statü bütçesinin toplamıdır. Yan statü bütçesi yemek, mola, koçluk ve diğer kayıplar için ortak ayrılan süredir.')
    if statuses:
        day_start=pd.Timestamp(day)
        day_end=day_start+pd.Timedelta(days=1)
        minutes={kind:0. for kind in ('Yemek','Mola','Koçluk')}
        for item in statuses:
            kind=item.get('kind')
            if kind not in minutes or item.get('status')=='İptal':continue
            left=max(day_start,pd.Timestamp(item['start']))
            right=min(day_end,pd.Timestamp(item['end']))
            minutes[kind]+=max(0.,(right-left).total_seconds()/60)
        metric_cards([(f'Atanan {kind.lower()}',duration(value)) for kind,value in minutes.items()])
    if base['planned']:
        metric_cards([(label,duration(base[k]*480/base['planned'])) for k,label in [('busy','8 saatlik kişi başı çağrı'),('ready','8 saatlik kişi başı hazır bekleme'),('secondary','8 saatlik kişi başı yan statü')]])
    st.markdown('##### Hatta kalan ekip değişirse')
    cards=[]
    for delta,label in [(0,'Net ekip'),(-1,'Her dilimde 1 kişi eksik'),(-2,'Her dilimde 2 kişi eksik')]:
        result=scenario(slots,delta)
        cards.append((label,f"Doluluk {percent(result['occ'])} · SL {percent(result['sl'])}"))
    metric_cards(cards)
    st.caption('Tahmin çağrı ve AHT sabittir. Günlük servis seviyesi çağrı adediyle, doluluk hatta geçirilen süreyle ağırlıklandırılır.')
