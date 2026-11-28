-- NORTHSTAR HEALTH SYSTEM | DIGITAL CARE HUB
-- Phase 2.1: Relational schema v1.0 | SQLite 3.37+
-- Data classification: synthetic portfolio prototype only.
-- UTC timestamps are ISO 8601 text: YYYY-MM-DDTHH:MM:SSZ.
-- Controlled changes must be made by the future Python workflow engine.
PRAGMA foreign_keys = ON;

BEGIN;

CREATE TABLE schema_versions (
  version TEXT PRIMARY KEY,
  applied_at_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
  description TEXT NOT NULL
) STRICT;

CREATE TABLE service_locations (
  location_id INTEGER PRIMARY KEY,
  location_code TEXT NOT NULL UNIQUE,
  location_name TEXT NOT NULL,
  is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1))
) STRICT;

CREATE TABLE departments (
  department_id INTEGER PRIMARY KEY,
  department_name TEXT NOT NULL UNIQUE
) STRICT;

CREATE TABLE languages (
  language_code TEXT PRIMARY KEY,
  language_name TEXT NOT NULL UNIQUE
) STRICT;

CREATE TABLE teams (
  team_id INTEGER PRIMARY KEY,
  team_code TEXT NOT NULL UNIQUE,
  team_name TEXT NOT NULL,
  is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1))
) STRICT;

CREATE TABLE staff (
  staff_id INTEGER PRIMARY KEY,
  staff_code TEXT NOT NULL UNIQUE,
  display_name TEXT NOT NULL,
  is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
  available_for_assignment INTEGER NOT NULL DEFAULT 1 CHECK(available_for_assignment IN (0,1)),
  capacity_units REAL NOT NULL DEFAULT 0 CHECK(capacity_units >= 0),
  created_at_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
) STRICT;

CREATE TABLE roles (
  role_code TEXT PRIMARY KEY CHECK (role_code IN ('CNC','SUP','ADM','QRA')),
  role_name TEXT NOT NULL UNIQUE
) STRICT;

CREATE TABLE permissions (
  permission_code TEXT PRIMARY KEY,
  description TEXT NOT NULL
) STRICT;

CREATE TABLE role_permissions (
  role_code TEXT NOT NULL REFERENCES roles(role_code),
  permission_code TEXT NOT NULL REFERENCES permissions(permission_code),
  PRIMARY KEY(role_code,permission_code)
) STRICT;

CREATE TABLE staff_role_assignments (
  role_assignment_id INTEGER PRIMARY KEY,
  staff_id INTEGER NOT NULL REFERENCES staff(staff_id),
  role_code TEXT NOT NULL REFERENCES roles(role_code),
  effective_from_utc TEXT NOT NULL,
  effective_to_utc TEXT,
  granted_by_staff_id INTEGER REFERENCES staff(staff_id),
  CHECK(effective_to_utc IS NULL OR effective_to_utc > effective_from_utc)
) STRICT;
CREATE UNIQUE INDEX ux_active_staff_role ON staff_role_assignments(staff_id,role_code)
  WHERE effective_to_utc IS NULL;

CREATE TABLE team_memberships (
  membership_id INTEGER PRIMARY KEY,
  staff_id INTEGER NOT NULL REFERENCES staff(staff_id),
  team_id INTEGER NOT NULL REFERENCES teams(team_id),
  supervisor_staff_id INTEGER REFERENCES staff(staff_id),
  effective_from_utc TEXT NOT NULL,
  effective_to_utc TEXT,
  CHECK(effective_to_utc IS NULL OR effective_to_utc > effective_from_utc),
  CHECK(supervisor_staff_id IS NULL OR staff_id <> supervisor_staff_id)
) STRICT;
CREATE UNIQUE INDEX ux_active_team_membership ON team_memberships(staff_id)
  WHERE effective_to_utc IS NULL;

