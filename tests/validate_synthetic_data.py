"""Integrity, chronology, and semantic validation of the Phase 2.2 simulation."""
import json
import sqlite3
from pathlib import Path
from datetime import datetime

ROOT=Path(__file__).resolve().parents[1]
DB=ROOT/'database'/'northstar_care_hub.sqlite'
c=sqlite3.connect(DB)
c.execute('PRAGMA foreign_keys=ON')
assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
assert not c.execute('PRAGMA foreign_key_check').fetchall()

def val(sql): return c.execute(sql).fetchone()[0]
def expect_zero(name,sql):
    n=val(sql)
    assert n==0,f'{name}: {n} offending records'
    print('PASS',name)

assert val('SELECT COUNT(*) FROM referrals')==3000
assert val('SELECT COUNT(*) FROM service_locations')==6
assert val('SELECT COUNT(*) FROM staff')==30
assert val('SELECT COUNT(*) FROM referral_needs')>3000
assert val('SELECT COUNT(*) FROM priority_assessments')>3000
assert val('SELECT COUNT(*) FROM escalations')>0
assert val('SELECT COUNT(*) FROM outreach_attempts')>0
print('PASS expected population and historical tables')
expect_zero('needs bound to actual referrals', '''SELECT COUNT(*) FROM referral_needs n LEFT JOIN referrals r USING (referral_id) WHERE r.referral_id IS NULL''')
expect_zero('status history permitted transitions', '''SELECT COUNT(*) FROM referral_status_history h
LEFT JOIN status_transitions t ON h.from_status=t.from_status AND h.to_status=t.to_status
WHERE h.from_status IS NOT NULL AND t.from_status IS NULL''')
expect_zero('current status matches last status event', '''SELECT COUNT(*) FROM referrals r WHERE current_status !=
(SELECT to_status FROM referral_status_history h WHERE h.referral_id=r.referral_id ORDER BY h.changed_at_utc DESC,h.status_event_id DESC LIMIT 1)''')
expect_zero('only one active owner', '''SELECT COUNT(*) FROM (SELECT referral_id FROM staff_assignments WHERE unassigned_at_utc IS NULL GROUP BY referral_id HAVING COUNT(*)>1)''')
expect_zero('closed cases have no active owner', '''SELECT COUNT(*) FROM referrals r JOIN staff_assignments a USING (referral_id) WHERE r.current_status='Closed' AND a.unassigned_at_utc IS NULL''')
expect_zero('no outreach after closure', '''SELECT COUNT(*) FROM outreach_attempts o JOIN referrals r USING (referral_id) WHERE r.closed_at_utc IS NOT NULL AND o.attempted_at_utc>r.closed_at_utc''')
expect_zero('no early outreach before receipt', '''SELECT COUNT(*) FROM outreach_attempts o JOIN referrals r USING (referral_id) WHERE o.attempted_at_utc<r.received_at_utc''')
expect_zero('no history before referral receipt', '''SELECT COUNT(*) FROM referral_status_history h JOIN referrals r USING (referral_id) WHERE h.changed_at_utc<r.received_at_utc''')
expect_zero('no mismatched need on referral-resource link', '''SELECT COUNT(*) FROM referral_resources rr JOIN referral_needs n USING (need_id) WHERE rr.referral_id<>n.referral_id''')
expect_zero('no mismatched resource category', '''SELECT COUNT(*) FROM referral_resources rr JOIN referral_needs n USING (need_id) JOIN service_resources sr USING (resource_id) WHERE n.category_code<>sr.category_code''')
expect_zero('no mismatched priority-assessment need', '''SELECT COUNT(*) FROM priority_assessment_needs pan JOIN priority_assessments p USING (assessment_id) JOIN referral_needs n USING (need_id) WHERE p.referral_id<>n.referral_id''')
expect_zero('current priority matches most recent assessment', '''SELECT COUNT(*) FROM referrals r WHERE r.current_priority<>(SELECT confirmed_priority FROM priority_assessments p WHERE p.referral_id=r.referral_id ORDER BY p.assessed_at_utc DESC,p.assessment_id DESC LIMIT 1)''')
expect_zero('SLA first outreach belongs to same referral', '''SELECT COUNT(*) FROM referral_sla_obligations s JOIN outreach_attempts o ON s.met_by_outreach_id=o.outreach_id WHERE s.referral_id<>o.referral_id''')
expect_zero('SLA completed attempt is qualifying', '''SELECT COUNT(*) FROM referral_sla_obligations s JOIN outreach_attempts o ON s.met_by_outreach_id=o.outreach_id WHERE o.is_qualifying<>1 OR o.attempted_at_utc>s.due_at_utc''')
expect_zero('SLA Met references outreach', '''SELECT COUNT(*) FROM referral_sla_obligations WHERE final_result='Met' AND met_by_outreach_id IS NULL''')
expect_zero('SLA timestamps valid', '''SELECT COUNT(*) FROM referral_sla_obligations WHERE starts_at_utc>=due_at_utc''')
expect_zero('no dates after the simulation as-of timestamp', '''SELECT COUNT(*) FROM outreach_attempts WHERE attempted_at_utc>'2026-11-15T23:59:00Z' ''')
expect_zero('esc status consistent with final event', '''SELECT COUNT(*) FROM escalations e WHERE current_status<>(SELECT to_status FROM escalation_events h WHERE h.escalation_id=e.escalation_id ORDER BY h.occurred_at_utc DESC,h.escalation_event_id DESC LIMIT 1)''')
expect_zero('closed escalation can have open referral, not forced closed by escalation closure', '''SELECT COUNT(*) FROM escalations e WHERE e.current_status='Closed' AND (e.closed_at_utc IS NULL OR e.closure_disposition IS NULL)''')
expect_zero('unreachable outcome requires 3 attempts', '''SELECT COUNT(*) FROM referrals r WHERE r.closure_outcome_code='UNREACHABLE' AND (SELECT COUNT(*) FROM outreach_attempts o WHERE o.referral_id=r.referral_id)<3''')
expect_zero('team memberships reference supervisors with SUP role', '''SELECT COUNT(*) FROM team_memberships tm WHERE tm.supervisor_staff_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM staff_role_assignments ra WHERE ra.staff_id=tm.supervisor_staff_id AND ra.role_code='SUP')''')
expect_zero('no multiple active staff team memberships', '''SELECT COUNT(*) FROM (SELECT staff_id FROM team_memberships WHERE effective_to_utc IS NULL GROUP BY staff_id HAVING COUNT(*)>1)''')
assert val("SELECT COUNT(*) FROM escalations e JOIN referrals r USING (referral_id) WHERE e.current_status='Closed' AND r.current_status<>'Closed'")>0
print('PASS escalation closure independent of referral closure')
print('PASS SQLite integrity + foreign keys')
print('ALL PHASE 2.2 VALIDATION CHECKS PASSED')
