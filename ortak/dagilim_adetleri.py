"""Yüzde profilini, seçilen haftanın günlük toplamlarıyla 48 tam sayıya böler."""
import math
import pandas as pd
import streamlit as st
from ortak.cagri_tahmin_servisi import DAY_NAMES

# Tek renk: az çağrı açık ton, yoğun çağrı koyu ton (uygulamanın camgöbeği rengi).
LOAD_COLORS=['#f3fafb','#7cc3cc','#14707d']


def load_cmap():
    from matplotlib.colors import LinearSegmentedColormap
    return LinearSegmentedColormap.from_list('wfm_tek_renk',LOAD_COLORS)


def date_day_labels(start):
    """Gün adı → 'GG.AA.YYYY, Gün' etiketi (start haftanın ilk günü)."""
    return {DAY_NAMES[d.weekday()]:f'{d:%d.%m.%Y}, {DAY_NAMES[d.weekday()]}' for d in pd.date_range(start,periods=7)}


TABLE_HEIGHT=485
INDEX_WIDTH=118
DAY_WIDTH=138


def weekly_column_config(columns):
    """Oran ve adet tablolarında satır/sütun başlıkları aynı genişlikte olsun."""
    config={'_index':st.column_config.Column(width=INDEX_WIDTH)}
    config.update({c:st.column_config.Column(width=DAY_WIDTH) for c in columns})
    return config


def count_matrix(profile,totals):
    output={}
    for day in DAY_NAMES:
        part=profile[profile.Gün==day].sort_values('Slot').drop_duplicates('Slot',keep='last');weights=pd.to_numeric(part['Oran(%)'])
        if len(part)!=48 or abs(weights.sum()-100)>.01:raise ValueError('Her gün 48 dilim ve %100 gerekli.')
        total=int(totals.get(day,0));raw=weights.to_numpy()*total/100;values=[math.floor(v) for v in raw]
        for i in sorted(range(48),key=lambda i:raw[i]-values[i],reverse=True)[:total-sum(values)]:values[i]+=1
        output[day]=values
    from ortak.saat_etiketleri import slot_label
    return pd.DataFrame(output,index=[slot_label(i) for i in range(1,49)])


def styled_counts(combined):
    """Toplam satırı koyu; yarım saat hücreleri çağrı yoğunluğuna göre açık-koyu tek renk."""
    slots=[i for i in combined.index if i!='TOPLAM ÇAĞRI']
    return (combined.style.format('{:,.0f}')
            .background_gradient(cmap=load_cmap(),axis=None,subset=pd.IndexSlice[slots,:])
            .apply(lambda row:['background-color:#244f67;color:white;font-weight:bold' if row.name=='TOPLAM ÇAĞRI' else '' for _ in row],axis=1))


def render(profile,state,key,expanded=False):
    from contextlib import nullcontext
    with (nullcontext() if expanded else st.expander('Dağılımı çağrı adedi olarak göster')):
        from datetime import date
        fc=state.get('sp_forecast_df');start=pd.to_datetime(profile.Tarih).min().date() if 'Tarih' in profile else pd.to_datetime(fc.tarih).min().date() if fc is not None and not fc.empty else date(2026,11,10)
        if 'Tarih' in profile:
            # Çok haftalı profillerde ilk haftanın dağılımı gösterilir.
            dates=pd.to_datetime(profile.Tarih).dt.normalize()
            profile=profile[(dates>=pd.Timestamp(start))&(dates<pd.Timestamp(start)+pd.Timedelta(days=7))]
        totals={day:0 for day in DAY_NAMES}
        if fc is not None:
            for d in pd.date_range(start,periods=7):
                selected=fc[pd.to_datetime(fc.tarih).dt.normalize()==d]
                if not selected.empty:totals[DAY_NAMES[d.weekday()]]=round(float(selected.y_pred.iloc[0]))
        try:
            matrix=count_matrix(profile,totals);top=pd.DataFrame([totals],index=['TOPLAM ÇAĞRI']);combined=pd.concat([top,matrix]);combined.index.name='Saat aralığı'
            if 'Tarih' in profile:combined=combined.rename(columns=date_day_labels(start))
            st.dataframe(styled_counts(combined).set_properties(**{'text-align':'center'}),use_container_width=True,height=TABLE_HEIGHT,column_config=weekly_column_config(combined.columns))
        except (ValueError,TypeError) as e:st.info(str(e))
        st.caption('İlk satır günlük tahmin toplamını; alt satırlar bu toplamın 48 yarım saate dağılımını gösterir. Renk tonu yarım saatlik çağrı yoğunluğunu anlatır: açık ton az, koyu ton çok çağrı.')