CREATE TABLE staff_languages (
  staff_id INTEGER NOT NULL REFERENCES staff(staff_id),
  language_code TEXT NOT NULL REFERENCES languages(language_code),
  proficiency TEXT NOT NULL DEFAULT 'Working' CHECK(proficiency IN ('Working','Fluent')),
  PRIMARY KEY(staff_id, language_code)
) STRICT;

CREATE TABLE service_categories (
  category_code TEXT PRIMARY KEY,
  category_name TEXT NOT NULL UNIQUE,
  is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1))
) STRICT;

CREATE TABLE staff_expertise (
  staff_id INTEGER NOT NULL REFERENCES staff(staff_id),
  category_code TEXT NOT NULL REFERENCES service_categories(category_code),
  PRIMARY KEY(staff_id,category_code)
) STRICT;

CREATE TABLE operating_calendars (
  calendar_id INTEGER PRIMARY KEY,
  calendar_name TEXT NOT NULL,
  iana_time_zone TEXT NOT NULL,
  effective_from_date TEXT NOT NULL,
  effective_to_date TEXT,
  CHECK(effective_to_date IS NULL OR effective_to_date >= effective_from_date)
) STRICT;

CREATE TABLE calendar_hours (
  calendar_id INTEGER NOT NULL REFERENCES operating_calendars(calendar_id),
  weekday_iso INTEGER NOT NULL CHECK(weekday_iso BETWEEN 1 AND 7),
  opens_local TEXT,
  closes_local TEXT,
  is_open INTEGER NOT NULL CHECK(is_open IN (0,1)),
  PRIMARY KEY(calendar_id,weekday_iso),
  CHECK((is_open = 0 AND opens_local IS NULL AND closes_local IS NULL) OR
        (is_open = 1 AND opens_local IS NOT NULL AND closes_local IS NOT NULL AND opens_local < closes_local))
) STRICT;

CREATE TABLE calendar_exceptions (
  exception_id INTEGER PRIMARY KEY,
  calendar_id INTEGER NOT NULL REFERENCES operating_calendars(calendar_id),
  exception_date TEXT NOT NULL,
  is_open INTEGER NOT NULL CHECK(is_open IN (0,1)),
  opens_local TEXT,
  closes_local TEXT,
  reason TEXT NOT NULL,
  UNIQUE(calendar_id,exception_date),
  CHECK((is_open = 0 AND opens_local IS NULL AND closes_local IS NULL) OR
        (is_open = 1 AND opens_local IS NOT NULL AND closes_local IS NOT NULL AND opens_local < closes_local))
) STRICT;

CREATE TABLE synthetic_clients (
  client_id INTEGER PRIMARY KEY,
  client_code TEXT NOT NULL UNIQUE,
  preferred_language_code TEXT REFERENCES languages(language_code),
  created_at_utc TEXT NOT NULL
) STRICT;

CREATE TABLE referral_outcomes (
  outcome_code TEXT PRIMARY KEY,
  outcome_name TEXT NOT NULL UNIQUE,
  is_need_met INTEGER NOT NULL CHECK(is_need_met IN (0,1))
) STRICT;

CREATE TABLE referrals (
  referral_id INTEGER PRIMARY KEY,
  referral_code TEXT NOT NULL UNIQUE,
  client_id INTEGER NOT NULL REFERENCES synthetic_clients(client_id),
  department_id INTEGER NOT NULL REFERENCES departments(department_id),
  location_id INTEGER NOT NULL REFERENCES service_locations(location_id),
  received_at_utc TEXT NOT NULL,
  current_status TEXT NOT NULL DEFAULT 'Received'
    CHECK(current_status IN ('Received','Under Review','Awaiting Information',
       'Ready for Assignment','Assigned','In Progress','Closed')),
  current_priority TEXT CHECK(current_priority IN ('Critical','High','Standard','Routine')),
  closure_outcome_code TEXT REFERENCES referral_outcomes(outcome_code),
  closure_reason TEXT,
  closed_at_utc TEXT,
  created_at_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
  updated_at_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
  CHECK((current_status='Closed' AND closure_outcome_code IS NOT NULL AND
          closure_reason IS NOT NULL AND length(trim(closure_reason))>0 AND closed_at_utc IS NOT NULL)
      OR (current_status<>'Closed' AND closure_outcome_code IS NULL AND
          closure_reason IS NULL AND closed_at_utc IS NULL)),
  CHECK(closed_at_utc IS NULL OR closed_at_utc >= received_at_utc)
) STRICT;
CREATE INDEX idx_referrals_queue ON referrals(current_status,current_priority,received_at_utc);
CREATE INDEX idx_referrals_client ON referrals(client_id,received_at_utc);
CREATE INDEX idx_referrals_source ON referrals(location_id,department_id);

