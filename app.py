"""Northstar Digital Care Hub | Streamlit prototype.

Historical dashboards remain read-only; a separate synthetic workflow sandbox is available. This is not
an authenticated medical system or an emergency response service.
"""
from pathlib import Path
import streamlit as st
import plotly.express as px
from assignment_preview import preview_choices, preview_recommendation
from escalation_dashboard import ESCALATION_LABELS, escalation_queue, escalation_summary, escalation_detail, REFERRAL_LIFECYCLE_FILTERS
from workflow.referral_engine import WorkflowError
from workflow_sandbox_page import render_sandbox
from dashboard_data import (DEFAULT_DB, SNAPSHOT_UTC, overview, team_capacity, referral_queue,
                            referral_detail, breakdowns, location_names)

st.set_page_config(page_title='Northstar | Digital Care Hub', page_icon='🌿',layout='wide',initial_sidebar_state='expanded')

# Presentation styling lives in styles/main.css, separate from Python logic.
css_path = Path(__file__).resolve().parent / "styles" / "main.css"
st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

# Apply an explicit light Plotly theme so chart labels never inherit a dark
# application or browser theme's pale text.
def style_chart(fig):
    fig.update_layout(
        template='plotly_white',
        paper_bgcolor='#FAF8F0',
        plot_bgcolor='#FAF8F0',
        font=dict(family='Arial, sans-serif', color='#25382E', size=13),
        legend=dict(font=dict(color='#25382E', size=12), bgcolor='rgba(0,0,0,0)'),
        hoverlabel=dict(font=dict(color='#25382E')),
    )
    fig.update_xaxes(
        tickfont=dict(color='#3D5849', size=12),
        title_font=dict(color='#294735', size=13),
        gridcolor='#DFE7DF',
        linecolor='#819C88',
        zeroline=False,
    )
    fig.update_yaxes(
        tickfont=dict(color='#3D5849', size=12),
        title_font=dict(color='#294735', size=13),
        gridcolor='#DFE7DF',
        linecolor='#819C88',
        zeroline=False,
    )
    return fig

DB = DEFAULT_DB

st.sidebar.markdown('## 🌿 NORTHSTAR')
st.sidebar.caption('DIGITAL CARE HUB')
page=st.sidebar.radio('Workspace', ['Operations Overview','Referral Queue','Referral Detail','Team Capacity','Assignment Preview','Workflow Analytics','Escalation Management','Workflow Sandbox','System Documentation'])
st.sidebar.divider()
st.sidebar.caption('SYNTHETIC DATA • LOCAL WORKFLOW SANDBOX')
st.sidebar.caption('Scenario snapshot: November 15, 2026')
st.sidebar.caption('Emerald Edition | Synthetic Demonstration')

st.markdown('<div class="ns-kicker">Northstar Health System / Community-Based Care</div>',unsafe_allow_html=True)
st.title(page)
st.markdown('<div class="ns-sub">A centralized digital operations workspace for care navigation and referral coordination.</div>',unsafe_allow_html=True)

if page=='Operations Overview':
    st.markdown('<div class="ns-notice">Historical demonstration snapshot (November 15, 2026). The figures below are synthetic, not live operational alerts.</div>',unsafe_allow_html=True)
    k=overview(DB)
    cols=st.columns(4)
    for col,(label,value) in zip(cols,[('Active referrals',k['active']),('Pending assignment',k['unassigned']),('Open escalations',k['open_escalations']),('Overdue active SLAs',k['overdue_open'])]):
        col.metric(label, f'{value:,}')
    st.write('')
    a,b=st.columns(2)
    charts=breakdowns(DB)
    with a:
        st.subheader('Referral Status')
        fig=px.bar(charts['status'],x='count',y='label',orientation='h',color_discrete_sequence=['#28654B'],labels={'count':'Referrals','label':''})
        fig.update_layout(yaxis={'categoryorder':'total ascending'},plot_bgcolor='#FAF8F0',paper_bgcolor='#FAF8F0',margin=dict(l=10,r=10,t=10,b=25),height=330)
        st.plotly_chart(style_chart(fig),use_container_width=True)
    with b:
        st.subheader('Priority Distribution')
        fig=px.pie(charts['priority'],values='count',names='label',hole=.57,color='label',color_discrete_map={'Critical':'#9B4B3F','High':'#C79B50','Standard':'#287354','Routine':'#9FB8A6'})
        fig.update_layout(paper_bgcolor='#FAF8F0',margin=dict(l=10,r=10,t=10,b=20),height=330)
        st.plotly_chart(style_chart(fig),use_container_width=True)
    st.subheader('Referral Sources')
    fig=px.bar(charts['source'],x='label',y='count',color_discrete_sequence=['#B58B35'],labels={'label':'Department','count':'Referrals'})
    fig.update_layout(plot_bgcolor='#FAF8F0',paper_bgcolor='#FAF8F0',margin=dict(l=10,r=10,t=15,b=10),height=310)
    st.plotly_chart(style_chart(fig),use_container_width=True)
    st.caption(f"{k['total']:,} historical referrals • {k['closed']:,} closed • {k['active_staff']} synthetic staff. Overdue count is calculated for active referrals with an unfinalized, nonsuperseded SLA as of the scenario snapshot.")

