"""Phase 3.4: transparent simulated outreach SLAs and supervisor escalations.

Only synthetic data. Caller-supplied actor IDs are NOT authentication. No real alerts.
"""
from __future__ import annotations
import json
import sqlite3
from datetime import datetime, date, time, timedelta, timezone
from zoneinfo import ZoneInfo
from .referral_engine import ReferralEngine, WorkflowError, require, utc_text

SLA_RULE_VERSION = 'SLA-1.0'
ESCALATION_STATES = ('Open','Under Review','Action Taken','Closed')


def parse_utc(s):
    return datetime.strptime(utc_text(s), '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)


def fmt_utc(d):
    return d.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


class SLAMonitor:
    def __init__(self, db_path):
        self.db_path=str(db_path)
        self.workflow=ReferralEngine(db_path)

    @staticmethod
    def _policy(con, priority, at):
        r=con.execute('''SELECT * FROM sla_policies WHERE priority=? AND effective_from_utc<=?
          AND (effective_to_utc IS NULL OR effective_to_utc>?) ORDER BY effective_from_utc DESC LIMIT 1''',(priority,at,at)).fetchone()
        require(r is not None, 'No effective SLA policy for priority')
        return r

    @staticmethod
    def _calendar_day(con, calendar_id, local_date):
        day=local_date.isoformat()
        ex=con.execute('SELECT * FROM calendar_exceptions WHERE calendar_id=? AND exception_date=?',(calendar_id,day)).fetchone()
        if ex:
            if not ex['is_open']: return None
            return (ex['opens_local'],ex['closes_local'])
        week=con.execute('SELECT * FROM calendar_hours WHERE calendar_id=? AND weekday_iso=?',(calendar_id,local_date.isoweekday())).fetchone()
        if week is None or not week['is_open']: return None
        return week['opens_local'],week['closes_local']

    @classmethod
    def due_time(cls, con, policy, start_utc):
        start=parse_utc(start_utc)
        if policy['target_unit']=='CLOCK_HOURS':
            return fmt_utc(start+timedelta(hours=policy['target_value']))
        require(policy['target_unit']=='BUSINESS_DAYS', 'Unsupported target unit')
        cal=con.execute('SELECT * FROM operating_calendars WHERE calendar_id=?',(policy['calendar_id'],)).fetchone()
        require(cal is not None, 'Calendar missing')
        zone=ZoneInfo(cal['iana_time_zone'])
        local=start.astimezone(zone)
        day=local.date()
        hours=cls._calendar_day(con,policy['calendar_id'],day)
        if hours is None or local.time().replace(tzinfo=None)>=time.fromisoformat(hours[1]):
            day+=timedelta(days=1)
        # Starting before opening counts as day zero on the same valid date.
        iterations=0
        while cls._calendar_day(con,policy['calendar_id'],day) is None:
            day+=timedelta(days=1);iterations+=1
            require(iterations<370,'No available dates on operating calendar')
        for _ in range(policy['target_value']):
            day+=timedelta(days=1)
            while cls._calendar_day(con,policy['calendar_id'],day) is None:
                day+=timedelta(days=1);iterations+=1
                require(iterations<370,'No available dates on operating calendar')
        ending=cls._calendar_day(con,policy['calendar_id'],day)[1]
        return fmt_utc(datetime.combine(day,time.fromisoformat(ending),tzinfo=zone))

    @staticmethod
    def _latest(con, rid):
        return con.execute('''SELECT o.* FROM referral_sla_obligations o WHERE o.referral_id=?
           AND NOT EXISTS (SELECT 1 FROM referral_sla_obligations n WHERE n.supersedes_obligation_id=o.obligation_id)
           ORDER BY o.obligation_id DESC LIMIT 1''',(rid,)).fetchone()

    def create_obligation(self, rid, *, actor_id, assessment_id=None, at_utc=None, supersede=False):
        at=utc_text(at_utc)
        with self.workflow.transaction() as con:
            roles=self.workflow._actor(con,actor_id,at)
            require('SUP' in roles or 'CNC' in roles, 'Coordinator or supervisor required')
            ref=self.workflow._referral(con,rid)
            require(ref['current_status']!='Closed','Cannot create obligation for a closed referral')
            require(ref['current_priority'] in ('Critical','High','Standard','Routine'),'Confirmed priority required')
            if not self.workflow._can_manage(con,rid,actor_id,roles,at,allow_unassigned_intake=True):
                raise WorkflowError('Referral outside actor scope')
            prev=self._latest(con,rid)
            require(prev is None or supersede, 'Active SLA obligation exists; use supersede explicitly')
            if supersede:
                require(prev is not None,'No existing obligation to supersede')
                require(prev['final_result'] is None,'Cannot supersede finalized obligation')
                require('SUP' in roles, 'Supervisor required for obligation supersession')
                require(at>=prev['starts_at_utc'], 'Cannot supersede before previous obligation')
            if assessment_id is not None:
                row=con.execute('SELECT * FROM priority_assessments WHERE assessment_id=? AND referral_id=? AND confirmed_priority=?',(assessment_id,rid,ref['current_priority'])).fetchone()
                require(row is not None and row['confirmed_by_staff_id'] is not None,'Assessment must be confirmed and belong to referral')
            start=at if supersede else ref['received_at_utc']
            policy=self._policy(con,ref['current_priority'],start)
            due=self.due_time(con,policy,start)
            cur=con.execute('''INSERT INTO referral_sla_obligations(referral_id,sla_policy_id,assessment_id,supersedes_obligation_id,
                   starts_at_utc,due_at_utc,created_at_utc) VALUES(?,?,?,?,?,?,?)''',
                   (rid,policy['sla_policy_id'],assessment_id,prev['obligation_id'] if supersede else None,start,due,at))
            oid=cur.lastrowid
            if supersede:
                con.execute('INSERT INTO sla_events(obligation_id,event_type,occurred_at_utc,actor_staff_id,detail) VALUES(?,?,?,?,?)',
                    (prev['obligation_id'],'Superseded',at,actor_id,f'Superseded by obligation {oid}; original deadline preserved'))
            con.execute('INSERT INTO sla_events(obligation_id,event_type,occurred_at_utc,actor_staff_id,detail) VALUES(?,?,?,?,?)',
                        (oid,'Recalculated' if supersede else 'Created',at,actor_id,'Initial SLA or priority reassessment'))
            self.workflow._event(con,'SLA_OBLIGATION_CREATED','referral_sla_obligations',oid,actor_id,None,
                 {'referral_id':rid,'due_at_utc':due,'policy_id':policy['sla_policy_id']},'SLA tracking',at)
            return oid,due

    @staticmethod
    def status(con, obligation_id, as_of_utc):
        at=utc_text(as_of_utc)
        row=con.execute('''SELECT o.*,p.approaching_fraction FROM referral_sla_obligations o
            JOIN sla_policies p ON p.sla_policy_id=o.sla_policy_id WHERE o.obligation_id=?''',(obligation_id,)).fetchone()
        require(row is not None,'Obligation not found')
        if row['final_result']:
            return row['final_result']
        if con.execute('SELECT 1 FROM referral_sla_obligations WHERE supersedes_obligation_id=?',(obligation_id,)).fetchone():
            return 'Superseded'
        if at>row['due_at_utc']: return 'Overdue'
        total=(parse_utc(row['due_at_utc'])-parse_utc(row['starts_at_utc'])).total_seconds()
        remaining=(parse_utc(row['due_at_utc'])-parse_utc(at)).total_seconds()
        return 'Approaching Deadline' if remaining <= total*row['approaching_fraction'] else 'On Track'

    def reconcile_outreach(self, obligation_id, *, actor_id, at_utc):
        at=utc_text(at_utc)
        with self.workflow.transaction() as con:
            roles=self.workflow._actor(con,actor_id,at)
            row=con.execute('SELECT * FROM referral_sla_obligations WHERE obligation_id=?',(obligation_id,)).fetchone()
            require(row is not None,'Obligation not found')
            require(self.workflow._can_manage(con,row['referral_id'],actor_id,roles,at,True),'Referral outside actor scope')
            require(row['final_result'] is None,'Obligation already finalized')
            require(not con.execute('SELECT 1 FROM referral_sla_obligations WHERE supersedes_obligation_id=?',(obligation_id,)).fetchone(), 'Superseded obligation')
            # Qualifying outreach must occur after obligation start, and never after the monitoring timestamp.
            outreach=con.execute('''SELECT * FROM outreach_attempts WHERE referral_id=? AND is_qualifying=1
                AND attempted_at_utc>=? AND attempted_at_utc<=? ORDER BY attempted_at_utc,outreach_id LIMIT 1''',
                (row['referral_id'],row['starts_at_utc'],at)).fetchone()
            require(outreach is not None,'No qualifying outreach recorded by assessment time')
            result='Met' if outreach['attempted_at_utc']<=row['due_at_utc'] else 'Missed'
            con.execute('''UPDATE referral_sla_obligations SET met_by_outreach_id=?,resolved_at_utc=?,final_result=?
               WHERE obligation_id=?''',(outreach['outreach_id'],at,result,obligation_id))
            con.execute('INSERT INTO sla_events(obligation_id,event_type,occurred_at_utc,actor_staff_id,detail) VALUES(?,?,?,?,?)',
                        (obligation_id,'Completed' if result=='Met' else 'Breached',at,actor_id,
                         f'{result}: qualifying attempt {outreach["outreach_id"]}; successful contact={bool(outreach["successful_contact"])}'))
            return result

    def monitor(self, *, as_of_utc, limit=100):
        at=utc_text(as_of_utc)
        con=sqlite3.connect(self.db_path);con.row_factory=sqlite3.Row
        try:
            rows=con.execute('''SELECT o.obligation_id,o.referral_id,o.due_at_utc,o.final_result,
                o.supersedes_obligation_id FROM referral_sla_obligations o WHERE NOT EXISTS
                (SELECT 1 FROM referral_sla_obligations n WHERE n.supersedes_obligation_id=o.obligation_id)
                ORDER BY o.due_at_utc LIMIT ?''',(limit,)).fetchall()
            return [dict(row)|{'monitor_status':self.status(con,row['obligation_id'],at)} for row in rows]
        finally: con.close()


class EscalationEngine:
    def __init__(self, db_path):
        self.db_path=str(db_path)
        self.workflow=ReferralEngine(db_path)

    @staticmethod
    def _role_scope(con, rid, actor_id, roles, at):
        if 'ADM' in roles: return True
        return ReferralEngine._can_manage(con,rid,actor_id,roles,at,True)

    @staticmethod
    def _reviewer_can_manage(con, rid, reviewer_id, at):
        """A supervisor must manage the referral's owner team at this time.

        Administrator reviewers have organization-wide authority. Unassigned
        referrals require an administrator until a team is established.
        """
        roles = ReferralEngine._actor(con, reviewer_id, at)
        if 'ADM' in roles:
            return True
        if 'SUP' not in roles:
            return False
        owner = ReferralEngine._owner(con, rid)
        if owner is None:
            return False  # No established owner-team relationship
        member = ReferralEngine._membership(con, owner['staff_id'], at)
        return member is not None and member['supervisor_staff_id'] == reviewer_id

    def reviewer_scope(self, escalation_id, *, at_utc):
        """Read-only diagnostic, including the expected supervisor if known."""
        at = utc_text(at_utc)
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        try:
            esc = con.execute('SELECT * FROM escalations WHERE escalation_id=?',
                              (escalation_id,)).fetchone()
            require(esc is not None, 'Escalation not found')
            own = ReferralEngine._owner(con, esc['referral_id'])
            member = ReferralEngine._membership(con, own['staff_id'], at) if own else None
            reviewer = esc['assigned_reviewer_id']
            return {
                'escalation_id': escalation_id,
                'reviewer_id': reviewer,
                'expected_supervisor_id': member['supervisor_staff_id'] if member else None,
                'owner_staff_id': own['staff_id'] if own else None,
                'valid': reviewer is not None and self._reviewer_can_manage(
                    con, esc['referral_id'], reviewer, at),
            }
        finally:
            con.close()

    def reassign_reviewer(self, escalation_id, *, actor_id, new_reviewer_id,
                          reason, at_utc):
        """Authorize and audit reviewer corrections, without altering referral status.

        Team supervisor for the referral or a program administrator may
        correct the reviewer. The replacement must independently have scope.
        """
        at = utc_text(at_utc)
        require(reason and reason.strip(), 'Reviewer reassignment reason required')
        with self.workflow.transaction() as con:
            roles = self.workflow._actor(con, actor_id, at)
            self.workflow._require_permission(con, roles, 'ESCALATE_CLOSE')
            esc = con.execute('SELECT * FROM escalations WHERE escalation_id=?',
                              (escalation_id,)).fetchone()
            require(esc is not None, 'Escalation not found')
            require(esc['current_status'] != 'Closed', 'Closed escalation cannot be reassigned')
            require(self._role_scope(con, esc['referral_id'], actor_id, roles, at),
                    'Escalation outside actor scope')
            require(self._reviewer_can_manage(con, esc['referral_id'], new_reviewer_id, at),
                    'Replacement reviewer outside referral scope')
            require(esc['assigned_reviewer_id'] != new_reviewer_id,
                    'Replacement reviewer is already assigned')
            require(at >= esc['opened_at_utc'], 'Reviewer change predates escalation')
            last = con.execute('SELECT MAX(occurred_at_utc) FROM escalation_events WHERE escalation_id=?',
                               (escalation_id,)).fetchone()[0]
            require(last is None or at >= last, 'Reviewer change predates escalation history')
            before = {'reviewer_id': esc['assigned_reviewer_id']}
            after = {'reviewer_id': new_reviewer_id}
            con.execute('UPDATE escalations SET assigned_reviewer_id=? WHERE escalation_id=?',
                        (new_reviewer_id, escalation_id))
            con.execute('''INSERT INTO escalation_events (escalation_id,from_status,to_status,occurred_at_utc,actor_staff_id,action_taken)
                VALUES(?,?,?,?,?,?)''', (escalation_id,esc['current_status'],esc['current_status'],
                at,actor_id,f'Reviewer reassigned {before["reviewer_id"]} -> {new_reviewer_id}: {reason}'))
            self.workflow._event(con, 'ESCALATION_REVIEWER_REASSIGNED', 'escalations',
                escalation_id, actor_id, before, after, reason, at)
            return new_reviewer_id

    def open(self, rid, *, actor_id, code, severity, reason, at_utc, reviewer_id=None):
        at=utc_text(at_utc)
        require(reason and reason.strip(),'Escalation reason required')
        require(code in {f'ESC-0{i}' for i in range(1,7)},'Invalid escalation code')
        require(severity in ('Critical','High','Standard','Routine'),'Invalid severity')
        with self.workflow.transaction() as con:
            roles=self.workflow._actor(con,actor_id,at)
            self.workflow._require_permission(con,roles,'ESCALATE_OPEN')
            ref=self.workflow._referral(con,rid)
            require(at>=ref['received_at_utc'],'Escalation predates referral')
            require(self._role_scope(con,rid,actor_id,roles,at),'Referral outside actor scope')
            existing=con.execute('''SELECT escalation_id FROM escalations WHERE referral_id=?
                AND escalation_code=? AND current_status<>'Closed' LIMIT 1''',(rid,code)).fetchone()
            require(existing is None, 'Duplicate open escalation of this type')
            if reviewer_id is not None:
                reviewer_roles=self.workflow._actor(con,reviewer_id,at)
                require('SUP' in reviewer_roles or 'ADM' in reviewer_roles,'Reviewer must be a supervisor or administrator')
                require(self._reviewer_can_manage(con,rid,reviewer_id,at), 'Reviewer outside referral scope')
            cur=con.execute('''INSERT INTO escalations(referral_id,escalation_code,severity,current_status,opened_at_utc,
              opened_by_staff_id,assigned_reviewer_id,reason) VALUES(?,?,?,'Open',?,?,?,?)''',
              (rid,code,severity,at,actor_id,reviewer_id,reason))
            eid=cur.lastrowid
            con.execute('''INSERT INTO escalation_events(escalation_id,from_status,to_status,occurred_at_utc,actor_staff_id,action_taken)
                  VALUES(?,NULL,'Open',?,?,?)''',(eid,at,actor_id,reason))
            self.workflow._event(con,'ESCALATION_OPENED','escalations',eid,actor_id,None,
                {'code':code,'status':'Open','referral_id':rid},reason,at)
            return eid

    def transition(self, escalation_id, *, actor_id, to_status, action_taken, at_utc, closure_disposition=None):
        at=utc_text(at_utc)
        require(action_taken and action_taken.strip(),'Documented action required')
        with self.workflow.transaction() as con:
            roles=self.workflow._actor(con,actor_id,at)
            self.workflow._require_permission(con,roles,'ESCALATE_CLOSE')
            esc=con.execute('SELECT * FROM escalations WHERE escalation_id=?',(escalation_id,)).fetchone()
            require(esc is not None,'Escalation not found')
            require(self._role_scope(con,esc['referral_id'],actor_id,roles,at),'Escalation outside actor scope')
            require('ADM' in roles or esc['assigned_reviewer_id'] in (None, actor_id),
                    'Escalation assigned to another reviewer; request authorized reassignment')
            allowed={'Open':'Under Review','Under Review':'Action Taken','Action Taken':'Closed'}
            require(allowed.get(esc['current_status'])==to_status,'Invalid escalation state transition')
            require(at>=esc['opened_at_utc'],'Action predates escalation')
            last=con.execute('SELECT MAX(occurred_at_utc) FROM escalation_events WHERE escalation_id=?',(escalation_id,)).fetchone()[0]
            require(not last or at>=last,'Action predates escalation event history')
            if to_status=='Closed':
                require(closure_disposition and closure_disposition.strip(),'Closure disposition required')
                con.execute('''UPDATE escalations SET current_status=?,closure_disposition=?,closed_at_utc=?,closed_by_staff_id=?
                    WHERE escalation_id=?''',(to_status,closure_disposition,at,actor_id,escalation_id))
            else:
                require(closure_disposition is None,'Closure disposition only on closure')
                con.execute('UPDATE escalations SET current_status=? WHERE escalation_id=?',(to_status,escalation_id))
            con.execute('''INSERT INTO escalation_events(escalation_id,from_status,to_status,occurred_at_utc,actor_staff_id,action_taken)
                VALUES(?,?,?,?,?,?)''',(escalation_id,esc['current_status'],to_status,at,actor_id,action_taken))
            self.workflow._event(con,'ESCALATION_TRANSITION','escalations',escalation_id,actor_id,
                 {'status':esc['current_status']},{'status':to_status},action_taken,at)
            # Closing an escalation never changes referrals.current_status.
            return to_status

    def evaluate_triggers(self, rid, *, as_of_utc):
        """Read-only advisories: callers decide whether to open escalation."""
        at=utc_text(as_of_utc)
        con=sqlite3.connect(self.db_path);con.row_factory=sqlite3.Row
        try:
            ref=con.execute('SELECT * FROM referrals WHERE referral_id=?',(rid,)).fetchone()
            require(ref is not None,'Referral not found')
            flags=[]
            needs=con.execute('SELECT 1 FROM referral_needs WHERE referral_id=? AND is_active=1 AND safety_flag=1',(rid,)).fetchone()
            if needs: flags.append('ESC-01')
            sla=SLAMonitor._latest(con,rid)
            if sla and sla['final_result'] is None and at>sla['due_at_utc']:
                # Outreach already recorded on-time should not trigger an overdue warning.
                timely=con.execute('''SELECT 1 FROM outreach_attempts WHERE referral_id=? AND is_qualifying=1
                   AND attempted_at_utc BETWEEN ? AND ? LIMIT 1''',(rid,sla['starts_at_utc'],sla['due_at_utc'])).fetchone()
                if timely is None: flags.append('ESC-02')
            attempts=con.execute('''SELECT attempted_at_utc FROM outreach_attempts WHERE referral_id=? AND successful_contact=0
                AND attempted_at_utc<=? ORDER BY attempted_at_utc''',(rid,at)).fetchall()
            if len(attempts)>=3:
                calendar=con.execute('SELECT * FROM operating_calendars WHERE calendar_id=1').fetchone()
                zone=ZoneInfo(calendar['iana_time_zone'])
                # Use LOCAL operating dates; a late UTC timestamp may belong to the preceding local date.
                business_days={parse_utc(x['attempted_at_utc']).astimezone(zone).date() for x in attempts}
                business_days={d for d in business_days if SLAMonitor._calendar_day(con,1,d) is not None}
                if len(business_days)>=2: flags.append('ESC-03')
            return flags
        finally:con.close()