CREATE TABLE referral_needs (
  need_id INTEGER PRIMARY KEY,
  referral_id INTEGER NOT NULL REFERENCES referrals(referral_id),
  category_code TEXT NOT NULL REFERENCES service_categories(category_code),
  reported_at_utc TEXT NOT NULL,
  deadline_at_utc TEXT,
  safety_flag INTEGER NOT NULL DEFAULT 0 CHECK(safety_flag IN (0,1)),
  is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
  urgency_notes TEXT,
  CHECK(deadline_at_utc IS NULL OR deadline_at_utc >= reported_at_utc)
) STRICT;
CREATE INDEX idx_needs_referral ON referral_needs(referral_id,category_code);

CREATE TABLE status_transitions (
  from_status TEXT NOT NULL,
  to_status TEXT NOT NULL,
  supervisor_only INTEGER NOT NULL DEFAULT 0 CHECK(supervisor_only IN (0,1)),
  transition_note TEXT,
  PRIMARY KEY(from_status,to_status)
) STRICT;

CREATE TABLE referral_status_history (
  status_event_id INTEGER PRIMARY KEY,
  referral_id INTEGER NOT NULL REFERENCES referrals(referral_id),
  from_status TEXT,
  to_status TEXT NOT NULL,
  changed_at_utc TEXT NOT NULL,
  actor_staff_id INTEGER NOT NULL REFERENCES staff(staff_id),
  reason TEXT NOT NULL,
  workflow_version TEXT NOT NULL,
  CHECK(from_status IS NULL OR from_status <> to_status)
) STRICT;
CREATE INDEX idx_status_history_referral ON referral_status_history(referral_id,changed_at_utc);

CREATE TABLE staff_assignments (
  assignment_id INTEGER PRIMARY KEY,
  referral_id INTEGER NOT NULL REFERENCES referrals(referral_id),
  staff_id INTEGER NOT NULL REFERENCES staff(staff_id),
  assigned_at_utc TEXT NOT NULL,
  unassigned_at_utc TEXT,
  approved_by_staff_id INTEGER NOT NULL REFERENCES staff(staff_id),
  assignment_reason TEXT NOT NULL,
  release_reason TEXT,
  CHECK(unassigned_at_utc IS NULL OR unassigned_at_utc > assigned_at_utc),
  CHECK((unassigned_at_utc IS NULL AND release_reason IS NULL) OR
        (unassigned_at_utc IS NOT NULL AND release_reason IS NOT NULL))
) STRICT;
CREATE UNIQUE INDEX ux_active_case_owner ON staff_assignments(referral_id)
  WHERE unassigned_at_utc IS NULL;
CREATE INDEX idx_assignments_staff ON staff_assignments(staff_id,unassigned_at_utc);

