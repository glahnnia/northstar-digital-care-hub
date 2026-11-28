"""Northstar Digital Care Hub Phase 2.1 schema validation (stdlib only)."""
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / 'database' / 'schema.sql'


def expect_integrity_error(connection, statement, params=()):
    try:
        connection.execute(statement, params)
    except sqlite3.IntegrityError:
        return
    raise AssertionError(f'Invalid operation was accepted: {statement}')


def main():
    con = sqlite3.connect(':memory:')
    con.execute('PRAGMA foreign_keys=ON')
    con.executescript(SCHEMA.read_text())
    assert con.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    assert not con.execute('PRAGMA foreign_key_check').fetchall()
    tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    assert len(tables) == 35, len(tables)
    assert con.execute('SELECT count(*) FROM status_transitions').fetchone()[0] == 17

    con.execute("INSERT INTO staff(staff_id,staff_code,display_name,capacity_units) VALUES(1,'CNC-001','Synthetic Coordinator',25)")
    con.execute("INSERT INTO staff(staff_id,staff_code,display_name,capacity_units) VALUES(2,'SUP-001','Synthetic Supervisor',25)")
    con.execute("INSERT INTO teams(team_id,team_code,team_name) VALUES(1,'TEAM-01','Team One')")
    con.execute("INSERT INTO staff_role_assignments(staff_id,role_code,effective_from_utc) VALUES(1,'CNC','2026-01-01T00:00:00Z')")
    expect_integrity_error(con,"INSERT INTO staff_role_assignments(staff_id,role_code,effective_from_utc) VALUES(1,'CNC','2026-02-01T00:00:00Z')")
    con.execute("INSERT INTO team_memberships(staff_id,team_id,supervisor_staff_id,effective_from_utc) VALUES(1,1,2,'2026-01-01T00:00:00Z')")
    expect_integrity_error(con,"INSERT INTO team_memberships(staff_id,team_id,supervisor_staff_id,effective_from_utc) VALUES(1,1,2,'2026-02-01T00:00:00Z')")
    con.execute("INSERT INTO synthetic_clients(client_id,client_code,preferred_language_code,created_at_utc) VALUES(1,'SC-001','en','2026-01-01T00:00:00Z')")
    con.execute("INSERT INTO service_locations(location_id,location_code,location_name) VALUES(1,'L-01','Northstar Test Location')")
    dept_id=con.execute("SELECT department_id FROM departments WHERE department_name='Primary Care'").fetchone()[0]
    con.execute("INSERT INTO referrals(referral_id,referral_code,client_id,department_id,location_id,received_at_utc) VALUES(1,'NS-0001',1,?,1,'2026-01-15T10:00:00Z')",(dept_id,))
    expect_integrity_error(con,"UPDATE referrals SET current_status='Closed' WHERE referral_id=1")
    expect_integrity_error(con,"UPDATE referrals SET current_status='Assigned' WHERE referral_id=1")
    con.execute("UPDATE referrals SET current_status='Under Review' WHERE referral_id=1")
    con.execute("INSERT INTO referral_needs(referral_id,category_code,reported_at_utc) VALUES(1,'FOOD','2026-01-15T10:00:00Z')")
    con.execute("INSERT INTO staff_assignments(referral_id,staff_id,assigned_at_utc,approved_by_staff_id,assignment_reason) VALUES(1,1,'2026-01-15T10:05:00Z',2,'Synthetic validation')")
    expect_integrity_error(con,"INSERT INTO staff_assignments(referral_id,staff_id,assigned_at_utc,approved_by_staff_id,assignment_reason) VALUES(1,2,'2026-01-15T10:06:00Z',2,'Duplicate active owner')")
    expect_integrity_error(con,"INSERT INTO referral_needs(referral_id,category_code,reported_at_utc) VALUES(999,'FOOD','2026-01-15T10:00:00Z')")
    con.execute("INSERT INTO priority_assessments(referral_id,assessed_at_utc,rule_version,recommended_priority,confirmed_priority,explanation,confirmed_by_staff_id) VALUES(1,'2026-01-15T10:05:00Z','1.0','Standard','Standard','Synthetic test',1)")
    expect_integrity_error(con,"UPDATE priority_assessments SET explanation='Altered' WHERE assessment_id=1")
    con.execute("INSERT INTO audit_events(actor_staff_id,action_type,object_table,object_id) VALUES(1,'CREATE','referrals','1')")
    expect_integrity_error(con,"DELETE FROM audit_events WHERE audit_event_id=1")
    con.execute("UPDATE referrals SET current_status='Closed', closure_outcome_code='NEED_UNMET', closure_reason='Validated administrative closure', closed_at_utc='2026-01-16T09:00:00Z' WHERE referral_id=1")
    assert con.execute("SELECT current_status,closure_outcome_code FROM referrals WHERE referral_id=1").fetchone() == ('Closed','NEED_UNMET')
    expect_integrity_error(con,"UPDATE referrals SET current_status='In Progress',closure_outcome_code=NULL,closure_reason=NULL,closed_at_utc=NULL WHERE referral_id=1")
    con.execute("UPDATE referrals SET current_status='Under Review',closure_outcome_code=NULL,closure_reason=NULL,closed_at_utc=NULL WHERE referral_id=1")
    assert not con.execute('PRAGMA foreign_key_check').fetchall()
    print(f'PASS: {len(tables)} tables, 17 allowed transitions; reference data, FK checks, invalid transitions, closure, append-only history, and active ownership guards')
    con.close()


if __name__ == '__main__':
    main()
