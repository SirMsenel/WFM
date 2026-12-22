"""Takvim Görünümü — tüm ekranlarda yalnızca ad soyad, tarih ve vardiya hücreleri."""
import streamlit as st
from ortak.planlama import calendar_grid
from ortak.vardiya_gorunumu import cell_style


def render_calendar(rows,people,start,end,key=None,height=450,statuses=None):
    grid=calendar_grid({'source_rows':rows,'staff':people,'exam_keys':set()},{'start':start,'end':end})
    if grid.empty:st.info('Gösterilecek kayıt yok.');return grid
    cells=None
    if statuses is not None:
        from ortak.statu_kartlari import status_cells
        from modules.vardiya_plani.vardiya_motoru import bounds
        import pandas as pd
        shifts=[(str(row['employee_id']),str(row['date']),bounds(row)) for row in rows if bounds(row)]
        linked=[]
        for item in statuses:
            a,b=pd.Timestamp(item['start']),pd.Timestamp(item['end'])
            match=next((day for eid,day,span in shifts if eid==str(item['employee_id']) and (not item.get('date') or str(item['date'])==day) and pd.Timestamp(span[0])<=a and b<=pd.Timestamp(span[1])),None)
            if match is not None:linked.append(dict(item,date=match))
        cells=status_cells(linked,people,start,end)
    modern_grid(grid,key or 'shared_roster',cell_cards=cells)
    return grid


def modern_grid(grid,key,cell_cards=None):
    from html import escape
    import math
    if grid.empty:st.info('Kayıt yok.');return
    per_page=25;pages=math.ceil(len(grid)/per_page)
    page=st.number_input('Takvim sayfası',min_value=1,max_value=max(1,pages),value=1,key=key+'_page') if pages>1 else 1
    shown=grid.iloc[(page-1)*per_page:page*per_page]
    css='<style>.roster-shell{border:1px solid #dae5ee;border-radius:18px;overflow:auto;max-height:620px;box-shadow:0 5px 20px #173e5008}.modern-roster{border-collapse:separate;border-spacing:0;min-width:100%;font-size:var(--wfm-fs-sm)}.modern-roster th{background:#edf5f8;color:#254c61;padding:13px 11px;position:sticky;top:0;z-index:2;white-space:nowrap;border-bottom:1px solid #dce7ed}.modern-roster td{padding:7px 9px;border-bottom:1px solid #eff3f7;text-align:center;white-space:nowrap}.modern-roster th:first-child,.modern-roster td:first-child{position:sticky;left:0;text-align:left;min-width:160px;background:#f8fbfd;z-index:1;font-weight:650;color:#24465a}.modern-roster th:first-child{z-index:3}.shift-pill{display:block;padding:8px 10px;border-radius:9px;min-width:90px}.modern-roster tr:hover td{border-bottom-color:#a5cdd6}</style>'
    head=''.join('<th>'+escape(str(c)).replace('\n','<br>')+'</th>' for c in grid)
    rows=[]
    for row_index,r in shown.iterrows():
        cells=[]
        for i,value in enumerate(r):
            text=escape(str(value)).replace("\n","<br>")
            extras=''
            if i and cell_cards and cell_cards.get((row_index,grid.columns[i])):
                from ortak.statu_kartlari import compact_status_html
                extras=compact_status_html(cell_cards[(row_index,grid.columns[i])],str(grid.columns[i]))
            cells.append('<td>'+text+'</td>' if i==0 else '<td><span class="shift-pill" style="'+cell_style(value)+'">'+text+'</span>'+extras+'</td>')
        rows.append('<tr>'+''.join(cells)+'</tr>')
    st.markdown(css+'<div class="roster-shell"><table class="modern-roster"><thead><tr>'+head+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>',unsafe_allow_html=True)