CREATE TABLE priority_assessments (
  assessment_id INTEGER PRIMARY KEY,
  referral_id INTEGER NOT NULL REFERENCES referrals(referral_id),
  assessed_at_utc TEXT NOT NULL,
  rule_version TEXT NOT NULL,
  recommended_priority TEXT CHECK(recommended_priority IN ('Critical','High','Standard','Routine')),
  confirmed_priority TEXT CHECK(confirmed_priority IN ('Critical','High','Standard','Routine')),
  needs_review INTEGER NOT NULL DEFAULT 0 CHECK(needs_review IN (0,1)),
  explanation TEXT NOT NULL,
  confirmed_by_staff_id INTEGER REFERENCES staff(staff_id),
  override_reason TEXT,
  CHECK((confirmed_priority IS NULL AND confirmed_by_staff_id IS NULL) OR
        (confirmed_priority IS NOT NULL AND confirmed_by_staff_id IS NOT NULL)),
  CHECK(recommended_priority IS NOT NULL OR needs_review=1),
  CHECK(confirmed_priority IS NULL OR recommended_priority IS NULL OR
        confirmed_priority = recommended_priority OR
        (override_reason IS NOT NULL AND length(trim(override_reason))>0))
) STRICT;
CREATE INDEX idx_priority_history_referral ON priority_assessments(referral_id,assessed_at_utc);

CREATE TABLE priority_assessment_needs (
  assessment_id INTEGER NOT NULL REFERENCES priority_assessments(assessment_id),
  need_id INTEGER NOT NULL REFERENCES referral_needs(need_id),
  rule_id TEXT NOT NULL,
  recommended_need_priority TEXT CHECK(recommended_need_priority IN ('Critical','High','Standard','Routine')),
  PRIMARY KEY(assessment_id,need_id,rule_id)
) STRICT;

CREATE TABLE outreach_attempts (
  outreach_id INTEGER PRIMARY KEY,
  referral_id INTEGER NOT NULL REFERENCES referrals(referral_id),
  staff_id INTEGER NOT NULL REFERENCES staff(staff_id),
  attempted_at_utc TEXT NOT NULL,
  channel TEXT NOT NULL CHECK(channel IN ('Phone','SMS','Email','Portal','In Person','Other')),
  result TEXT NOT NULL CHECK(result IN ('Reached','No Answer','Voicemail','Undeliverable','Declined','Other')),
  is_qualifying INTEGER NOT NULL CHECK(is_qualifying IN (0,1)),
  successful_contact INTEGER NOT NULL CHECK(successful_contact IN (0,1)),
  notes TEXT,
  CHECK(successful_contact=0 OR result IN ('Reached','Declined'))
) STRICT;
CREATE INDEX idx_outreach_referral ON outreach_attempts(referral_id,attempted_at_utc);

CREATE TABLE service_resources (
  resource_id INTEGER PRIMARY KEY,
  resource_code TEXT NOT NULL UNIQUE,
  resource_name TEXT NOT NULL,
  category_code TEXT NOT NULL REFERENCES service_categories(category_code),
  coverage_area TEXT,
  is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1))
) STRICT;

CREATE TABLE referral_resources (
  referral_resource_id INTEGER PRIMARY KEY,
  referral_id INTEGER NOT NULL REFERENCES referrals(referral_id),
  need_id INTEGER NOT NULL REFERENCES referral_needs(need_id),
  resource_id INTEGER NOT NULL REFERENCES service_resources(resource_id),
  linked_by_staff_id INTEGER NOT NULL REFERENCES staff(staff_id),
  linked_at_utc TEXT NOT NULL,
  navigation_status TEXT NOT NULL DEFAULT 'Suggested'
    CHECK(navigation_status IN ('Suggested','Contacted','Connected','Unavailable','Declined')),
  notes TEXT
) STRICT;
CREATE INDEX idx_referral_resources_referral ON referral_resources(referral_id);

CREATE TABLE sla_policies (
  sla_policy_id INTEGER PRIMARY KEY,
  policy_version TEXT NOT NULL,
  priority TEXT NOT NULL CHECK(priority IN ('Critical','High','Standard','Routine')),
  target_value INTEGER NOT NULL CHECK(target_value>0),
  target_unit TEXT NOT NULL CHECK(target_unit IN ('CLOCK_HOURS','BUSINESS_DAYS')),
  calendar_id INTEGER REFERENCES operating_calendars(calendar_id),
  effective_from_utc TEXT NOT NULL,
  effective_to_utc TEXT,
  approaching_fraction REAL NOT NULL DEFAULT 0.25 CHECK(approaching_fraction > 0 AND approaching_fraction < 1),
  UNIQUE(policy_version,priority),
  CHECK((target_unit='CLOCK_HOURS' AND calendar_id IS NULL) OR
        (target_unit='BUSINESS_DAYS' AND calendar_id IS NOT NULL)),
  CHECK(effective_to_utc IS NULL OR effective_to_utc > effective_from_utc)
) STRICT;

