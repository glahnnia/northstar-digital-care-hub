"""Phase 3.3: explainable, supervisor-scoped staff assignment recommendations.

Uses the existing populated Northstar synthetic SQLite database. The recommendation
engine *does not assign anyone*: an authorized Team Supervisor must explicitly
approve via ReferralEngine.assign(). Each request appends a reproducible snapshot
to the existing append-only audit_events table. Prototype only; no authentication.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass
from contextlib import closing
from pathlib import Path
from typing import Optional

from workflow.referral_engine import ReferralEngine, WorkflowError, require, utc_text

RULE_VERSION = 'ASG-1.0'
# Fictional workload units, not validated staffing/caseload standards.
PRIORITY_UNITS = {'Critical': 2.0, 'High': 1.5, 'Standard': 1.0, 'Routine': 0.75}


@dataclass(frozen=True)
class Candidate:
    staff_id: int
    staff_code: str
    display_name: str
    team_id: int
    score: float
    capacity_units: float
    current_load_units: float
    projected_load_units: float
    projected_utilization: float
    language: str
    language_proficiency: str
    matching_expertise: tuple[str, ...]
    matched_needs: int
    total_needs: int
    prior_location_cases: int
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class Recommendation:
    referral_id: int
    requested_by_staff_id: int
    at_utc: str
    rule_version: str
    priority: str
    required_language: str
    need_categories: tuple[str, ...]
    candidates: tuple[Candidate, ...]
    excluded: tuple[dict, ...]
    outcome: str
    request_audit_event_id: int


class AssignmentEngine:
    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)

    def recommend(self, referral_id: int, *, actor_id: int, at_utc=None,
                  max_candidates: int = 5) -> Recommendation:
        """Rank available qualified team members and record a snapshot.

        Eligibility gates: active CNC role/team, supervisor scope, available flag,
        sufficient configured capacity, and service language capability.
        Expertise and prior location familiarity affect rank but are not hard gates.
        A no-match outcome is deliberate, never an automatic forced assignment.
        """
        at = utc_text(at_utc)
        require(isinstance(max_candidates, int) and not isinstance(max_candidates, bool)
                and 1 <= max_candidates <= 24, 'max_candidates must be between 1 and 24')

        # BEGIN IMMEDIATE ensures snapshot and audit event are mutually consistent.
        with ReferralEngine(self.database_path).transaction() as con:
            roles = ReferralEngine._actor(con, actor_id, at)
            require('SUP' in roles, 'Only a Team Supervisor can request assignment recommendations')
            ReferralEngine._require_permission(con, roles, 'ASSIGN_APPROVE')
            ref = ReferralEngine._referral(con, referral_id)
            require(ref['current_status'] in ('Ready for Assignment','Assigned','In Progress'),
                    'Referral is not eligible for assignment recommendations')
            require(ref['received_at_utc'] <= at, 'Recommendation predates referral receipt')
            priority = ref['current_priority']
            require(priority in PRIORITY_UNITS,
                    'Referral needs a staff-confirmed priority before assignment recommendation')
            needs = tuple(r[0] for r in con.execute('''SELECT DISTINCT category_code FROM referral_needs
               WHERE referral_id=? AND is_active=1 AND reported_at_utc<=? ORDER BY category_code''',
               (referral_id,at)))
            require(bool(needs), 'At least one active documented referral need is required')
            language = con.execute('''SELECT COALESCE(NULLIF(cl.preferred_language_code,''),'en')
               FROM synthetic_clients cl WHERE cl.client_id=?''',(ref['client_id'],)).fetchone()[0]

            current_owner = ReferralEngine._owner(con, referral_id)
            if current_owner is not None:
                owner_team = ReferralEngine._membership(con,current_owner['staff_id'],at)
                require(owner_team is not None and owner_team['supervisor_staff_id']==actor_id,
                        'Existing referral belongs to another supervisory team')
            else:
                # Unassigned intake remains within its creator's supervisory team.
                creator = con.execute('''SELECT actor_staff_id FROM referral_status_history
                    WHERE referral_id=? AND from_status IS NULL ORDER BY status_event_id LIMIT 1''',
                    (referral_id,)).fetchone()
                require(creator is not None, 'Referral needs a recorded intake creator')
                intake_team = ReferralEngine._membership(con,creator['actor_staff_id'],at)
                require(intake_team is not None and intake_team['supervisor_staff_id']==actor_id,
                        'Unassigned referral belongs to another intake team')
            coordinator_rows = con.execute('''SELECT s.staff_id,s.staff_code,s.display_name,s.is_active,
                  s.available_for_assignment,s.capacity_units,tm.team_id
               FROM staff s
               JOIN staff_role_assignments ra ON ra.staff_id=s.staff_id AND ra.role_code='CNC'
                 AND ra.effective_from_utc<=? AND (ra.effective_to_utc IS NULL OR ra.effective_to_utc>?)
               JOIN team_memberships tm ON tm.staff_id=s.staff_id
                 AND tm.effective_from_utc<=? AND (tm.effective_to_utc IS NULL OR tm.effective_to_utc>?)
               WHERE tm.supervisor_staff_id=?
               ORDER BY s.staff_id''',(at,at,at,at,actor_id)).fetchall()
            require(bool(coordinator_rows), 'Supervisor has no effective Care Navigation Coordinator team')
            exclude = []
            candidates = []
            add_units = PRIORITY_UNITS[priority]
            if len(needs) >= 3:
                add_units += 0.5  # fictional complexity increment

            for s in coordinator_rows:
                sid = s['staff_id']
                why = []
                if current_owner and sid == current_owner['staff_id']:
                    why.append('Already the assigned owner')
                if not s['is_active']:
                    why.append('Inactive staff member')
                if not s['available_for_assignment']:
                    why.append('Not available for assignment')
                if s['capacity_units'] <= 0:
                    why.append('No configured capacity')
                lang = con.execute('''SELECT proficiency FROM staff_languages
                     WHERE staff_id=? AND language_code=?''',(sid,language)).fetchone()
                if lang is None:
                    why.append(f'No documented {language} language capability')
                # Workload as at time: overlapping assignment intervals. Exclude closed cases
                # from the current snapshot even if synthetic history contains legacy overlaps.
                owned = con.execute('''SELECT r.current_priority FROM staff_assignments a
                   JOIN referrals r ON r.referral_id=a.referral_id
                   WHERE a.staff_id=? AND a.assigned_at_utc<=?
                    AND (a.unassigned_at_utc IS NULL OR a.unassigned_at_utc>?)
                    AND r.current_status<>'Closed' ''',(sid,at,at)).fetchall()
                current_load = round(sum(PRIORITY_UNITS.get(x[0], 1.0) for x in owned),2)
                projected = round(current_load + add_units,2)
                cap = float(s['capacity_units'])
                if cap > 0 and projected > cap + 1e-8:
                    why.append(f'Capacity exceeded: {projected:g} / {cap:g} workload units')
                if why:
                    exclude.append({'staff_id':sid,'staff_code':s['staff_code'],'reasons':why})
                    continue

                matching = tuple(r[0] for r in con.execute('''SELECT category_code FROM staff_expertise
                   WHERE staff_id=? AND category_code IN (%s) ORDER BY category_code'''
                   % ','.join('?' for _ in needs),(sid,*needs)))
                location_cases = con.execute('''SELECT COUNT(*) FROM staff_assignments a
                   JOIN referrals r ON r.referral_id=a.referral_id
                   WHERE a.staff_id=? AND r.location_id=? AND a.assigned_at_utc<=?''',
                   (sid,ref['location_id'],at)).fetchone()[0]
                util = projected/cap
                # Scoring weights: 30 language, 25 expertise, 30 capacity, 10 location, 5 headroom.
                # Every score factor is reproducible and included in candidate explanations.
                language_score = 30 if lang['proficiency']=='Fluent' else 18
                expertise_score = 25*len(matching)/len(needs)
                capacity_score = 30*(1-util)
                location_score = 10 if location_cases>=5 else (6 if location_cases>=1 else 0)
                headroom_score = 5 if util<=0.6 else (2 if util<=0.85 else 0)
                score = round(language_score+expertise_score+capacity_score+location_score+headroom_score,2)
                reasons = (
                    f'{lang["proficiency"]} in required language {language}',
                    f'Expertise matches {len(matching)} of {len(needs)} documented need categories',
                    f'Projected load {projected:g}/{cap:g} units ({util:.0%})',
                    f'{location_cases} prior assignment(s) at referring location',
                    f'Includes {add_units:g} new-referral workload units',
                )
                candidates.append(Candidate(sid,s['staff_code'],s['display_name'],s['team_id'],score,
                                            cap,current_load,projected,round(util,4),language,
                                            lang['proficiency'], matching,len(matching),len(needs),
                                            location_cases,reasons))

            # Stable ordering: highest score, lowest projected utilization, lowest staff ID.
            candidates.sort(key=lambda c:(-c.score,c.projected_utilization,c.staff_id))
            ranked = tuple(candidates[:max_candidates])
            outcome = 'Recommended' if ranked else 'No eligible coordinator; supervisory capacity review required'
            snapshot = {
                'rule_version':RULE_VERSION,'referral_id':referral_id,'priority':priority,
                'location_id':ref['location_id'],'required_language':language,
                'need_categories':list(needs),'new_referral_work_units':add_units,
                'candidate_count':len(candidates),'ranked_candidates':[asdict(c) for c in ranked],
                'excluded_candidates':exclude,'outcome':outcome,
                'scoring':'language 30, expertise 25, remaining capacity 30, location 10, headroom 5',
                'approval_required':True,
            }
            con.execute('''INSERT INTO audit_events
              (occurred_at_utc,actor_staff_id,action_type,object_table,object_id,after_json,reason)
              VALUES (?,?,?,?,?,?,?)''',
              (at,actor_id,'ASSIGNMENT_RECOMMENDATION','referrals',str(referral_id),
               json.dumps(snapshot,sort_keys=True),outcome))
            eid=con.execute('SELECT last_insert_rowid()').fetchone()[0]
            return Recommendation(referral_id,actor_id,at,RULE_VERSION,priority,language,needs,
                                  ranked,tuple(exclude),outcome,eid)

    def approve(self, recommendation: Recommendation, *, actor_id: int,
                coordinator_id: int, reason: str, at_utc=None) -> int:
        """Supervisor explicitly approves; rejects stale recommendation snapshots.

        The existing transactional ReferralEngine.assign remains the only writer of
        case ownership. Snapshot rechecks here are advisory concurrency guards; a
        future single combined transaction is needed for production concurrency.
        """
        at = utc_text(at_utc)
        require(actor_id == recommendation.requested_by_staff_id,
                'The requesting supervisor must approve this recommendation')
        require(at >= recommendation.at_utc, 'Approval cannot precede recommendation')
        require(any(c.staff_id==coordinator_id for c in recommendation.candidates),
                'Coordinator was not among the eligible recommended candidates')
        require(reason and reason.strip(), 'Supervisor approval reason required')
        with closing(sqlite3.connect(self.database_path)) as con:
            con.row_factory = sqlite3.Row
            ref = con.execute('SELECT * FROM referrals WHERE referral_id=?',(recommendation.referral_id,)).fetchone()
            require(ref is not None and ref['current_priority']==recommendation.priority,
                    'Referral priority changed; request a fresh recommendation')
            current_need_categories = tuple(r[0] for r in con.execute('''SELECT DISTINCT category_code
                  FROM referral_needs WHERE referral_id=? AND is_active=1 AND reported_at_utc<=?
                  ORDER BY category_code''',(recommendation.referral_id,at)))
            require(current_need_categories==recommendation.need_categories,
                    'Referral needs changed; request a fresh recommendation')
            lang = con.execute('''SELECT COALESCE(NULLIF(preferred_language_code,''),'en')
                    FROM synthetic_clients WHERE client_id=?''',(ref['client_id'],)).fetchone()[0]
            require(lang==recommendation.required_language,'Language preference changed; request fresh recommendation')
        # Recompute all eligibility and scoring before supervisor approval.
        fresh = self.recommend(recommendation.referral_id,actor_id=actor_id,at_utc=at)
        require(any(c.staff_id==coordinator_id for c in fresh.candidates),
                'Coordinator is no longer eligible; approval rejected')
        return ReferralEngine(self.database_path).assign(
            recommendation.referral_id,actor_id=actor_id,coordinator_id=coordinator_id,
            reason=f'Approved recommendation {recommendation.request_audit_event_id} ({RULE_VERSION}): {reason}',
            at_utc=at)
