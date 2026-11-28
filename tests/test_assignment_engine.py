"""Phase 3.3 assignment recommendations, tested on disposable synthetic DB copies."""
from contextlib import closing
import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from workflow.assignment_engine import AssignmentEngine, WorkflowError, RULE_VERSION
from workflow.referral_engine import ReferralEngine

ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'database/northstar_care_hub.sqlite'
T0='2026-11-29T12:00:00Z'
T1='2026-11-29T12:01:00Z'
T2='2026-11-29T12:02:00Z'
T3='2026-11-29T12:03:00Z'

class AssignmentTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=Path(self.temp.name)/'care.sqlite'
        shutil.copy2(SRC,self.db)
        self.base=ReferralEngine(self.db)
        self.engine=AssignmentEngine(self.db)
        self.rid=self.base.create_referral(actor_id=1,referral_code='NS-ASG-TEST',client_id=1,
                              department_id=1,location_id=1,received_at_utc=T0)
        self.base.change_status(self.rid,actor_id=1,new_status='Under Review',reason='Reviewed',at_utc=T1)
        self.base.change_status(self.rid,actor_id=1,new_status='Ready for Assignment',reason='Intake complete',at_utc=T1)
        with closing(sqlite3.connect(self.db)) as con, con:
            con.execute('UPDATE referrals SET current_priority=? WHERE referral_id=?',('Standard',self.rid))
            con.execute('''INSERT INTO referral_needs(referral_id,category_code,reported_at_utc)
                    VALUES(?,?,?)''',(self.rid,'FOOD',T0))
            con.execute('UPDATE staff SET capacity_units=200 WHERE staff_id BETWEEN 1 AND 6')
    def tearDown(self): self.temp.cleanup()
    def sql(self,query,args=()):
        with closing(sqlite3.connect(self.db)) as con, con: return con.execute(query,args).fetchall()
    def exec(self,query,args=()):
        with closing(sqlite3.connect(self.db)) as con, con: con.execute(query,args)
    def rec(self,**kwargs): return self.engine.recommend(self.rid,actor_id=25,at_utc=T2,**kwargs)

    def test_ranked_candidates_are_scoped_to_supervisor_team(self):
        result=self.rec()
        self.assertEqual(result.rule_version,RULE_VERSION)
        self.assertEqual(result.outcome,'Recommended')
        self.assertTrue(result.candidates)
        self.assertGreaterEqual(len(result.candidates),1)
        for candidate in result.candidates:
            self.assertEqual(candidate.team_id,1)
            self.assertLessEqual(candidate.projected_load_units,candidate.capacity_units)
            self.assertEqual(candidate.total_needs,1)
        self.assertEqual(list(result.candidates),sorted(result.candidates,key=lambda c:(-c.score,c.projected_utilization,c.staff_id)))

    def test_reported_workload_uses_existing_active_assignments(self):
        result=self.rec()
        selected=result.candidates[0]
        self.assertGreaterEqual(selected.current_load_units,0)
        self.assertEqual(selected.projected_load_units,selected.current_load_units+1)

    def test_no_auto_assignment(self):
        self.rec()
        self.assertFalse(self.sql('SELECT * FROM staff_assignments WHERE referral_id=?',(self.rid,)))
        self.assertEqual(self.sql('SELECT current_status FROM referrals WHERE referral_id=?',(self.rid,))[0][0],'Ready for Assignment')

    def test_recommendations_are_audited_with_explanations(self):
        result=self.rec()
        row=self.sql('SELECT action_type,actor_staff_id,after_json FROM audit_events WHERE audit_event_id=?',(result.request_audit_event_id,))[0]
        self.assertEqual(row[0],'ASSIGNMENT_RECOMMENDATION')
        self.assertEqual(row[1],25)
        data=json.loads(row[2])
        self.assertEqual(data['rule_version'],'ASG-1.0')
        self.assertGreaterEqual(data['candidate_count'],1)
        self.assertIn('scoring',data)
        self.assertEqual(data['ranked_candidates'][0]['score'],result.candidates[0].score)

    def test_recommendation_requires_supervisor(self):
        before=self.sql("SELECT COUNT(*) FROM audit_events WHERE action_type='ASSIGNMENT_RECOMMENDATION'")[0][0]
        with self.assertRaises(WorkflowError):
            self.engine.recommend(self.rid,actor_id=1,at_utc=T2)
        after=self.sql("SELECT COUNT(*) FROM audit_events WHERE action_type='ASSIGNMENT_RECOMMENDATION'")[0][0]
        self.assertEqual(before,after)

    def test_outside_supervisor_scope_rejected(self):
        with self.assertRaises(WorkflowError):
            self.engine.recommend(self.rid,actor_id=26,at_utc=T2)  # intake originated in team 1

    def test_unavailable_coordinator_excluded(self):
        self.exec('UPDATE staff SET available_for_assignment=0 WHERE staff_id=1')
        result=self.rec()
        self.assertNotIn(1,[c.staff_id for c in result.candidates])
        self.assertIn('Not available for assignment',next(x for x in result.excluded if x['staff_id']==1)['reasons'])

    def test_missing_language_excluded(self):
        self.exec('UPDATE synthetic_clients SET preferred_language_code=? WHERE client_id=1',('es',))
        result=self.rec()
        for c in result.candidates:
            self.assertEqual(c.language,'es')
        for x in result.excluded:
            if any('language capability' in r for r in x['reasons']):
                self.assertNotIn(x['staff_id'],[c.staff_id for c in result.candidates])

    def test_no_capacity_returns_no_match_and_audit(self):
        self.exec('UPDATE staff SET capacity_units=0 WHERE staff_id BETWEEN 1 AND 6')
        result=self.rec()
        self.assertEqual(result.candidates,())
        self.assertIn('capacity review',result.outcome)
        self.assertTrue(result.request_audit_event_id)

    def test_priority_weight_and_multiple_need_complexity(self):
        self.exec('UPDATE referrals SET current_priority=? WHERE referral_id=?',('Critical',self.rid))
        self.exec('INSERT INTO referral_needs(referral_id,category_code,reported_at_utc) VALUES(?,?,?)',(self.rid,'HOUSING',T0))
        self.exec('INSERT INTO referral_needs(referral_id,category_code,reported_at_utc) VALUES(?,?,?)',(self.rid,'TRANSPORT',T0))
        result=self.rec()
        self.assertEqual(len(result.need_categories),3)
        for c in result.candidates:
            self.assertEqual(c.projected_load_units-c.current_load_units,2.5)

    def test_supervisor_approval_and_history(self):
        rec=self.rec()
        target=rec.candidates[0].staff_id
        self.assertEqual(self.engine.approve(rec,actor_id=25,coordinator_id=target,reason='Language and capacity fit',at_utc=T3),target)
        self.assertEqual(self.sql('SELECT current_status FROM referrals WHERE referral_id=?',(self.rid,))[0][0],'Assigned')
        assignment=self.sql('SELECT staff_id,approved_by_staff_id,assignment_reason FROM staff_assignments WHERE referral_id=?',(self.rid,))[0]
        self.assertEqual(assignment[:2],(target,25))
        self.assertIn('Approved recommendation',assignment[2])
        self.assertTrue(self.sql("SELECT 1 FROM audit_events WHERE action_type='ASSIGNMENT_CHANGED' AND object_id=?",(str(self.rid),)))

    def test_approval_rejects_unlisted_and_different_supervisor(self):
        rec=self.rec()
        with self.assertRaises(WorkflowError):
            self.engine.approve(rec,actor_id=26,coordinator_id=rec.candidates[0].staff_id,reason='Attempt',at_utc=T3)
        with self.assertRaises(WorkflowError):
            self.engine.approve(rec,actor_id=25,coordinator_id=24,reason='Attempt',at_utc=T3)
        self.assertFalse(self.sql('SELECT 1 FROM staff_assignments WHERE referral_id=?',(self.rid,)))

    def test_approval_rechecks_capacity(self):
        rec=self.rec()
        sid=rec.candidates[0].staff_id
        self.exec('UPDATE staff SET capacity_units=0 WHERE staff_id=?',(sid,))
        with self.assertRaises(WorkflowError):
            self.engine.approve(rec,actor_id=25,coordinator_id=sid,reason='Attempt',at_utc=T3)
        self.assertFalse(self.sql('SELECT 1 FROM staff_assignments WHERE referral_id=?',(self.rid,)))

    def test_approval_rechecks_need_changes(self):
        rec=self.rec()
        self.exec('INSERT INTO referral_needs(referral_id,category_code,reported_at_utc) VALUES(?,?,?)',(self.rid,'UTILITIES',T2))
        with self.assertRaises(WorkflowError):
            self.engine.approve(rec,actor_id=25,coordinator_id=rec.candidates[0].staff_id,reason='Attempt',at_utc=T3)
        self.assertFalse(self.sql('SELECT 1 FROM staff_assignments WHERE referral_id=?',(self.rid,)))

    def test_invalid_status_or_unconfirmed_priority_rejected(self):
        self.exec('UPDATE referrals SET current_priority=NULL WHERE referral_id=?',(self.rid,))
        with self.assertRaises(WorkflowError):self.rec()
        self.exec('UPDATE referrals SET current_priority=? WHERE referral_id=?',('Standard',self.rid))
        self.base.change_status(self.rid,actor_id=1,new_status='Under Review',reason='Further intake',at_utc=T2)
        with self.assertRaises(WorkflowError): self.engine.recommend(self.rid,actor_id=25,at_utc=T3)

    def test_explanation_respects_expertise_and_location_familiarity(self):
        rec=self.rec()
        a=rec.candidates[0]
        self.assertTrue(any('Expertise matches' in x for x in a.reasons))
        self.assertTrue(any('prior assignment(s)' in x for x in a.reasons))
        self.assertEqual(a.matched_needs,len(a.matching_expertise))

    def test_approving_twice_is_rejected(self):
        rec=self.rec()
        target=rec.candidates[0].staff_id
        self.engine.approve(rec,actor_id=25,coordinator_id=target,reason='Approved',at_utc=T3)
        with self.assertRaises(WorkflowError):
            self.engine.approve(rec,actor_id=25,coordinator_id=target,reason='Second attempt',at_utc=T3)

if __name__=='__main__': unittest.main()
