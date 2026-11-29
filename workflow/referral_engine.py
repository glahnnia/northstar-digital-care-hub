"""Phase 3.1: transactional referral intake, state changes, assignment, and audit.

Prototype rules operate only against synthetic records. This module is NOT a
production authentication, access-control, clinical or emergency-response system.
Caller-provided staff IDs are accepted for a test harness, not authenticated.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from outreach_validation import classify_contact_notes
from datetime import datetime, timezone
from pathlib import Path

WORKFLOW_VERSION = "WF-1.0"
ADMIN_CLOSE_OUTCOMES = {"DUPLICATE", "OUT_OF_SCOPE", "ADMIN_OTHER", "DECLINED"}

class WorkflowError(Exception):
    """A workflow rule or authorization constraint has been violated."""

def utc_text(value=None):
    if value is None:
        value = datetime.now(timezone.utc)
    if isinstance(value, str):
        # Require canonical timestamp so lexical order matches chronological order.
        try:
            obj = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except ValueError as e:
            raise WorkflowError("Timestamp must use UTC YYYY-MM-DDTHH:MM:SSZ") from e
        return obj.strftime("%Y-%m-%dT%H:%M:%SZ")
    if value.tzinfo is None:
        raise WorkflowError("Timezone-aware datetime required")
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def require(condition, message):
    if not condition:
        raise WorkflowError(message)

class ReferralEngine:
    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)

    @contextmanager
    def transaction(self):
        con = sqlite3.connect(self.database_path)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA busy_timeout = 5000")
        try:
            con.execute("BEGIN IMMEDIATE")
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    @staticmethod
    def _actor(con, staff_id, at):
        row = con.execute("SELECT is_active FROM staff WHERE staff_id=?", (staff_id,)).fetchone()
        require(row is not None and row['is_active'] == 1, "Actor is not an active staff member")
        roles = {r[0] for r in con.execute('''
            SELECT role_code FROM staff_role_assignments
            WHERE staff_id=? AND effective_from_utc<=?
            AND (effective_to_utc IS NULL OR effective_to_utc>?)
        ''', (staff_id, at, at))}
        require(bool(roles), 'Actor has no effective role')
        return roles

    @staticmethod
    def _require_permission(con, roles, code):
        allowed = con.execute(
            'SELECT 1 FROM role_permissions WHERE role_code IN (%s) AND permission_code=? LIMIT 1' % ','.join('?'*len(roles)),
            (*sorted(roles), code)
        ).fetchone()
        require(allowed is not None, f'Permission denied: {code}')

    @staticmethod
    def _membership(con, staff_id, at):
        return con.execute('''SELECT * FROM team_memberships
           WHERE staff_id=? AND effective_from_utc<=?
           AND (effective_to_utc IS NULL OR effective_to_utc>?)
           ORDER BY effective_from_utc DESC LIMIT 1''', (staff_id, at, at)).fetchone()

    @staticmethod
    def _owner(con, rid):
        return con.execute('SELECT * FROM staff_assignments WHERE referral_id=? AND unassigned_at_utc IS NULL', (rid,)).fetchone()

    @staticmethod
    def _event(con, kind, table, object_id, actor, before, after, reason, at):
        con.execute('''INSERT INTO audit_events
          (occurred_at_utc,actor_staff_id,action_type,object_table,object_id,before_json,after_json,reason)
          VALUES (?,?,?,?,?,?,?,?)''', (
            at,actor,kind,table,str(object_id),json.dumps(before, sort_keys=True) if before is not None else None,
            json.dumps(after, sort_keys=True) if after is not None else None,reason
        ))

    @staticmethod
    def _referral(con, rid):
        row = con.execute('SELECT * FROM referrals WHERE referral_id=?', (rid,)).fetchone()
        require(row is not None, 'Referral does not exist')
        return row

    @staticmethod
    def _chronology(con, referral, at):
        require(at >= referral['received_at_utc'], 'Action predates referral receipt')
        for table, field in [('referral_status_history','changed_at_utc'),('outreach_attempts','attempted_at_utc')]:
            if table=='referral_status_history':
                q=f'SELECT MAX({field}) FROM {table} WHERE referral_id=?'
                latest=con.execute(q,(referral['referral_id'],)).fetchone()[0]
                if latest: require(at >= latest, 'Action predates recorded referral activity')

    @staticmethod
    def _can_manage(con, rid, actor_id, roles, at, allow_unassigned_intake=False):
        own = ReferralEngine._owner(con, rid)
        if 'SUP' in roles:
            if own is None:
                return True
            staff_team=ReferralEngine._membership(con, own['staff_id'], at)
            if staff_team and staff_team['supervisor_staff_id']==actor_id:
                return True
        if 'CNC' in roles:
            if own is not None and own['staff_id']==actor_id:
                return True
            if own is None and allow_unassigned_intake:
                return True
        return False

    def create_referral(self, *, actor_id, referral_code, client_id, department_id, location_id, received_at_utc=None, reason='New synthetic referral'):
        at=utc_text(received_at_utc)
        require(referral_code.strip() and reason.strip(), 'Referral code and reason required')
        with self.transaction() as con:
            roles=self._actor(con,actor_id,at)
            self._require_permission(con,roles,'REFERRAL_CREATE')
            con.execute('''INSERT INTO referrals
              (referral_code,client_id,department_id,location_id,received_at_utc,
               current_status,created_at_utc,updated_at_utc) VALUES(?,?,?,?,?,?,?,?)''',
               (referral_code,client_id,department_id,location_id,at,'Received',at,at))
            rid=con.execute('SELECT last_insert_rowid()').fetchone()[0]
            con.execute('''INSERT INTO referral_status_history
             (referral_id,from_status,to_status,changed_at_utc,actor_staff_id,reason,workflow_version)
             VALUES(?,NULL,'Received',?,?,?,?)''',(rid,at,actor_id,reason,WORKFLOW_VERSION))
            self._event(con,'REFERRAL_CREATED','referrals',rid,actor_id,None,{'status':'Received','code':referral_code},reason,at)
            return rid

    def change_status(self, referral_id, *, actor_id, new_status, reason, at_utc=None,
                      closure_outcome=None, closure_reason=None):
        at=utc_text(at_utc)
        require(reason and reason.strip(), 'Transition reason required')
        with self.transaction() as con:
            roles=self._actor(con,actor_id,at)
            referral=self._referral(con,referral_id)
            self._chronology(con,referral,at)
            from_status=referral['current_status']
            t=con.execute('''SELECT supervisor_only FROM status_transitions
                 WHERE from_status=? AND to_status=?''',(from_status,new_status)).fetchone()
            require(t is not None,'Transition not permitted')
            if t['supervisor_only']:
                require('SUP' in roles, 'Supervisor approval required')
            if from_status=='Closed':
                self._require_permission(con,roles,'REFERRAL_REOPEN')
            elif new_status=='Closed':
                self._require_permission(con,roles,'REFERRAL_CLOSE')
            else:
                self._require_permission(con,roles,'REFERRAL_REVIEW')
            require(self._can_manage(con,referral_id,actor_id,roles,at, allow_unassigned_intake=from_status in ('Received','Under Review','Awaiting Information','Ready for Assignment')),
                    'Actor is outside referral scope')
            owner=self._owner(con, referral_id)
            if new_status == 'Ready for Assignment':
                active_needs = con.execute(
                    "SELECT 1 FROM referral_needs WHERE referral_id=? AND is_active=1 LIMIT 1",
                    (referral_id,)).fetchone()
                require(active_needs is not None,
                        'Document at least one referral need before Ready for Assignment')
                latest_assessment = con.execute(
                    """SELECT confirmed_priority FROM priority_assessments
                       WHERE referral_id=? ORDER BY assessment_id DESC LIMIT 1""",
                    (referral_id,)).fetchone()
                require(latest_assessment is not None and
                        latest_assessment['confirmed_priority'] is not None and
                        latest_assessment['confirmed_priority'] == referral['current_priority'],
                        'Confirm a current priority assessment before Ready for Assignment')
                active_need_ids = {row[0] for row in con.execute(
                    "SELECT need_id FROM referral_needs WHERE referral_id=? AND is_active=1",
                    (referral_id,))}
                confirmed_need_ids = {row[0] for row in con.execute(
                    """SELECT pan.need_id FROM priority_assessment_needs pan
                       JOIN priority_assessments pa ON pa.assessment_id=pan.assessment_id
                       WHERE pa.referral_id=? AND pa.assessment_id=(
                           SELECT MAX(assessment_id) FROM priority_assessments
                           WHERE referral_id=?)""",
                    (referral_id, referral_id))}
                require(confirmed_need_ids == active_need_ids,
                        'Referral needs changed; request and confirm a new priority assessment')
            if new_status=='Assigned':
                require(owner is not None, 'An approved active assignment is required')
            if new_status=='Closed':
                require(closure_outcome is not None and closure_reason and closure_reason.strip(),
                        'Closure requires outcome and documented reason')
                if from_status not in ('Assigned','In Progress'):
                    require(closure_outcome in ADMIN_CLOSE_OUTCOMES,
                           'Before assignment, only administrative closure outcomes are permitted')
                if closure_outcome=='UNREACHABLE':
                    count=con.execute('''SELECT COUNT(*) FROM outreach_attempts
                       WHERE referral_id=? AND successful_contact=0''',(referral_id,)).fetchone()[0]
                    require(count>=3,'Unable-to-contact closure needs at least three recorded unsuccessful attempts and review')
                    # Explicit supervisor authorization for this particularly sensitive closure reason.
                    require('SUP' in roles, 'Supervisor review required for unreachable closure')
                if owner:
                    # A release closes the prior ownership interval, even if closure occurred instantly.
                    require(at>owner['assigned_at_utc'], 'Closure must occur after active assignment begins')
                    release=at
                    con.execute('''UPDATE staff_assignments SET unassigned_at_utc=?,release_reason=?
                       WHERE assignment_id=?''',(release,'Referral closed',owner['assignment_id']))
                con.execute('''UPDATE referrals SET current_status='Closed',closure_outcome_code=?,
                   closure_reason=?,closed_at_utc=?,updated_at_utc=? WHERE referral_id=?''',
                   (closure_outcome,closure_reason,at,at,referral_id))
            else:
                require(closure_outcome is None and closure_reason is None,'Closure details only valid when closing')
                if from_status=='Closed':
                    con.execute('''UPDATE referrals SET current_status=?,closure_outcome_code=NULL,
                      closure_reason=NULL,closed_at_utc=NULL,updated_at_utc=? WHERE referral_id=?''',
                      (new_status,at,referral_id))
                else:
                    con.execute('UPDATE referrals SET current_status=?,updated_at_utc=? WHERE referral_id=?',
                                (new_status,at,referral_id))
                if from_status=='Assigned' and new_status in ('Ready for Assignment','Under Review') and owner:
                    require(at>owner['assigned_at_utc'],'Release must follow assignment')
                    con.execute('''UPDATE staff_assignments SET unassigned_at_utc=?,release_reason=?
                       WHERE assignment_id=?''',(at,'Returned for reassessment',owner['assignment_id']))
            con.execute('''INSERT INTO referral_status_history
                (referral_id,from_status,to_status,changed_at_utc,actor_staff_id,reason,workflow_version)
                VALUES(?,?,?,?,?,?,?)''',(referral_id,from_status,new_status,at,actor_id,reason,WORKFLOW_VERSION))
            self._event(con,'STATUS_CHANGED','referrals',referral_id,actor_id,
                {'status':from_status},{'status':new_status,'closure_outcome':closure_outcome},reason,at)
            return new_status

    def assign(self, referral_id, *, actor_id, coordinator_id, reason, at_utc=None):
        at=utc_text(at_utc)
        require(reason and reason.strip(),'Assignment reason required')
        with self.transaction() as con:
            roles=self._actor(con,actor_id,at)
            self._require_permission(con,roles,'ASSIGN_APPROVE')
            require('SUP' in roles,'Team Supervisor must approve assignments')
            referral=self._referral(con,referral_id)
            require(referral['current_status'] in ('Ready for Assignment','Assigned','In Progress'),
                    'Referral must be ready, assigned, or in progress')
            self._chronology(con,referral,at)
            target_roles=self._actor(con,coordinator_id,at)
            require('CNC' in target_roles,'Assignee must be a Care Navigation Coordinator')
            target_team=self._membership(con,coordinator_id,at)
            require(target_team and target_team['supervisor_staff_id']==actor_id,
                    'Coordinator is outside supervisor team')
            staff=con.execute('SELECT available_for_assignment FROM staff WHERE staff_id=?',(coordinator_id,)).fetchone()
            require(staff['available_for_assignment']==1,'Coordinator is unavailable')
            owner=self._owner(con,referral_id)
            if owner:
                require(owner['staff_id']!=coordinator_id,'Coordinator already owns referral')
                owner_team=self._membership(con,owner['staff_id'],at)
                require(owner_team and owner_team['supervisor_staff_id']==actor_id,
                        'Existing owner is outside supervisor team')
                require(at>owner['assigned_at_utc'],'Reassignment must follow original assignment')
                con.execute('''UPDATE staff_assignments SET unassigned_at_utc=?, release_reason=?
                     WHERE assignment_id=?''',(at,'Reassigned by supervisor: '+reason,owner['assignment_id']))
            con.execute('''INSERT INTO staff_assignments
             (referral_id,staff_id,assigned_at_utc,approved_by_staff_id,assignment_reason)
             VALUES(?,?,?,?,?)''',(referral_id,coordinator_id,at,actor_id,reason))
            if referral['current_status']=='Ready for Assignment':
                con.execute("UPDATE referrals SET current_status='Assigned',updated_at_utc=? WHERE referral_id=?",(at,referral_id))
                con.execute('''INSERT INTO referral_status_history
                 (referral_id,from_status,to_status,changed_at_utc,actor_staff_id,reason,workflow_version)
                 VALUES(?,'Ready for Assignment','Assigned',?,?,?,?)''',(referral_id,at,actor_id,'Supervisor-approved assignment: '+reason,WORKFLOW_VERSION))
            else:
                con.execute('UPDATE referrals SET updated_at_utc=? WHERE referral_id=?',(at,referral_id))
            self._event(con,'ASSIGNMENT_CHANGED','staff_assignments',referral_id,actor_id,
                        {'staff_id':owner['staff_id']} if owner else None,
                        {'staff_id':coordinator_id},reason,at)
            return coordinator_id

    def record_outreach(self, referral_id, *, actor_id, channel, result,
                        qualifying=True, successful_contact=False, notes='', at_utc=None, review_reason=None):
        at=utc_text(at_utc)
        with self.transaction() as con:
            roles=self._actor(con,actor_id,at)
            self._require_permission(con,roles,'REFERRAL_EDIT_OWN')
            referral=self._referral(con,referral_id)
            require(referral['current_status'] in ('Assigned','In Progress','Awaiting Information'),
                    'Outreach not permitted in this status')
            require(self._owner(con,referral_id) is not None and self._owner(con,referral_id)['staff_id']==actor_id,
                    'Only the current case owner can record outreach')
            require(at >= referral['received_at_utc'], 'Outreach predates referral')
            owner=self._owner(con,referral_id)
            require(at >= owner['assigned_at_utc'], 'Outreach predates current ownership')
            require(at >= referral['updated_at_utc'], 'Outreach cannot be recorded before latest referral update')
            require(channel in ('Phone','SMS','Email','Portal','In Person','Other'),'Unsupported channel')
            require(result in ('Reached','No Answer','Voicemail','Undeliverable','Declined','Other'),'Unsupported result')
            # Result and conversation flag must agree. 'Declined' may represent
            # either a conversation or a refusal without a full conversation;
            # reviewers distinguish these by the documented outcome.
            require(isinstance(successful_contact, bool), 'Successful contact must be a boolean')
            require(result != 'Reached' or successful_contact,
                    'Reached must be recorded as successful client contact')
            require(result not in ('No Answer', 'Voicemail', 'Undeliverable') or not successful_contact,
                    'Unsuccessful result cannot be recorded as successful client contact')
            require(not successful_contact or result in ('Reached', 'Declined', 'Other'),
                    'Contact result inconsistent with successful conversation')
            validation = classify_contact_notes(result, notes)
            require(validation != 'block',
                    'Outreach notes explicitly contradict the selected contact result')
            require(validation != 'review' or bool(review_reason and str(review_reason).strip()),
                    'Mixed-contact notes require a documented review reason')
            con.execute('''INSERT INTO outreach_attempts
              (referral_id,staff_id,attempted_at_utc,channel,result,is_qualifying,successful_contact,notes)
              VALUES(?,?,?,?,?,?,?,?)''',(referral_id,actor_id,at,channel,result,int(qualifying),int(successful_contact),notes))
            oid=con.execute('SELECT last_insert_rowid()').fetchone()[0]
            self._event(con,'OUTREACH_RECORDED','outreach_attempts',oid,actor_id,None,
                        {'referral_id':referral_id,'result':result,'qualifying':qualifying,'successful_contact':successful_contact},
                        ('Mixed-contact review: ' + str(review_reason).strip() + ' | ' + (notes or 'Outreach recorded'))
                        if validation == 'review' else (notes or 'Outreach recorded'), at)
            return oid
