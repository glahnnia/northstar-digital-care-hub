"""Read-only data access for Phase 4.1 Streamlit views.

All information in the bundled database is synthetic. The underlying Phase 3
workflow modules are retained, but the UI has no record-changing controls.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd

DEFAULT_DB = Path(__file__).resolve().parent / 'database' / 'northstar_care_hub.sqlite'
SNAPSHOT_UTC = '2026-11-15T23:59:59Z'  # synthetic scenario snapshot


def connect(db_path=DEFAULT_DB):
    con = sqlite3.connect(f'file:{Path(db_path).resolve()}?mode=ro', uri=True)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys = ON')
    return con


def read_sql(query, params=(), db_path=DEFAULT_DB):
    with closing(connect(db_path)) as con:
        return pd.read_sql_query(query, con, params=params)


def overview(db_path=DEFAULT_DB, as_of=SNAPSHOT_UTC):
    """Counts are snapshot-compatible with the generated data (not live production alerts).

    Current-status snapshots in the synthetic database represent 2026-11-15.
    Do not move as_of earlier than the snapshot without event reconstruction.
    """
    if as_of != SNAPSHOT_UTC:
        raise ValueError('Only the synthetic snapshot date is supported in Phase 4.1')
    with closing(connect(db_path)) as con:
        scalar = lambda sql: con.execute(sql).fetchone()[0]
        total = scalar('SELECT COUNT(*) FROM referrals')
        active = scalar("SELECT COUNT(*) FROM referrals WHERE current_status != 'Closed'")
        unassigned = scalar('''SELECT COUNT(*) FROM referrals r LEFT JOIN staff_assignments a
            ON r.referral_id=a.referral_id AND a.unassigned_at_utc IS NULL
            WHERE r.current_status!='Closed' AND a.assignment_id IS NULL''')
        escalations = scalar("SELECT COUNT(*) FROM escalations WHERE current_status!='Closed'")
        staff = scalar("SELECT COUNT(*) FROM staff WHERE is_active=1")
        overdue_open = scalar('''SELECT COUNT(DISTINCT r.referral_id) FROM referrals r
            JOIN referral_sla_obligations o ON o.referral_id=r.referral_id
            WHERE r.current_status!='Closed' AND o.final_result IS NULL AND o.due_at_utc<?
            AND NOT EXISTS(SELECT 1 FROM referral_sla_obligations newer
                WHERE newer.supersedes_obligation_id=o.obligation_id)'''.replace('?', f"'{as_of}'"))
        return {'total':total,'active':active,'closed':total-active,
                'unassigned':unassigned,'open_escalations':escalations,
                'active_staff':staff,'overdue_open':overdue_open}


def referral_queue(db_path=DEFAULT_DB, status=None, priority=None, location=None, search='', limit=1000):
    filters=[]; args=[]
    if status and status!='All': filters.append('r.current_status=?');args.append(status)
    if priority and priority!='All': filters.append('r.current_priority=?');args.append(priority)
    if location and location!='All': filters.append('l.location_name=?');args.append(location)
    if search and search.strip():
        filters.append('(r.referral_code LIKE ? OR s.staff_code LIKE ? OR d.department_name LIKE ?)')
        q=f'%{search.strip()}%';args.extend([q,q,q])
    clause='WHERE '+' AND '.join(filters) if filters else ''
    query=f'''SELECT r.referral_id, r.referral_code AS referral, r.current_status AS status,
        r.current_priority AS priority, d.department_name AS source,
        l.location_name AS location, r.received_at_utc AS received_utc,
        s.staff_code AS coordinator, r.closure_outcome_code AS outcome,
        (SELECT COUNT(*) FROM referral_needs n WHERE n.referral_id=r.referral_id) AS needs,
        (SELECT COUNT(*) FROM escalations e WHERE e.referral_id=r.referral_id
         AND e.current_status!='Closed') AS open_escalations
      FROM referrals r
      JOIN departments d ON d.department_id=r.department_id
      JOIN service_locations l ON l.location_id=r.location_id
      LEFT JOIN staff_assignments a ON a.referral_id=r.referral_id AND a.unassigned_at_utc IS NULL
      LEFT JOIN staff s ON s.staff_id=a.staff_id
      {clause} ORDER BY r.received_at_utc DESC, r.referral_id DESC LIMIT ?'''
    return read_sql(query, tuple(args)+ (int(limit),), db_path)


def referral_detail(referral_id, db_path=DEFAULT_DB):
    with closing(connect(db_path)) as con:
        main = con.execute('''SELECT r.*, d.department_name, l.location_name,
            s.display_name AS coordinator_name, s.staff_code AS coordinator_code
            FROM referrals r JOIN departments d ON d.department_id=r.department_id
            JOIN service_locations l ON l.location_id=r.location_id
            LEFT JOIN staff_assignments a ON a.referral_id=r.referral_id AND a.unassigned_at_utc IS NULL
            LEFT JOIN staff s ON s.staff_id=a.staff_id WHERE r.referral_id=?''',(referral_id,)).fetchone()
        if main is None: return None
        related = {}
        sql = {
            'needs': 'SELECT category_code AS category,deadline_at_utc AS deadline_utc,safety_flag,urgency_notes FROM referral_needs WHERE referral_id=? ORDER BY need_id',
            'outreach': 'SELECT attempted_at_utc AS attempted_utc,channel,result,successful_contact,notes FROM outreach_attempts WHERE referral_id=? ORDER BY attempted_at_utc DESC LIMIT 50',
            'status_history': 'SELECT changed_at_utc AS changed_utc,from_status,to_status,reason FROM referral_status_history WHERE referral_id=? ORDER BY changed_at_utc DESC LIMIT 50',
            'priority_history': 'SELECT assessed_at_utc AS assessed_utc,recommended_priority,confirmed_priority,needs_review,override_reason,explanation FROM priority_assessments WHERE referral_id=? ORDER BY assessed_at_utc DESC LIMIT 50',
            'escalations': 'SELECT escalation_code,current_status,opened_at_utc,reason,closure_disposition FROM escalations WHERE referral_id=? ORDER BY opened_at_utc DESC LIMIT 50',
        }
        for name, query in sql.items(): related[name]=pd.read_sql_query(query,con,params=(int(referral_id),))
        return dict(main),related


def breakdowns(db_path=DEFAULT_DB):
    return {
        'status':read_sql('SELECT current_status AS label,COUNT(*) AS count FROM referrals GROUP BY current_status ORDER BY count DESC',db_path=db_path),
        'priority':read_sql('SELECT current_priority AS label,COUNT(*) AS count FROM referrals GROUP BY current_priority ORDER BY count DESC',db_path=db_path),
        'source':read_sql('SELECT d.department_name AS label, COUNT(*) AS count FROM referrals r JOIN departments d ON d.department_id=r.department_id GROUP BY d.department_name ORDER BY count DESC',db_path=db_path),
        'needs':read_sql('SELECT category_code AS label,COUNT(*) AS count FROM referral_needs GROUP BY category_code ORDER BY count DESC',db_path=db_path),
    }


def location_names(db_path=DEFAULT_DB):
    with closing(connect(db_path)) as con:
        return [row[0] for row in con.execute('SELECT location_name FROM service_locations ORDER BY location_name')]


def team_capacity(db_path=DEFAULT_DB):
    """Read-only snapshot of effective team ownership and synthetic weighted capacity.

    This uses current synthetic referral status and active assignment intervals.
    It is not a historical event-reconstruction engine or a live staffing planner.
    """
    sql = """SELECT s.staff_id, s.staff_code AS coordinator,
        t.team_name AS team, sup.staff_code AS supervisor,
        s.available_for_assignment AS available,
        s.capacity_units,
        COUNT(DISTINCT CASE WHEN r.current_status != 'Closed' THEN a.referral_id END) AS active_referrals,
        COALESCE(SUM(CASE WHEN r.current_status = 'Closed' THEN 0
            WHEN r.current_priority = 'Critical' THEN 2.0
            WHEN r.current_priority = 'High' THEN 1.5
            WHEN r.current_priority = 'Standard' THEN 1.0
            WHEN r.current_priority = 'Routine' THEN 0.75
            WHEN r.referral_id IS NOT NULL THEN 1.0 ELSE 0 END), 0) AS load_units
      FROM staff s
      JOIN staff_role_assignments ra ON ra.staff_id=s.staff_id AND ra.role_code='CNC'
        AND ra.effective_from_utc<=? AND (ra.effective_to_utc IS NULL OR ra.effective_to_utc>?)
      JOIN team_memberships tm ON tm.staff_id=s.staff_id
        AND tm.effective_from_utc<=? AND (tm.effective_to_utc IS NULL OR tm.effective_to_utc>?)
      JOIN teams t ON t.team_id=tm.team_id
      LEFT JOIN staff sup ON sup.staff_id=tm.supervisor_staff_id
      LEFT JOIN staff_assignments a ON a.staff_id=s.staff_id
        AND a.assigned_at_utc<=? AND (a.unassigned_at_utc IS NULL OR a.unassigned_at_utc>?)
      LEFT JOIN referrals r ON r.referral_id=a.referral_id
      WHERE s.is_active=1
      GROUP BY s.staff_id,s.staff_code,t.team_name,sup.staff_code,s.available_for_assignment,s.capacity_units
      ORDER BY t.team_name,s.staff_code"""
    df = read_sql(sql,(SNAPSHOT_UTC,)*6,db_path=db_path)
    langs = read_sql("SELECT staff_id, GROUP_CONCAT(language_code || ' (' || proficiency || ')', ', ') AS languages FROM staff_languages GROUP BY staff_id",db_path=db_path)
    skills = read_sql("SELECT staff_id, GROUP_CONCAT(category_code, ', ') AS expertise FROM staff_expertise GROUP BY staff_id",db_path=db_path)
    df = df.merge(langs,on='staff_id',how='left').merge(skills,on='staff_id',how='left')
    df['utilization_pct'] = (df['load_units'] / df['capacity_units'].replace(0,float('nan'))*100).fillna(0).round(1)
    df['available'] = df['available'].astype(bool)
    df['load_units'] = df['load_units'].round(2)
    return df
