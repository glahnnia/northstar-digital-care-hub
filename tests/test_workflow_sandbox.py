"""Integration checks for local-only Phase 4.5 workflow actions."""
import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import workflow_sandbox as ws
from workflow.referral_engine import WorkflowError
from tests.referral_fixtures import prepare_referral
from assignment_preview import preview_choices

SOURCE = ws.DEFAULT_DB


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class WorkflowSandboxTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.patch=patch.object(ws,'WORKSPACE_ROOT',self.root)
        self.patch.start()
        self.token=ws.new_token()
        self.original_hash=digest(SOURCE)
        self.db=ws.create_workspace(self.token)

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()
        self.assertEqual(digest(SOURCE),self.original_hash,'Historical source database was altered')

    def test_clone_integrity_reset_and_history_preservation(self):
        self.assertEqual(ws.integrity(self.db),('ok',[]))
        before=len(ws.recent_audit(self.db,100000))
        rid,code=ws.create_training_referral(self.db,actor_id=1,action_index=1)
        self.assertTrue(any(r['referral_id']==rid for r in ws.referrals(self.db)))
        self.assertEqual(len(ws.recent_audit(self.db,100000)),before+1)
        ws.reset_workspace(self.token)
        self.assertEqual(ws.integrity(self.db),('ok',[]))
        self.assertFalse(any(r['referral_id']==rid for r in ws.referrals(self.db)))

    def test_resume_clock_after_refresh_preserves_existing_workspace(self):
        self.assertEqual(ws.resume_action_step(self.db),1)
        rid,_=ws.create_training_referral(self.db,actor_id=1,action_index=1)
        self.assertEqual(ws.resume_action_step(self.db),2)
        ws.record_need(self.db,rid,actor_id=1,category_code='FOOD',
                       notes='Synthetic food need',safety_flag=False,action_index=2)
        self.assertEqual(ws.resume_action_step(self.db),3)
        # A fresh Streamlit session can reopen the same token file and continue.
        reopened=ws.sandbox_path(self.token)
        self.assertEqual(reopened,self.db)
        self.assertEqual(ws.resume_action_step(reopened),3)
        self.assertTrue(any(r['referral_id']==rid for r in ws.referrals(reopened)))

    def test_referral_status_rejects_unauthorized_and_invalid(self):
        rid,code=ws.create_training_referral(self.db,actor_id=1,action_index=1)
        with self.assertRaises(WorkflowError):
            ws.transition_referral(self.db,rid,actor_id=1,to_status='In Progress',reason='Skip',action_index=2)
        with self.assertRaises(WorkflowError):
            ws.transition_referral(self.db,rid,actor_id=29,to_status='Under Review',reason='Admin attempt',action_index=2)
        ws.transition_referral(self.db,rid,actor_id=1,to_status='Under Review',reason='Review',action_index=2)
        prepare_referral(self.db,rid,at_utc=ws.sandbox_time(2))
        ws.transition_referral(self.db,rid,actor_id=1,to_status='Ready for Assignment',reason='Ready',action_index=3)
        with closing(sqlite3.connect(self.db)) as con:
            self.assertEqual(con.execute('SELECT current_status FROM referrals WHERE referral_id=?',(rid,)).fetchone()[0],'Ready for Assignment')
            self.assertEqual(con.execute('SELECT count(*) FROM referral_status_history WHERE referral_id=?',(rid,)).fetchone()[0],3)

    def test_outreach_owner_only(self):
        rid,code=ws.create_training_referral(self.db,actor_id=1,action_index=1)
        ws.transition_referral(self.db,rid,actor_id=1,to_status='Under Review',reason='Review',action_index=2)
        prepare_referral(self.db,rid,at_utc=ws.sandbox_time(2))
        ws.transition_referral(self.db,rid,actor_id=1,to_status='Ready for Assignment',reason='Ready',action_index=3)
        # Engine's manual assignment authorizes assignment but not capacity; use
        # here only to construct an already-assigned synthetic fixture.
        from workflow.referral_engine import ReferralEngine
        ReferralEngine(self.db).assign(rid,actor_id=25,coordinator_id=2,reason='Test fixture',at_utc=ws.sandbox_time(4))
        with self.assertRaises(WorkflowError):
            ws.outreach(self.db,rid,actor_id=1,channel='Phone',result='No Answer',successful_contact=False,notes='Test',action_index=5)
        oid=ws.outreach(self.db,rid,actor_id=2,channel='Phone',result='No Answer',successful_contact=False,notes='Test',action_index=5)
        self.assertIsInstance(oid,int)
        with closing(sqlite3.connect(self.db)) as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM outreach_attempts WHERE referral_id=?',(rid,)).fetchone()[0],1)

    def test_escalation_change_keeps_referral_open_or_closed_independently(self):
        record=ws.open_escalations(self.db)[0]
        eid=record['escalation_id']
        before=record['referral_status']
        # Reviewer may or may not have team scope for a historical case.
        # Administrator is explicitly allowed for escalation review in schema.
        with self.assertRaises(WorkflowError):
            ws.change_escalation(self.db,eid,actor_id=1,to_status='Under Review',action='Unauthorized',action_index=10)
        ws.change_escalation(self.db,eid,actor_id=29,to_status='Under Review',action='Reviewed',action_index=10)
        ws.change_escalation(self.db,eid,actor_id=29,to_status='Action Taken',action='Plan entered',action_index=11)
        ws.change_escalation(self.db,eid,actor_id=29,to_status='Closed',action='Completed',action_index=12,disposition='Staff review completed')
        with closing(sqlite3.connect(self.db)) as con:
            self.assertEqual(con.execute('SELECT r.current_status FROM referrals r JOIN escalations e ON e.referral_id=r.referral_id WHERE e.escalation_id=?',(eid,)).fetchone()[0],before)
            self.assertEqual(con.execute('SELECT current_status FROM escalations WHERE escalation_id=?',(eid,)).fetchone()[0],'Closed')

    def test_capacity_scenario_candidate_approval_revalidation(self):
        choices=preview_choices(self.db)
        self.assertGreater(len(choices),0)
        row=choices[0]
        with self.assertRaises(WorkflowError):
            ws.approve_assignment(self.db,row['referral_id'],row['supervisor_id'],2,reason='Bypass capacity',action_index=1)
        ws.apply_capacity_scenario(self.db,3)
        rec=ws.recommendation(self.db,row['referral_id'],row['supervisor_id'],2)
        self.assertGreater(len(rec.candidates),0)
        candidate=rec.candidates[0]
        ws.approve_assignment(self.db,row['referral_id'],row['supervisor_id'],candidate.staff_id,reason='Approved recommendation',action_index=3)
        with closing(sqlite3.connect(self.db)) as con:
            c=con.execute('SELECT current_status FROM referrals WHERE referral_id=?',(row['referral_id'],)).fetchone()[0]
            self.assertEqual(c,'Assigned')
            a=con.execute('SELECT staff_id FROM staff_assignments WHERE referral_id=? AND unassigned_at_utc IS NULL',(row['referral_id'],)).fetchone()[0]
            self.assertEqual(a,candidate.staff_id)
        self.assertEqual(ws.integrity(self.db),('ok',[]))

if __name__=='__main__': unittest.main()