elif page=='Referral Queue':
    st.markdown('<div class="ns-notice">Search and filter historical synthetic referrals. This release supports exploration only; editing actions are intentionally disabled until authorization and integration testing.</div>',unsafe_allow_html=True)
    f1,f2,f3,f4=st.columns([1.2,1.2,1.5,2])
    status=f1.selectbox('Status',['All','Received','Under Review','Awaiting Information','Ready for Assignment','Assigned','In Progress','Closed'])
    priority=f2.selectbox('Priority',['All','Critical','High','Standard','Routine'])
    location=f3.selectbox('Location',['All']+location_names(DB))
    search=f4.text_input('Search code, staff code, or source',placeholder='e.g. NS-00001')
    data=referral_queue(DB,status,priority,location,search,limit=3000)
    st.caption(f'{len(data):,} matching referrals (maximum 3,000 rows shown)')
    st.dataframe(data.drop(columns=['referral_id']),hide_index=True,use_container_width=True,height=440)
    if len(data):
        ids=data.set_index('referral')['referral_id'].to_dict()
        choice=st.selectbox('Open referral details',data['referral'].tolist(),index=0)
        if st.button('View referral record',type='primary'):
            st.session_state['selected_referral_id']=int(ids[choice]);st.session_state['detail_from_queue']=True
            st.info('Selected referral saved. Open **Referral Detail** in the sidebar to inspect its history.')

elif page=='Referral Detail':
    st.markdown('<div class="ns-notice">Read-only referral histories protect the integrity of the original synthetic dataset.</div>',unsafe_allow_html=True)
    rid=st.number_input('Referral ID',min_value=1,max_value=3000,value=int(st.session_state.get('selected_referral_id',1)),step=1)
    detail=referral_detail(rid,DB)
    if detail is None: st.warning('No referral found.')
    else:
        rec,events=detail
        st.subheader(f"{rec['referral_code']} · {rec['current_status']}")
        c1,c2,c3=st.columns(3)
        c1.metric('Priority',rec['current_priority'] or 'Not yet confirmed')
        c2.metric('Coordinator',rec['coordinator_code'] or 'Unassigned')
        c3.metric('Outcome',rec['closure_outcome_code'] or 'Active / not recorded')
        st.write(f"**Source:** {rec['department_name']}  |  **Location:** {rec['location_name']}  |  **Received (UTC):** {rec['received_at_utc']}")
        tabs=st.tabs(['Needs','Outreach','Status history','Priority history','Escalations'])
        for tab,(name,df) in zip(tabs,events.items()):
            with tab:
                if df.empty: st.info('No historical records in this category.')
                else: st.dataframe(df,hide_index=True,use_container_width=True,height=300)

