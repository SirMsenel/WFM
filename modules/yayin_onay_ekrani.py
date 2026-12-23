import streamlit as st
from ortak.personel_esleme import MAIN_LANGUAGES, plan_scope
from ortak.yayin_onaylari import proposals,vote
from ortak.takvim_gorunumu import render_calendar


def render():
    s=st.session_state;st.subheader('Plan Yayın Onayları');items=proposals(s)
    if s.get('approval_notice'):st.success(s.pop('approval_notice'))
    if not items:st.info('Henüz onaya gönderilmiş taslak yok.');return
    from ortak.personel import LANG_LABELS
    byid={r['id']:r for r in items};ident=st.selectbox('Plan',[r['id'] for r in items],format_func=lambda i:f"{byid[i]['result']['period']['start']} – {byid[i]['result']['period']['end']} · {', '.join(LANG_LABELS.get(x,x) for x in byid[i].get('languages',[])) or 'Plan'} · {byid[i]['status']} · %{byid[i]['rate']:.1f} eksik",key='approval_pick');item=byid[ident]
    from ortak.modern_kartlar import metric_cards
    metric_cards([('Planlama onayı',f"{len(item['votes'])}/2"),('Eksik ihtiyaç',f"%{item['rate']:.2f}"),('Yönetici onayı','Alındı' if item['manager'] else 'Gerekli' if item['rate']>5 else 'Gerekmiyor')])
    result=item['result']
    from ortak.planlama_gorunumu import coverage_summary,coverage_comparison_matrix,styled_coverage_comparison,roster_summary,daily_gap_summary,daily_coverage_summary,erlang_summary_cards
    roster_summary(result,'Yayınlanacak Planın Personel Özeti')
    if not set(item.get('languages',[])).isdisjoint(MAIN_LANGUAGES):erlang_summary_cards(result)
    coverage_summary(result,'Planın Doluluk ve Açık Özeti')
    daily_coverage_summary(result)
    daily_gap_summary(result)
    with st.expander('Yarım saatlerde eksik / fazla personel',expanded=True):
        import pandas as pd
        starts=list(pd.date_range(result['period']['start'],result['period']['end'],freq='7D'));chosen=st.selectbox('İncelenecek hafta',starts,format_func=lambda d:d.strftime('%d.%m.%Y'),key='approval_coverage_week') if len(starts)>1 else starts[0]
        st.caption('Hücre biçimi: atanan/ihtiyaç · fark. Kırmızı eksik, yeşil fazla, gri tam karşılanan dilimdir; — sayaca dahil değildir.')
        matrix=coverage_comparison_matrix(result['coverage'],chosen)
        st.dataframe(styled_coverage_comparison(matrix),use_container_width=True,height=430)
    from ortak.statu_kapasite_raporu import entitlement_snapshot,render_approval_capacity
    rights=result.get('status_rights')
    if rights is None:
        rights=entitlement_snapshot(s,result['plan'],result['staff']);st.caption('Bu eski onay kaydında tarihsel hak sürümü yok; hak özeti mevcut statü kurallarına göre hesaplanır.')
    st.markdown('### Yemek, Mola ve Açık Koçluk')
    render_approval_capacity(rights,result.get('breaks',[]),[r for r in result.get('breaks',[]) if r['kind']=='Koçluk Alanı'],result['period']['start'],result['period']['end'],'approval_rights',result['plan'],result['coverage'])
    st.info('Son gerekli onay verildiğinde vardiyalar otomatik yayınlanır; Tüm Vardiyalar ve Takip ekranlarında görünür.')
    approvals=item['votes']+([item['manager']] if item.get('manager') else [])
    if approvals:
        from html import escape
        for col,v in zip(st.columns(len(approvals)),approvals):
            col.markdown('<div style="border:1px solid #b9e2d4;background:#eaf8f1;border-radius:15px;padding:16px"><b>✓ '+escape(v.get('name') or v.get('as') or v['actor'])+'</b><div style="font-size:var(--wfm-fs-sm);margin-top:10px">'+escape(v['at'][:16].replace('T',' '))+'</div></div>',unsafe_allow_html=True)
    else:st.caption('Henüz onay veren yok.')
    if item['status']=='Yayınlandı':st.success('Vardiya otomatik yayınlandı. Tüm Vardiyalar ekranından inceleyebilirsin.')
    if item['status']=='Reddedildi':st.warning('Planı yeniden düzenleyip onaya gönderin. '+item.get('reject_reason',''))
    if item['status']!='Bekliyor':return
    if s['profile'].get('position') not in {'wfm','planning_manager'}:st.info('Bu hesap bu aşamada yalnızca görüntüleyebilir.');return
    if s['profile'].get('position')=='planning_manager' and item['rate']<=5:
        st.caption('Bu plan için iki planlamacı onayı yeterlidir.');return
    from ortak.donem_kilitleri import render_guard
    from ortak.yayin_onaylari import approval_languages,is_current,ready
    scope=plan_scope(approval_languages(item))
    allowed=render_guard(s,scope,result['period'],result['staff'])
    fresh=is_current(s,item)
    if not fresh:st.warning('Bu taslak kontrol edildikten sonra kaynaklar değişmiş. Reddedip güncel planı yeniden oluşturun.')
    reason=st.text_input('Ret gerekçesi',key='approval_reason');a,b=st.columns(2)
    if a.button('Onayları Tamamlanan Planı Yayınla' if ready(item) else 'İnceledim ve Yayına Onay Veriyorum',key='approval_yes',disabled=not (fresh and allowed) or (s['profile'].get('position')=='planning_manager' and item['rate']<=5)):
        try:
            completed=vote(s,ident);s['approval_notice']='Plan yayınlandı.' if completed else 'Onay kaydedildi; diğer onaylar bekleniyor.';st.rerun()
        except ValueError as e:st.error(str(e))
    if b.button('Taslağı Reddet',key='approval_no'):
        try:vote(s,ident,False,reason);st.rerun()
        except ValueError as e:st.error(str(e))

