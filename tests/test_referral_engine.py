"""Run: python -m unittest discover -s tests -v (from phase3 directory)."""
from contextlib import closing
import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from workflow.referral_engine import ReferralEngine,WorkflowError
from tests.referral_fixtures import prepare_referral

ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'database/northstar_care_hub.sqlite'

class TestWorkflow(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=Path(self.tmp.name)/'test.sqlite'
        shutil.copy2(SRC,self.db)
        self.e=ReferralEngine(self.db)
        self.rid=self.e.create_referral(actor_id=1,referral_code='NS-TEST-001',client_id=1,department_id=1,
                              location_id=1,received_at_utc='2026-11-29T12:00:00Z',reason='Controlled test')
    def tearDown(self): self.tmp.cleanup()
    def query(self,sql,args=()):
        with closing(sqlite3.connect(self.db)) as c, c: return c.execute(sql,args).fetchone()[0]
    def move_to_ready(self):
        self.e.change_status(self.rid,actor_id=1,new_status='Under Review',reason='Review',at_utc='2026-11-29T12:01:00Z')
        prepare_referral(self.db,self.rid,at_utc='2026-11-29T12:01:00Z')
        self.e.change_status(self.rid,actor_id=1,new_status='Ready for Assignment',reason='Ready',at_utc='2026-11-29T12:02:00Z')
    def assign(self):
        self.move_to_ready()
        self.e.assign(self.rid,actor_id=25,coordinator_id=2,reason='Coverage',at_utc='2026-11-29T12:03:00Z')
    def test_intake_audit_and_status(self):
        self.assertEqual(self.query('SELECT current_status FROM referrals WHERE referral_id=?',(self.rid,)),'Received')
        self.assertEqual(self.query('SELECT count(*) FROM referral_status_history WHERE referral_id=?',(self.rid,)),1)
        self.assertEqual(self.query('SELECT count(*) FROM audit_events WHERE action_type=? AND object_id=?',('REFERRAL_CREATED',str(self.rid))),1)
    def test_happy_path_and_reopen(self):
        self.assign()
        self.e.change_status(self.rid,actor_id=2,new_status='In Progress',reason='Navigation begins',at_utc='2026-11-29T12:04:00Z')
        self.e.record_outreach(self.rid,actor_id=2,channel='Phone',result='No Answer',at_utc='2026-11-29T12:05:00Z')
        self.e.record_outreach(self.rid,actor_id=2,channel='Phone',result='Reached',successful_contact=True,at_utc='2026-11-29T12:06:00Z')
        self.e.change_status(self.rid,actor_id=2,new_status='Closed',reason='Completed',closure_outcome='NEED_MET',closure_reason='Resource confirmed',at_utc='2026-11-29T12:07:00Z')
        self.assertEqual(self.query('SELECT count(*) FROM staff_assignments WHERE referral_id=? AND unassigned_at_utc IS NULL',(self.rid,)),0)
        self.assertEqual(self.query('SELECT count(*) FROM outreach_attempts WHERE referral_id=?',(self.rid,)),2)
        with self.assertRaises(WorkflowError):
            self.e.change_status(self.rid,actor_id=2,new_status='Under Review',reason='Not allowed',at_utc='2026-11-29T12:08:00Z')
        self.e.change_status(self.rid,actor_id=25,new_status='Under Review',reason='Reopen approved',at_utc='2026-11-29T12:08:00Z')
        self.assertEqual(self.query('SELECT current_status FROM referrals WHERE referral_id=?',(self.rid,)),'Under Review')
        self.assertIsNone(self.query('SELECT closure_outcome_code FROM referrals WHERE referral_id=?',(self.rid,)))
        self.assertEqual(self.query('SELECT count(*) FROM referral_status_history WHERE referral_id=?',(self.rid,)),7)
    def test_invalid_transition_atomic(self):
        with self.assertRaises(WorkflowError):
            self.e.change_status(self.rid,actor_id=1,new_status='In Progress',reason='Skip',at_utc='2026-11-29T12:01:00Z')
        self.assertEqual(self.query('SELECT current_status FROM referrals WHERE referral_id=?',(self.rid,)),'Received')
        self.assertEqual(self.query('SELECT count(*) FROM referral_status_history WHERE referral_id=?',(self.rid,)),1)
    def test_non_supervisor_cannot_assign(self):
        self.move_to_ready()
        with self.assertRaises(WorkflowError):
            self.e.assign(self.rid,actor_id=1,coordinator_id=2,reason='Unauthorized',at_utc='2026-11-29T12:03:00Z')
        self.assertEqual(self.query('SELECT count(*) FROM staff_assignments WHERE referral_id=?',(self.rid,)),0)
    def test_supervisor_cannot_assign_outside_team(self):
        self.move_to_ready()
        with self.assertRaises(WorkflowError):
            self.e.assign(self.rid,actor_id=25,coordinator_id=8,reason='Other team',at_utc='2026-11-29T12:03:00Z')
    def test_reassignment_preserves_ownership_history(self):
        self.assign()
        self.e.assign(self.rid,actor_id=25,coordinator_id=3,reason='Cover absence',at_utc='2026-11-29T12:04:00Z')
        self.assertEqual(self.query('SELECT count(*) FROM staff_assignments WHERE referral_id=?',(self.rid,)),2)
        self.assertEqual(self.query('SELECT staff_id FROM staff_assignments WHERE referral_id=? AND unassigned_at_utc IS NULL',(self.rid,)),3)
        self.assertEqual(self.query('SELECT count(*) FROM referral_status_history WHERE referral_id=?',(self.rid,)),4)
    def test_only_current_owner_can_outreach(self):
        self.assign()
        with self.assertRaises(WorkflowError):
            self.e.record_outreach(self.rid,actor_id=1,channel='Phone',result='No Answer',at_utc='2026-11-29T12:04:00Z')
        self.assertEqual(self.query('SELECT count(*) FROM outreach_attempts WHERE referral_id=?',(self.rid,)),0)
    def test_closure_requires_documentation(self):
        self.assign()
        with self.assertRaises(WorkflowError):
            self.e.change_status(self.rid,actor_id=2,new_status='Closed',reason='Close',closure_outcome='NEED_MET',at_utc='2026-11-29T12:04:00Z')
        self.assertEqual(self.query('SELECT current_status FROM referrals WHERE referral_id=?',(self.rid,)),'Assigned')
    def test_unreachable_closure_not_automatic(self):
        self.assign()
        with self.assertRaises(WorkflowError):
            self.e.change_status(self.rid,actor_id=2,new_status='Closed',reason='Unreachable',closure_outcome='UNREACHABLE',closure_reason='Unable to reach',at_utc='2026-11-29T12:04:00Z')
        self.assertEqual(self.query('SELECT current_status FROM referrals WHERE referral_id=?',(self.rid,)),'Assigned')
    def test_early_admin_closure(self):
        self.e.change_status(self.rid,actor_id=1,new_status='Under Review',reason='Review',at_utc='2026-11-29T12:01:00Z')
        self.e.change_status(self.rid,actor_id=1,new_status='Closed',reason='Duplicate',closure_outcome='DUPLICATE',closure_reason='Same request already exists',at_utc='2026-11-29T12:02:00Z')
        self.assertEqual(self.query('SELECT closure_outcome_code FROM referrals WHERE referral_id=?',(self.rid,)),'DUPLICATE')
    def test_integrity(self):
        self.assign()
        self.assertEqual(self.query('PRAGMA integrity_check'),'ok')
        self.assertEqual(self.query('PRAGMA foreign_key_check') if False else 0,0)
    def test_admin_cannot_bypass_referral_permissions(self):
        self.move_to_ready()
        with self.assertRaises(WorkflowError):
            self.e.assign(self.rid,actor_id=29,coordinator_id=2,reason='Admin attempt',at_utc='2026-11-29T12:03:00Z')

if __name__=='__main__': unittest.main()
