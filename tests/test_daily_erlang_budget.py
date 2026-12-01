import pandas as pd
import pytest
from ortak.erlang_gunluk import scenario


def test_daily_erlang_conservation_and_pressure():
    frame=pd.DataFrame([{'Planlanan Agent':12,'Net Agent':10,'Tahmin Çağrı':48,'AHT (sn)':300,'Hedef süre (sn)':20}])
    base=scenario(frame)
    reduced=scenario(frame,-1)
    assert base['planned']==pytest.approx(base['secondary']+base['busy']+base['ready'])
    assert base['busy']==240 and base['secondary']==60
    assert reduced['occ']>base['occ']
    assert reduced['sl']<base['sl']


def test_empty_interval_has_no_weight_in_service_level():
    frame=pd.DataFrame([{'Planlanan Agent':0,'Net Agent':0,'Tahmin Çağrı':0,'AHT (sn)':300,'Hedef süre (sn)':20}])
    assert scenario(frame)['sl'] is None
