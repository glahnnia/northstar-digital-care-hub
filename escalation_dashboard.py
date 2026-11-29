"""Read-only escalation analytics for the Northstar synthetic snapshot.

Queries use a read-only SQLite URI and preserve the Phase 4.3.1 source data.
The current-state records represent the fixed 2026-11-15 scenario snapshot.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
from dashboard_data import DEFAULT_DB, SNAPSHOT_UTC

ESCALATION_LABELS = {
    'ESC-01':'Safety Concern', 'ESC-02':'SLA Breach',
    'ESC-03':'Unsuccessful Outreach', 'ESC-04':'Service Access Barrier',
    'ESC-05':'Capacity Constraint', 'ESC-06':'Complex Case'
}
STATUS_VALUES = ('Open', 'Under Review', 'Action Taken', 'Closed')
SEVERITY_VALUES = ('Critical', 'High', 'Standard', 'Routine')
REFERRAL_LIFECYCLE_FILTERS = (
    'All',
    'Open escalation / closed referral',
    'Open escalation / active referral',
    'Closed escalation / active referral',
    'Closed escalation / closed referral',
)


def lifecycle_review_label(escalation_status, referral_status):
    """Classify the two independent lifecycles without changing either record."""
    is_esc_open = escalation_status != 'Closed'
    is_ref_closed = referral_status == 'Closed'
    if is_esc_open and is_ref_closed:
        return 'Review exception: open escalation on closed referral'
    if is_esc_open:
        return 'Open escalation on active referral'
    if is_ref_closed:
        return 'Both records closed'
    return 'Closed escalation on active referral'



def _connect(db_path):
    # The URI is deliberately read only; individual reads explicitly close connections.
    con = sqlite3.connect(f'file:{Path(db_path).resolve().as_posix()}?mode=ro', uri=True)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA query_only=ON')
    return con


def escalation_queue(db_path=DEFAULT_DB, status='All', severity='All', category='All', search='', limit=1500, referral_lifecycle='All'):
    if status != 'All' and status not in STATUS_VALUES: raise ValueError('Invalid escalation status')
    if severity != 'All' and severity not in SEVERITY_VALUES: raise ValueError('Invalid severity')
    if category != 'All' and category not in ESCALATION_LABELS: raise ValueError('Invalid escalation category')
    if referral_lifecycle not in REFERRAL_LIFECYCLE_FILTERS: raise ValueError('Invalid referral lifecycle filter')
    if not isinstance(limit, int) or not 1 <= limit <= 5000: raise ValueError('Invalid limit')
    filters=[]; params=[]
    if status!='All': filters.append('e.current_status=?');params.append(status)
    if severity!='All': filters.append('e.severity=?');params.append(severity)
    if category!='All': filters.append('e.escalation_code=?');params.append(category)
    if referral_lifecycle!='All':
        if referral_lifecycle.startswith('Open escalation'):
            filters.append("e.current_status!='Closed'")
        else:
            filters.append("e.current_status='Closed'")
        if referral_lifecycle.endswith('closed referral'):
            filters.append("r.current_status='Closed'")
        else:
            filters.append("r.current_status!='Closed'")
    if search and search.strip():
        filters.append('(r.referral_code LIKE ? OR reviewer.staff_code LIKE ? OR e.reason LIKE ? OR e.escalation_code LIKE ?)')
        q='%'+search.strip()[:120]+'%';params.extend([q]*4)
    where='WHERE '+' AND '.join(filters) if filters else ''
    sql=f'''SELECT e.escalation_id, r.referral_id, r.referral_code AS referral,
        e.escalation_code AS category, e.severity, e.current_status AS status,
        e.opened_at_utc AS opened_utc,
        COALESCE(reviewer.staff_code,'Unassigned') AS reviewer,
        r.current_status AS referral_status,
        e.closed_at_utc AS closed_utc,
        e.reason AS reason
        FROM escalations e JOIN referrals r ON r.referral_id=e.referral_id
        LEFT JOIN staff reviewer ON reviewer.staff_id=e.assigned_reviewer_id
        {where}
        ORDER BY CASE WHEN e.current_status='Closed' THEN 1 ELSE 0 END,
                 CASE e.severity WHEN 'Critical' THEN 0 WHEN 'High' THEN 1 WHEN 'Standard' THEN 2 ELSE 3 END,
                 e.opened_at_utc DESC, e.escalation_id DESC LIMIT ?'''
    con=_connect(db_path)
    try: df=pd.read_sql_query(sql,con,params=tuple(params+[limit]))
    finally: con.close()
    if len(df):
        df.insert(3,'category_name',df['category'].map(ESCALATION_LABELS))
        df['lifecycle_review'] = [
            lifecycle_review_label(esc, ref)
            for esc, ref in zip(df['status'], df['referral_status'])
        ]
    else:
        df['category_name']=pd.Series(dtype='object')
        df['lifecycle_review']=pd.Series(dtype='object')
    return df


def escalation_summary(db_path=DEFAULT_DB):
    con=_connect(db_path)
    try:
        counts={r['current_status']:r['n'] for r in con.execute('SELECT current_status, COUNT(*) n FROM escalations GROUP BY current_status')}
        active=int(con.execute("SELECT COUNT(*) FROM escalations WHERE current_status!='Closed'").fetchone()[0])
        urgent=int(con.execute("SELECT COUNT(*) FROM escalations WHERE current_status!='Closed' AND severity IN ('Critical','High')").fetchone()[0])
        distinct=int(con.execute("SELECT COUNT(DISTINCT referral_id) FROM escalations WHERE current_status!='Closed'").fetchone()[0])
        open_escalation_closed_referral=int(con.execute("""SELECT COUNT(*) FROM escalations e JOIN referrals r ON r.referral_id=e.referral_id
            WHERE e.current_status!='Closed' AND r.current_status='Closed'""").fetchone()[0])
        closed_with_open_referral=int(con.execute("""SELECT COUNT(*) FROM escalations e JOIN referrals r ON r.referral_id=e.referral_id
            WHERE e.current_status='Closed' AND r.current_status!='Closed'""").fetchone()[0])
        category=pd.read_sql_query('''SELECT escalation_code AS category, current_status AS status, COUNT(*) AS count
            FROM escalations GROUP BY escalation_code,current_status ORDER BY escalation_code''',con)
    finally: con.close()
    category['category_name']=category['category'].map(ESCALATION_LABELS)
    return {'total':sum(counts.values()), 'open':active,'urgent_open':urgent,
            'affected_referrals':distinct,'closed_escalation_active_referral':closed_with_open_referral,
            'open_escalation_closed_referral':open_escalation_closed_referral,
            'by_status':counts,'by_category':category}


def escalation_detail(escalation_id, db_path=DEFAULT_DB):
    con=_connect(db_path)
    try:
        row=con.execute('''SELECT e.*,r.referral_code,r.current_status AS referral_status,
            r.current_priority AS referral_priority, reviewer.staff_code AS reviewer_code,
            opener.staff_code AS opened_by_code, closer.staff_code AS closed_by_code
            FROM escalations e JOIN referrals r ON r.referral_id=e.referral_id
            LEFT JOIN staff reviewer ON reviewer.staff_id=e.assigned_reviewer_id
            LEFT JOIN staff opener ON opener.staff_id=e.opened_by_staff_id
            LEFT JOIN staff closer ON closer.staff_id=e.closed_by_staff_id
            WHERE e.escalation_id=?''',(int(escalation_id),)).fetchone()
        if row is None: return None
        events=pd.read_sql_query('''SELECT ev.occurred_at_utc AS event_time_utc,
            COALESCE(ev.from_status,'—') AS from_status,ev.to_status,
            actor.staff_code AS actor,ev.action_taken
            FROM escalation_events ev JOIN staff actor ON actor.staff_id=ev.actor_staff_id
            WHERE ev.escalation_id=? ORDER BY ev.occurred_at_utc,ev.escalation_event_id''',con,params=(int(escalation_id),))
        return dict(row),events
    finally: con.close()