elif page=='Workflow Analytics':
    st.markdown('<div class="ns-notice">Descriptive analytics based on synthetic historical referrals. These charts summarize care needs and referral sources; they do not calculate comprehensive SLA performance rates.</div>',unsafe_allow_html=True)
    charts=breakdowns(DB)
    a,b=st.columns(2)
    with a:
        st.subheader('Community-based care needs')
        fig=px.bar(charts['needs'],x='count',y='label',orientation='h',color_discrete_sequence=['#28654B'])
        fig.update_layout(yaxis={'categoryorder':'total ascending'},plot_bgcolor='#FAF8F0',paper_bgcolor='#FAF8F0',height=350)
        st.plotly_chart(style_chart(fig),use_container_width=True)
    with b:
        st.subheader('Department referral volume')
        fig=px.bar(charts['source'],x='count',y='label',orientation='h',color_discrete_sequence=['#B58B35'])
        fig.update_layout(yaxis={'categoryorder':'total ascending'},plot_bgcolor='#FAF8F0',paper_bgcolor='#FAF8F0',height=350)
        st.plotly_chart(style_chart(fig),use_container_width=True)

elif page=='Team Capacity':
    st.markdown('<div class="ns-notice">Workload and capacity data from the synthetic November 15, 2026 snapshot. This page is read-only and does not approve or change case assignments.</div>',unsafe_allow_html=True)
    capacity = team_capacity(DB)
    teams = ['All'] + sorted(capacity['team'].dropna().unique().tolist())
    selected = st.selectbox('Care navigation team', teams)
    view = capacity if selected == 'All' else capacity[capacity['team'] == selected]
    a,b,c,d = st.columns(4)
    a.metric('Care coordinators', f'{len(view):,}')
    b.metric('Active assigned referrals', f'{int(view["active_referrals"].sum()):,}')
    c.metric('Available for new referrals', f'{int(view["available"].sum()):,}')
    d.metric('At or above capacity', f'{int((view["utilization_pct"] >= 100).sum()):,}')
    st.subheader('Capacity by Coordinator')
    chart = view.sort_values('utilization_pct', ascending=True)
    fig = px.bar(chart, x='utilization_pct', y='coordinator', orientation='h',
                 color_discrete_sequence=['#28654B'], labels={'utilization_pct':'Workload utilization (%)', 'coordinator':'Coordinator'})
    fig.update_layout(height=max(350, min(1050, 38*len(chart))), margin=dict(l=10,r=10,t=10,b=30))
    fig.add_vline(x=100, line_color='#B58B35', line_dash='dash', annotation_text='100% capacity')
    st.plotly_chart(style_chart(fig), use_container_width=True)
    st.subheader('Coordinator Workload Detail')
    display = view[['coordinator','team','supervisor','available','active_referrals','load_units','capacity_units','utilization_pct','languages','expertise']].rename(columns={
        'coordinator':'Coordinator','team':'Team','supervisor':'Supervisor',
        'available':'Available','active_referrals':'Active referrals',
        'load_units':'Workload units','capacity_units':'Capacity units',
        'utilization_pct':'Utilization (%)','languages':'Languages','expertise':'Expertise'})
    st.dataframe(display,hide_index=True,use_container_width=True,height=430)
    st.caption('Utilization is calculated from active assigned referrals using synthetic priority weights: Critical 2.0, High 1.5, Standard 1.0, Routine 0.75. These limits are demonstration assumptions, not staffing standards.')
    st.info('Explore the new Assignment Preview page to review supervisor-scoped candidate recommendations and capacity scenarios. This page does not approve or modify assignments.')