CREATE TABLE referral_sla_obligations (
  obligation_id INTEGER PRIMARY KEY,
  referral_id INTEGER NOT NULL REFERENCES referrals(referral_id),
  sla_policy_id INTEGER NOT NULL REFERENCES sla_policies(sla_policy_id),
  assessment_id INTEGER REFERENCES priority_assessments(assessment_id),
  supersedes_obligation_id INTEGER REFERENCES referral_sla_obligations(obligation_id),
  starts_at_utc TEXT NOT NULL,
  due_at_utc TEXT NOT NULL,
  met_by_outreach_id INTEGER REFERENCES outreach_attempts(outreach_id),
  resolved_at_utc TEXT,
  final_result TEXT CHECK(final_result IN ('Met','Missed','Not Applicable')),
  exception_reason TEXT,
  created_at_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
  CHECK(due_at_utc > starts_at_utc),
  CHECK((final_result IS NULL AND resolved_at_utc IS NULL) OR
        (final_result IS NOT NULL AND resolved_at_utc IS NOT NULL)),
  CHECK(final_result IS NULL OR final_result <> 'Not Applicable' OR
        (exception_reason IS NOT NULL AND length(trim(exception_reason))>0)),
  CHECK(final_result <> 'Met' OR met_by_outreach_id IS NOT NULL)
) STRICT;
CREATE INDEX idx_sla_due ON referral_sla_obligations(due_at_utc,final_result);
CREATE INDEX idx_sla_referral ON referral_sla_obligations(referral_id);

CREATE TABLE sla_events (
  sla_event_id INTEGER PRIMARY KEY,
  obligation_id INTEGER NOT NULL REFERENCES referral_sla_obligations(obligation_id),
  event_type TEXT NOT NULL CHECK(event_type IN ('Created','Alert','Recalculated','Completed','Breached','Exception','Superseded')),
  occurred_at_utc TEXT NOT NULL,
  actor_staff_id INTEGER REFERENCES staff(staff_id),
  detail TEXT NOT NULL
) STRICT;

CREATE TABLE escalations (
  escalation_id INTEGER PRIMARY KEY,
  referral_id INTEGER NOT NULL REFERENCES referrals(referral_id),
  escalation_code TEXT NOT NULL CHECK(escalation_code IN ('ESC-01','ESC-02','ESC-03','ESC-04','ESC-05','ESC-06')),
  severity TEXT NOT NULL CHECK(severity IN ('Critical','High','Standard','Routine')),
  current_status TEXT NOT NULL DEFAULT 'Open'
    CHECK(current_status IN ('Open','Under Review','Action Taken','Closed')),
  opened_at_utc TEXT NOT NULL,
  opened_by_staff_id INTEGER REFERENCES staff(staff_id),
  assigned_reviewer_id INTEGER REFERENCES staff(staff_id),
  reason TEXT NOT NULL,
  closure_disposition TEXT,
  closed_at_utc TEXT,
  closed_by_staff_id INTEGER REFERENCES staff(staff_id),
  CHECK((current_status='Closed' AND closed_at_utc IS NOT NULL AND
         closed_by_staff_id IS NOT NULL AND closure_disposition IS NOT NULL AND
         length(trim(closure_disposition))>0)
      OR (current_status<>'Closed' AND closed_at_utc IS NULL AND
          closed_by_staff_id IS NULL AND closure_disposition IS NULL))
) STRICT;
CREATE INDEX idx_escalations_queue ON escalations(current_status,severity,opened_at_utc);

