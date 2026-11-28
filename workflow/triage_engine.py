"""Phase 3.2: durable, append-only triage recommendation and confirmation.

Authorization here is role/scope simulation; caller-provided actor ID is not
verified identity. No automatic eligibility or clinical decisions.
"""
from __future__ import annotations
import sqlite3
from .referral_engine import ReferralEngine, WorkflowError, utc_text, require
from .triage_rules import evaluate, RULE_VERSION, PRIORITIES

class TriageEngine(ReferralEngine):
    @staticmethod
    def _needs(con, referral_id):
        return con.execute('''SELECT need_id,referral_id,category_code,reported_at_utc,deadline_at_utc,
                           safety_flag,is_active,urgency_notes FROM referral_needs
                           WHERE referral_id=? AND is_active=1 ORDER BY need_id''',(referral_id,)).fetchall()

    @staticmethod
    def _can_triage(con, rid, actor_id, roles, at):
        # Unassigned referrals are scoped to their intake creator or supervisors.
        owner = ReferralEngine._owner(con, rid)
        if owner is not None:
            return ReferralEngine._can_manage(con, rid, actor_id, roles, at)
        if 'SUP' in roles:
            return True
        return bool('CNC' in roles and con.execute(
            "SELECT 1 FROM audit_events WHERE object_table='referrals' "
            "AND object_id=? AND action_type='REFERRAL_CREATED' "
            "AND actor_staff_id=? LIMIT 1", (str(rid),actor_id)).fetchone())

    def recommend(self, referral_id: int, *, actor_id: int, at_utc=None,
                  information_only: bool = False) -> tuple[int, object]:
        at=utc_text(at_utc)
        with self.transaction() as con:
            roles=self._actor(con,actor_id,at)
            self._require_permission(con,roles,'REFERRAL_REVIEW')
            referral=self._referral(con,referral_id)
            require(referral['current_status']!='Closed', 'Closed referrals must be reopened before reassessment')
            require(self._can_triage(con,referral_id,actor_id,roles,at),
                    'Actor is outside referral scope')
            require(at>=referral['received_at_utc'] and at>=referral['updated_at_utc'], 'Assessment predates current referral activity')
            previous=con.execute('SELECT MAX(assessed_at_utc) FROM priority_assessments WHERE referral_id=?',(referral_id,)).fetchone()[0]
            require(previous is None or at>previous, 'Assessment must be after existing priority history')
            needs=self._needs(con,referral_id)
            require(all(n['reported_at_utc']<=at for n in needs),'Assessment predates a documented need')
            result=evaluate(needs,assessed_at_utc=at,information_only=information_only)
            # An informational classification is explicitly incorporated in the recorded explanation.
            explanation = ('Intake classified request as information-only. ' if information_only else '') + result.explanation
            con.execute('''INSERT INTO priority_assessments
              (referral_id,assessed_at_utc,rule_version,recommended_priority,confirmed_priority,
               needs_review,explanation,confirmed_by_staff_id,override_reason)
              VALUES(?,?,?,?,?, ?,?,NULL,NULL)''',
              (referral_id,at,RULE_VERSION,result.priority,None,int(result.needs_review),explanation))
            assessment_id=con.execute('SELECT last_insert_rowid()').fetchone()[0]
            for n in result.need_assessments:
                con.execute('''INSERT INTO priority_assessment_needs
                   (assessment_id,need_id,rule_id,recommended_need_priority) VALUES(?,?,?,?)''',
                   (assessment_id,n.need_id,n.rule_id,n.recommended_priority))
            self._event(con,'PRIORITY_RECOMMENDED','priority_assessments',assessment_id,actor_id,None,
                       {'referral_id':referral_id,'recommended':result.priority,'needs_review':result.needs_review,
                        'rule_version':RULE_VERSION,'applied_rules':list(result.applied_rules)},
                       'Automated recommendation; not confirmed priority',at)
            return assessment_id,result

    def confirm(self, assessment_id: int, *, actor_id: int, confirmed_priority: str,
                at_utc=None, override_reason: str | None=None) -> int:
        at=utc_text(at_utc)
        require(confirmed_priority in PRIORITIES,'Unrecognized priority')
        with self.transaction() as con:
            roles=self._actor(con,actor_id,at)
            self._require_permission(con,roles,'REFERRAL_REVIEW')
            assessment=con.execute('SELECT * FROM priority_assessments WHERE assessment_id=?',(assessment_id,)).fetchone()
            require(assessment is not None,'Assessment does not exist')
            require(assessment['confirmed_priority'] is None,'Assessment already confirmed')
            rid=assessment['referral_id']
            referral=self._referral(con,rid)
            require(referral['current_status']!='Closed','Cannot confirm assessment for a closed referral')
            require(self._can_triage(con,rid,actor_id,roles,at),
                    'Actor is outside referral scope')
            require(at>=assessment['assessed_at_utc'],'Confirmation predates recommendation')
            latest=con.execute('SELECT MAX(assessment_id) FROM priority_assessments WHERE referral_id=?',(rid,)).fetchone()[0]
            require(latest==assessment_id, 'Recommendation is stale; a newer assessment exists')
            recorded_need_ids={r[0] for r in con.execute('SELECT DISTINCT need_id FROM priority_assessment_needs WHERE assessment_id=?',(assessment_id,))}
            current_need_ids={r['need_id'] for r in self._needs(con,rid)}
            require(recorded_need_ids==current_need_ids,'Needs changed; request a new assessment')
            require(at>=referral['received_at_utc'] and at>=referral['updated_at_utc'],
                    'Confirmation predates current referral activity')
            recommended=assessment['recommended_priority']
            # Detect rule-relevant changes even if the need IDs stayed the same.
            was_info_only=assessment['explanation'].startswith('Intake classified request as information-only.')
            reevaluated=evaluate(self._needs(con,rid),assessed_at_utc=assessment['assessed_at_utc'],
                                 information_only=was_info_only)
            original={(r['need_id'],r['rule_id'],r['recommended_need_priority']) for r in
                con.execute('SELECT need_id,rule_id,recommended_need_priority FROM priority_assessment_needs WHERE assessment_id=?',(assessment_id,))}
            refreshed={(r.need_id,r.rule_id,r.recommended_priority) for r in reevaluated.need_assessments}
            require(original==refreshed and reevaluated.priority==recommended,
                    'Need classification changed; request a new assessment')
            is_override=recommended!=confirmed_priority
            if is_override:
                require(override_reason is not None and override_reason.strip(), 'Override requires explanation')
            else:
                require(not override_reason, 'Override reason only applicable to a changed priority')
            if recommended is None or assessment['needs_review'] and recommended!='Critical':
                require('SUP' in roles,'Supervisor review required for incomplete or uncertain recommendations')
            if recommended=='Critical' and confirmed_priority!='Critical':
                require('SUP' in roles,'Only supervisor can downgrade a Critical safety flag')
            # Keep original recommendation immutable and create a separate confirmed historical record.
            con.execute('''INSERT INTO priority_assessments
              (referral_id,assessed_at_utc,rule_version,recommended_priority,confirmed_priority,
               needs_review,explanation,confirmed_by_staff_id,override_reason)
              VALUES(?,?,?,?,?,?,?,?,?)''',
              (rid,at,assessment['rule_version'],recommended,confirmed_priority,
               assessment['needs_review'],assessment['explanation'],actor_id,override_reason if is_override else None))
            confirmed_id=con.execute('SELECT last_insert_rowid()').fetchone()[0]
            for n in con.execute('SELECT need_id,rule_id,recommended_need_priority FROM priority_assessment_needs WHERE assessment_id=?',(assessment_id,)).fetchall():
                con.execute('''INSERT INTO priority_assessment_needs
                  (assessment_id,need_id,rule_id,recommended_need_priority) VALUES(?,?,?,?)''',
                  (confirmed_id,n['need_id'],n['rule_id'],n['recommended_need_priority']))
            con.execute('UPDATE referrals SET current_priority=?,updated_at_utc=? WHERE referral_id=?',
                        (confirmed_priority,at,rid))
            self._event(con,'PRIORITY_CONFIRMED','priority_assessments',confirmed_id,actor_id,
               {'current_priority':referral['current_priority'],'recommendation_id':assessment_id},
               {'current_priority':confirmed_priority,'recommended':recommended,'override':is_override,
                'needs_review':bool(assessment['needs_review'])},
                override_reason if is_override else 'Confirmed documented recommendation',at)
            return confirmed_id