elif page=='Assignment Preview':
    st.markdown('<div class="ns-notice">This preview runs the real assignment recommendation rules on a temporary copy of the synthetic database. It does not approve assignments, authenticate supervisors, or modify the source records.</div>', unsafe_allow_html=True)
    choices = preview_choices(DB)
    if not choices:
        st.warning('There are no currently eligible unassigned referrals for this demonstration snapshot.')
    else:
        options = {f"{r['referral_code']} | {r['current_priority']} | {r['team_name']}": r for r in choices}
        selection = st.selectbox('Select an unassigned referral', list(options))
        selected = options[selection]
        st.caption(f"Supervisor scope: {selected['supervisor_code']} · Status: {selected['current_status']} · Priority: {selected['current_priority']}")
        scenario = st.selectbox('Capacity scenario', ['Current capacity (baseline)', '2× capacity (hypothetical)', '3× capacity (hypothetical)', '4× capacity (hypothetical)'], index=0)
        multiplier = {'Current capacity (baseline)': 1.0, '2× capacity (hypothetical)': 2.0, '3× capacity (hypothetical)': 3.0, '4× capacity (hypothetical)': 4.0}[scenario]
        if multiplier > 1:
            st.warning('What-if simulation only: coordinator capacity limits are multiplied in a disposable database copy. These are not staffing recommendations or validated standards.')
        if st.button('Preview assignment recommendations', type='primary'):
            try:
                result = preview_recommendation(selected['referral_id'], selected['supervisor_id'], multiplier, DB)
                st.subheader('Recommendation Results')
                st.caption(f"Rule: {result.rule_version} · Priority: {result.priority} · Required language: {result.required_language} · Needs: {', '.join(result.need_categories)}")
                if result.candidates:
                    st.success(f'{len(result.candidates)} ranked eligible coordinators (preview only). Supervisor approval is not available in this release.')
                    for rank, candidate in enumerate(result.candidates, start=1):
                        with st.expander(f"#{rank}  {candidate.staff_code} · Score {candidate.score:.1f}/100 · Projected utilization {candidate.projected_utilization:.0%}", expanded=rank==1):
                            st.write(f"**{candidate.display_name}** · Language: {candidate.language} ({candidate.language_proficiency}) · Projected workload: {candidate.projected_load_units:g} / {candidate.capacity_units:g} units")
                            for reason in candidate.reasons:
                                st.write('• ' + reason)
                else:
                    st.warning('No eligible coordinator under the selected scenario. A supervisory capacity review is required; the engine does not force an assignment.')
                if result.excluded:
                    with st.expander(f'Why {len(result.excluded)} team candidates were excluded'):
                        for record in result.excluded:
                            st.write(f"**{record['staff_code']}**: {'; '.join(record['reasons'])}")
                st.caption('No changes were made to the source database. Any engine-generated audit event existed only in the discarded temporary simulation copy.')
            except (WorkflowError, ValueError) as err:
                st.error(f'Unable to preview this referral: {err}')