CREATE TABLE escalation_events (
  escalation_event_id INTEGER PRIMARY KEY,
  escalation_id INTEGER NOT NULL REFERENCES escalations(escalation_id),
  from_status TEXT,
  to_status TEXT NOT NULL CHECK(to_status IN ('Open','Under Review','Action Taken','Closed')),
  occurred_at_utc TEXT NOT NULL,
  actor_staff_id INTEGER NOT NULL REFERENCES staff(staff_id),
  action_taken TEXT NOT NULL
) STRICT;

CREATE TABLE audit_events (
  audit_event_id INTEGER PRIMARY KEY,
  occurred_at_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
  actor_staff_id INTEGER REFERENCES staff(staff_id),
  action_type TEXT NOT NULL,
  object_table TEXT NOT NULL,
  object_id TEXT NOT NULL,
  before_json TEXT,
  after_json TEXT,
  reason TEXT
) STRICT;
CREATE INDEX idx_audit_object ON audit_events(object_table,object_id,occurred_at_utc);

-- Guard the approved seven-state referral lifecycle.
CREATE TRIGGER trg_referral_valid_transition
BEFORE UPDATE OF current_status ON referrals
WHEN NEW.current_status <> OLD.current_status
BEGIN
 SELECT RAISE(ABORT, 'Invalid referral status transition')
 WHERE NOT EXISTS (
   SELECT 1 FROM status_transitions st
    WHERE st.from_status = OLD.current_status AND st.to_status = NEW.current_status
 );
END;

-- Make logged historical events immutable. Higher-level actions must append new events.
CREATE TRIGGER trg_priority_history_no_update BEFORE UPDATE ON priority_assessments
BEGIN SELECT RAISE(ABORT,'Priority history is append-only'); END;
CREATE TRIGGER trg_priority_history_no_delete BEFORE DELETE ON priority_assessments
BEGIN SELECT RAISE(ABORT,'Priority history is append-only'); END;
CREATE TRIGGER trg_status_history_no_update BEFORE UPDATE ON referral_status_history
BEGIN SELECT RAISE(ABORT,'Status history is append-only'); END;
CREATE TRIGGER trg_status_history_no_delete BEFORE DELETE ON referral_status_history
BEGIN SELECT RAISE(ABORT,'Status history is append-only'); END;
CREATE TRIGGER trg_audit_history_no_update BEFORE UPDATE ON audit_events
BEGIN SELECT RAISE(ABORT,'Audit history is append-only'); END;
CREATE TRIGGER trg_audit_history_no_delete BEFORE DELETE ON audit_events
BEGIN SELECT RAISE(ABORT,'Audit history is append-only'); END;
CREATE TRIGGER trg_escalation_event_no_update BEFORE UPDATE ON escalation_events
BEGIN SELECT RAISE(ABORT,'Escalation event history is append-only'); END;
CREATE TRIGGER trg_escalation_event_no_delete BEFORE DELETE ON escalation_events
BEGIN SELECT RAISE(ABORT,'Escalation event history is append-only'); END;
CREATE TRIGGER trg_sla_event_no_update BEFORE UPDATE ON sla_events
BEGIN SELECT RAISE(ABORT,'SLA event history is append-only'); END;
CREATE TRIGGER trg_sla_event_no_delete BEFORE DELETE ON sla_events
BEGIN SELECT RAISE(ABORT,'SLA event history is append-only'); END;

-- Internal test fixtures / controlled reference values; no synthetic cases yet.
INSERT INTO schema_versions(version,description) VALUES
 ('1.0','Phase 2.1 initial relational schema based on approved Phase 1 specification');
INSERT INTO roles(role_code,role_name) VALUES
 ('CNC','Care Navigation Coordinator'),('SUP','Team Supervisor'),
 ('ADM','Program Administrator'),('QRA','Quality & Reporting Analyst');
