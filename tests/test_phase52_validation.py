"""Phase 5.2 structured outreach, free-text review, and identifier checks."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import workflow_sandbox as ws
from workflow.referral_engine import ReferralEngine, WorkflowError
from tests.referral_fixtures import prepare_referral
from outreach_validation import _options, note_conflict

class Phase52Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.patch=patch.object(ws,'WORKSPACE_ROOT',Path(self.temp.name))
        self.patch.start()
        self.db=ws.create_workspace(ws.new_token())
        self.rid,_=ws.create_training_referral(self.db,actor_id=1,action_index=1)
        ws.transition_referral(self.db,self.rid,actor_id=1,to_status='Under Review',reason='Review',action_index=2)
        prepare_referral(self.db,self.rid,at_utc=ws.sandbox_time(2))
        ws.transition_referral(self.db,self.rid,actor_id=1,to_status='Ready for Assignment',reason='Ready',action_index=3)
        ReferralEngine(self.db).assign(self.rid,actor_id=25,coordinator_id=2,reason='Test assignment',at_utc=ws.sandbox_time(4))
    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def record(self, result, flag):
        return ws.outreach(self.db,self.rid,actor_id=2,channel='Phone',result=result,
                           successful_contact=flag,notes='Synthetic outreach note',action_index=5)

    def test_reject_reached_without_success(self):
        with self.assertRaisesRegex(WorkflowError,'Reached must'):
            self.record('Reached',False)

    def test_reject_no_answer_with_success(self):
        with self.assertRaisesRegex(WorkflowError,'Unsuccessful result'):
            self.record('No Answer',True)

    def test_reject_voicemail_and_undeliverable_with_success(self):
        for result in ('Voicemail','Undeliverable'):
            with self.subTest(result=result),self.assertRaises(WorkflowError):
                self.record(result,True)

    def test_permitted_outcomes(self):
        for result,flag in (('Reached',True),('No Answer',False),('Declined',False),('Declined',True)):
            with self.subTest(result=result,flag=flag):
                self.assertIsInstance(self.record(result,flag),int)

    def test_rejections_do_not_create_outreach(self):
        with self.assertRaises(WorkflowError):
            self.record('No Answer',True)
        with closing(sqlite3.connect(self.db)) as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM outreach_attempts WHERE referral_id=?',(self.rid,)).fetchone()[0],0)

    def test_flag_obvious_note_contradictions(self):
        self.assertTrue(note_conflict('Reached','Client was unavailable. Follow-up contact required.'))
        self.assertTrue(note_conflict('No Answer','Successfully contacted client by phone.'))
        self.assertFalse(note_conflict('Reached','Spoke with client; follow-up required.'))

    def test_options_show_both_identifiers(self):
        item=ws.referrals(self.db,limit=1)[0]
        label=next(iter(_options([item])))
        self.assertIn(item['referral_code'],label)
        self.assertIn(f"ID {item['referral_id']}",label)

if __name__=='__main__': unittest.main()
