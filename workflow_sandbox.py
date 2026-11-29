"""Local-only interactive workflow sandbox for fictional Northstar records.

This is an educational harness, NOT identity authentication or production RBAC.
Original historical database is never a write target. All DB connections close
explicitly to support Windows SQLite file locking behavior.
"""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import uuid

from dashboard_data import DEFAULT_DB
from workflow.referral_engine import ReferralEngine, WorkflowError
from workflow.needs_engine import ReferralNeedsEngine
from workflow.triage_engine import TriageEngine
from workflow.assignment_engine import AssignmentEngine
from workflow.sla_escalation_engine import EscalationEngine

SIM_START = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
PARENT = Path(__file__).resolve().parent
WORKSPACE_ROOT = PARENT / '.local_workspaces'


def _ro(db):
    con = sqlite3.connect(f'file:{Path(db).resolve()}?mode=ro', uri=True)
    con.row_factory = sqlite3.Row
    return con


def sandbox_path(session_token: str):
    if not isinstance(session_token, str) or len(session_token) != 32 or any(ch not in '0123456789abcdef' for ch in session_token):
        raise ValueError('Invalid local sandbox token')
    return WORKSPACE_ROOT / f'{session_token}.sqlite'


def new_token():
    return uuid.uuid4().hex


def create_workspace(session_token, source=DEFAULT_DB):
    """Database backup into a new, isolated local file; never alters source."""
    source = Path(source).resolve()
    target = sandbox_path(session_token)
    if target.exists():
        raise WorkflowError('Workspace already exists; use explicit reset instead')
    WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)
    with closing(_ro(source)) as origin:
        with closing(sqlite3.connect(target)) as dest:
            origin.backup(dest)
    return target


def reset_workspace(session_token, source=DEFAULT_DB):
    target = sandbox_path(session_token)
    # All sandbox actions close connections before returning; on Windows no open
    # handle is retained. Backup in place avoids unlinking a locked file.
    if not target.exists():
        return create_workspace(session_token, source)
    with closing(_ro(source)) as origin:
        with closing(sqlite3.connect(target)) as dest:
            origin.backup(dest)
    return target


def sandbox_time(action_index: int):
    if action_index < 0:
        raise ValueError('Action index cannot be negative')
    return (SIM_START + timedelta(minutes=2 * action_index)).strftime('%Y-%m-%dT%H:%M:%SZ')