INSERT INTO permissions(permission_code,description) VALUES
 ('REFERRAL_CREATE','Create referral'),('REFERRAL_EDIT_OWN','Edit owned or explicitly assigned referral'),
 ('REFERRAL_REVIEW','Review scoped referral'),('ASSIGN_APPROVE','Approve and transfer case ownership'),
 ('ESCALATE_OPEN','Submit escalation'),('ESCALATE_CLOSE','Close escalation'),
 ('REFERRAL_CLOSE','Close referral in authorized scope'),('REFERRAL_REOPEN','Reopen closed referral'),
 ('CONFIG_MANAGE','Change team and policy settings'),('REPORT_VIEW','View approved reports'),
 ('AUDIT_REVIEW','View scope-appropriate audit history');
INSERT INTO role_permissions(role_code,permission_code) VALUES
 ('CNC','REFERRAL_CREATE'),('CNC','REFERRAL_EDIT_OWN'),('CNC','REFERRAL_REVIEW'),
 ('CNC','ESCALATE_OPEN'),('CNC','REFERRAL_CLOSE'),('CNC','REPORT_VIEW'),
 ('SUP','REFERRAL_CREATE'),('SUP','REFERRAL_REVIEW'),('SUP','ASSIGN_APPROVE'),
 ('SUP','ESCALATE_OPEN'),('SUP','ESCALATE_CLOSE'),('SUP','REFERRAL_CLOSE'),
 ('SUP','REFERRAL_REOPEN'),('SUP','REPORT_VIEW'),('SUP','AUDIT_REVIEW'),
 ('ADM','ESCALATE_OPEN'),('ADM','ESCALATE_CLOSE'),('ADM','CONFIG_MANAGE'),
 ('ADM','REPORT_VIEW'),('ADM','AUDIT_REVIEW'),
 ('QRA','REPORT_VIEW');
INSERT INTO status_transitions(from_status,to_status,supervisor_only,transition_note) VALUES
 ('Received','Under Review',0,'Intake reviewer begins validation'),
 ('Under Review','Awaiting Information',0,'Missing required information'),
 ('Under Review','Ready for Assignment',0,'Review complete'),
 ('Under Review','Closed',0,'Only justified review-stage administrative closure'),
 ('Awaiting Information','Under Review',0,'Requested information available'),
 ('Awaiting Information','Closed',0,'Documented administrative closure'),
 ('Ready for Assignment','Assigned',1,'Supervisor confirms assignment'),
 ('Ready for Assignment','Under Review',0,'Re-evaluation needed'),
 ('Ready for Assignment','Closed',0,'Justified administrative closure'),
 ('Assigned','In Progress',0,'Care navigation work begins'),
 ('Assigned','Ready for Assignment',1,'Assignment withdrawn'),
 ('Assigned','Under Review',0,'Referral re-evaluation'),
 ('Assigned','Closed',0,'Permitted documented closure'),
 ('In Progress','Assigned',0,'Return to assignment state'),
 ('In Progress','Awaiting Information',0,'Missing required information'),
 ('In Progress','Closed',0,'Closure documented'),
 ('Closed','Under Review',1,'Supervisor-authorized reopening');
INSERT INTO referral_outcomes(outcome_code,outcome_name,is_need_met) VALUES
 ('NEED_MET','Need Met',1),('PARTIALLY_MET','Partially Met',0),
 ('NEED_UNMET','Need Unmet',0),('DECLINED','Declined Services',0),
 ('UNREACHABLE','Unable to Contact',0),('OUT_OF_SCOPE','Out of Scope',0),
 ('DUPLICATE','Duplicate Referral',0),('ADMIN_OTHER','Other Administrative Closure',0);
INSERT INTO service_categories(category_code,category_name) VALUES
 ('HOUSING','Housing Assistance'),('FOOD','Food Assistance'),
 ('TRANSPORT','Transportation'),('UTILITIES','Utility Assistance'),
 ('FINANCIAL','Financial Assistance'),('CAREGIVER','Caregiver Support');
INSERT INTO departments(department_name) VALUES
 ('Primary Care'),('Emergency Department'),('Behavioral Health'),
 ('Pediatrics'),('Women''s Health'),('Population Health');
INSERT INTO languages(language_code,language_name) VALUES
 ('en','English'),('es','Spanish');

COMMIT;