elif page=='Escalation Management':
    st.markdown('<div class="ns-notice">Historical demonstration snapshot as of November 15, 2026 (not live data). This page is read-only: no supervisor approvals, notifications, or record modifications occur here.</div>',unsafe_allow_html=True)
    summary=escalation_summary(DB)
    m1,m2,m3,m4=st.columns(4)
    m1.metric('Open escalations',f"{summary['open']:,}")
    m2.metric('Critical / high open',f"{summary['urgent_open']:,}")
    m3.metric('Referrals with open escalations',f"{summary['affected_referrals']:,}")
    m4.metric('Open escalations, closed referral',f"{summary['open_escalation_closed_referral']:,}")
    st.caption('The fourth metric identifies review exceptions across independent escalation and referral lifecycles. These are synthetic historical records, not live alerts.')
    if summary['open_escalation_closed_referral']:
        st.warning(f"Review required: {summary['open_escalation_closed_referral']} open escalations are linked to closed referrals. Use the Referral lifecycle filter below to inspect these exceptions; the underlying records are never automatically changed.")
    left,right=st.columns([1,1.2])
    with left:
        st.subheader('Escalations by Category')
        cat=summary['by_category'].groupby('category_name',as_index=False)['count'].sum()
        fig=px.bar(cat,x='count',y='category_name',orientation='h',color_discrete_sequence=['#28654B'],labels={'count':'Escalations','category_name':''})
        fig.update_layout(yaxis={'categoryorder':'total ascending'},height=350,margin=dict(l=10,r=10,t=10,b=20))
        st.plotly_chart(style_chart(fig),use_container_width=True)
    with right:
        st.subheader('Escalation Status Distribution')
        status_frame=summary['by_category'].groupby('status',as_index=False)['count'].sum()
        fig=px.bar(status_frame,x='status',y='count',color_discrete_sequence=['#B58B35'],labels={'status':'Status','count':'Escalations'})
        fig.update_layout(height=350,margin=dict(l=10,r=10,t=10,b=20))
        st.plotly_chart(style_chart(fig),use_container_width=True)
    st.subheader('Escalation Review Queue')
    f1,f2,f3,f4=st.columns([1.1,1.1,1.4,2])
    status=f1.selectbox('Escalation status',['All','Open','Under Review','Action Taken','Closed'])
    severity=f2.selectbox('Severity',['All','Critical','High','Standard','Routine'])
    category=f3.selectbox('Category',['All']+list(ESCALATION_LABELS),format_func=lambda c: 'All categories' if c=='All' else f'{c} · {ESCALATION_LABELS[c]}')
    search=f4.text_input('Find referral, reviewer, or reason',placeholder='e.g. NS-00110')
    lifecycle=st.selectbox('Referral lifecycle', REFERRAL_LIFECYCLE_FILTERS,
                           help='Cross-check escalation and referral status without modifying historical records.')
    queue=escalation_queue(DB,status,severity,category,search,referral_lifecycle=lifecycle)
    st.caption(f'{len(queue):,} matching escalation records (up to 1,500 shown).')
    display=queue[['escalation_id','referral','category','category_name','severity','status','reviewer','referral_status','lifecycle_review','opened_utc']].rename(columns={
        'escalation_id':'ID','referral':'Referral','category':'Code','category_name':'Category',
        'severity':'Severity','status':'Escalation status','reviewer':'Reviewer',
        'referral_status':'Referral status','lifecycle_review':'Lifecycle review','opened_utc':'Opened (UTC)'})
    st.dataframe(display,hide_index=True,use_container_width=True,height=400)
    if not queue.empty:
        choices={f"#{int(row.escalation_id)} · {row.referral} · {row.category} · {row.status}":int(row.escalation_id) for row in queue.itertuples()}
        chosen=st.selectbox('Inspect escalation and history',list(choices))
        data=escalation_detail(choices[chosen],DB)
        if data:
            record,events=data
            st.subheader('Selected Escalation')
            c1,c2,c3=st.columns(3)
            c1.metric('Escalation status',record['current_status'])
            c2.metric('Severity',record['severity'])
            c3.metric('Referral status',record['referral_status'])
            st.write(f"**Referral:** {record['referral_code']} · **Category:** {record['escalation_code']} — {ESCALATION_LABELS.get(record['escalation_code'],'Other')}")
            st.write(f"**Assigned reviewer:** {record['reviewer_code'] or 'Not assigned'} · **Opened:** {record['opened_at_utc']} UTC")
            st.write(f"**Reason:** {record['reason']}")
            if record['current_status']!='Closed' and record['referral_status']=='Closed':
                st.warning('Review exception: this escalation remains open although its referral is closed. The two statuses are tracked independently; investigate the escalation and document a disposition rather than automatically closing or reopening either record.')
            if record['current_status']=='Closed':
                st.success('This escalation is closed. Its associated referral has a separately maintained status.')
                st.write(f"**Closure disposition:** {record['closure_disposition']} · **Closed:** {record['closed_at_utc']} UTC · **Closed by:** {record['closed_by_code']}")
            else:
                st.info('Supervisor review details are provided for inspection only. Authorized actions will be added after integration testing.')
            st.subheader('Escalation Action History')
            if events.empty: st.caption('No event history recorded for this escalation.')
            else: st.dataframe(events,hide_index=True,use_container_width=True,height=min(350,65+len(events)*36))
    else:
        st.info('No escalations match these filters. Try a different status, severity, or category.')

elif page=='Workflow Sandbox':
    render_sandbox()

else:
    st.markdown('''### Implementation status

**Isolated workflow sandbox:** Operations Overview, Referral Queue, Referral Detail, Team Capacity, Assignment Preview, Escalation Management, and introductory Workflow Analytics.

**Implemented:** Local demonstration workflow actions on isolated database copies. **Remaining before production use:** real authentication, permission/security evaluation, healthcare integrations, and operational validation. Browser-tested synthetic referral workflows are available in the isolated sandbox.

### Technical stack
Python · SQLite · pandas · Plotly · Streamlit

### Important boundaries
- All records are fictional and synthetic.
- Historical dashboards are **read-only**. The Workflow Sandbox supports limited synthetic writes, with no real authentication or healthcare integrations.
- The application does not provide clinical triage, emergency response, or benefit eligibility decisions.
- The scenario dashboard uses a fixed historical snapshot, not the computer's current clock.
- Assignment recommendations run only against an isolated temporary database copy; no approval or live writes are available.
''')