def resume_action_step(db):
    """Return the next synthetic clock step after a browser reconnect.

    Use persisted audit events, not Streamlit session memory, as the clock
    authority. Reserve one extra step after the latest event so repeated
    actions never reuse or precede an existing event timestamp.
    """
    with closing(_ro(db)) as con:
        latest=con.execute(
            "SELECT MAX(occurred_at_utc) FROM audit_events WHERE occurred_at_utc>=?",
            (SIM_START.strftime('%Y-%m-%dT%H:%M:%SZ'),)).fetchone()[0]
    if latest is None:
        return 1
    recorded=datetime.strptime(latest,'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    elapsed=(recorded-SIM_START).total_seconds()
    return max(1,int(elapsed // 120)+1)


def rows(db, sql, params=()):
    with closing(_ro(db)) as con:
        return [dict(r) for r in con.execute(sql, params).fetchall()]


def staff(db):
    return rows(db, '''SELECT staff_id,staff_code FROM staff WHERE is_active=1 AND staff_id<=29 ORDER BY staff_id''')


def referrals(db, statuses=None, limit=80):
    placeholders = ','.join('?' for _ in (statuses or ()))
    clause = f'WHERE r.current_status IN ({placeholders})' if statuses else ''
    return rows(db, f'''SELECT r.referral_id, r.referral_code,r.current_status,r.current_priority,
       s.staff_id AS owner_id,s.staff_code AS owner_code
       FROM referrals r LEFT JOIN staff_assignments a ON a.referral_id=r.referral_id AND a.unassigned_at_utc IS NULL
       LEFT JOIN staff s ON s.staff_id=a.staff_id
       {clause} ORDER BY r.referral_id DESC LIMIT ?''', tuple(statuses or ()) + (limit,))


def open_escalations(db, limit=80):
    return rows(db, '''SELECT e.escalation_id,e.current_status,e.escalation_code,e.assigned_reviewer_id,
       r.referral_code,r.current_status AS referral_status
       FROM escalations e JOIN referrals r ON r.referral_id=e.referral_id
       WHERE e.current_status!='Closed' ORDER BY e.escalation_id DESC LIMIT ?''', (limit,))


def recent_audit(db, limit=12):
    return rows(db, '''SELECT occurred_at_utc,action_type,actor_staff_id,object_table,object_id,reason
       FROM audit_events ORDER BY audit_event_id DESC LIMIT ?''', (limit,))


def create_training_referral(db, *, actor_id=1, action_index=0):
    stamp = sandbox_time(action_index)
    code = f'NS-DEMO-{uuid.uuid4().hex[:8].upper()}'
    rid = ReferralEngine(db).create_referral(
        actor_id=actor_id,referral_code=code,client_id=1,department_id=1,location_id=1,
        received_at_utc=stamp,reason='Explicitly created synthetic UI test case')
    return rid, code



def need_categories(db):
    return rows(db, 'SELECT category_code,category_name FROM service_categories ORDER BY category_name')


def documented_needs(db, referral_id):
    return rows(db, """SELECT n.need_id,c.category_name,n.urgency_notes,n.safety_flag,
                              n.deadline_at_utc
                       FROM referral_needs n
                       JOIN service_categories c ON c.category_code=n.category_code
                       WHERE n.referral_id=? AND n.is_active=1 ORDER BY n.need_id""",
                (referral_id,))


def record_need(db, referral_id, *, actor_id, category_code, notes, safety_flag, action_index):
    return ReferralNeedsEngine(db).add_need(
        referral_id, actor_id=actor_id, category_code=category_code,
        notes=notes, safety_flag=safety_flag, at_utc=sandbox_time(action_index))


def request_priority(db, referral_id, *, actor_id, information_only, action_index):
    return TriageEngine(db).recommend(referral_id, actor_id=actor_id,
                                      information_only=information_only,
                                      at_utc=sandbox_time(action_index))


def latest_priority_assessment(db, referral_id):
    results=rows(db, """SELECT assessment_id, recommended_priority, confirmed_priority,
                               needs_review, explanation
                        FROM priority_assessments
                        WHERE referral_id=? ORDER BY assessment_id DESC LIMIT 1""",
                 (referral_id,))
    return results[0] if results else None


def confirm_priority(db, assessment_id, *, actor_id, confirmed_priority,
                     override_reason, action_index):
    return TriageEngine(db).confirm(
        assessment_id, actor_id=actor_id, confirmed_priority=confirmed_priority,
        override_reason=override_reason, at_utc=sandbox_time(action_index))


def transition_referral(db, rid, *, actor_id, to_status, reason, action_index,
                        closure_outcome=None, closure_reason=None):
    return ReferralEngine(db).change_status(
        rid,actor_id=actor_id,new_status=to_status,reason=reason,
        at_utc=sandbox_time(action_index),closure_outcome=closure_outcome,
        closure_reason=closure_reason)


def outreach(db, rid, *, actor_id, channel, result, successful_contact, notes, action_index, review_reason=None):
    return ReferralEngine(db).record_outreach(
        rid,actor_id=actor_id,channel=channel,result=result,
        successful_contact=successful_contact,notes=notes,review_reason=review_reason,at_utc=sandbox_time(action_index))


def change_escalation(db, eid, *, actor_id, to_status, action, action_index, disposition=None):
    return EscalationEngine(db).transition(eid,actor_id=actor_id,to_status=to_status,
         action_taken=action,at_utc=sandbox_time(action_index),closure_disposition=disposition)


def escalation_reviewer_scope(db, eid, action_index):
    return EscalationEngine(db).reviewer_scope(eid, at_utc=sandbox_time(action_index))


def reassign_escalation_reviewer(db, eid, *, actor_id, new_reviewer_id, reason, action_index):
    return EscalationEngine(db).reassign_reviewer(eid, actor_id=actor_id,
        new_reviewer_id=new_reviewer_id,reason=reason,at_utc=sandbox_time(action_index))


def recommendation(db, rid, supervisor_id, action_index):
    return AssignmentEngine(db).recommend(rid,actor_id=supervisor_id,
                                        at_utc=sandbox_time(action_index),max_candidates=5)


def approve_assignment(db, rid, supervisor_id, coordinator_id, *, reason, action_index):
    """Recheck current candidate eligibility then approve only a recommended staffer.

    Local single-user demonstration, not an atomic production decision pipeline.
    """
    rec = recommendation(db,rid,supervisor_id,action_index)
    if coordinator_id not in {x.staff_id for x in rec.candidates}:
        raise WorkflowError('Coordinator is not currently eligible according to the assignment engine')
    return ReferralEngine(db).assign(rid,actor_id=supervisor_id,coordinator_id=coordinator_id,
                                     reason=reason,at_utc=sandbox_time(action_index + 1))


def apply_capacity_scenario(db, multiplier):
    """Explicit what-if edit to sandbox capacities, not original records."""
    if multiplier not in (2,3,4):
        raise ValueError('Use a supported illustrative multiplier')
    with closing(sqlite3.connect(db)) as con:
        with con:
            # Applied to absolute baseline values so repeated clicks don't compound.
            with closing(_ro(DEFAULT_DB)) as base:
                original=base.execute("SELECT staff_id,capacity_units FROM staff WHERE staff_id<=24").fetchall()
            con.executemany('UPDATE staff SET capacity_units=? WHERE staff_id=?',
                            [(float(r['capacity_units'])*multiplier,r['staff_id']) for r in original])
    return multiplier


def integrity(db):
    with closing(_ro(db)) as con:
        return con.execute('PRAGMA integrity_check').fetchone()[0], con.execute('PRAGMA foreign_key_check').fetchall()
