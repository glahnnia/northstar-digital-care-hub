"""End-to-end isolated intake, needs documentation, triage and readiness tests."""
import shutil
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import sqlite3

import workflow_sandbox as ws
from workflow.referral_engine import WorkflowError

class NewReferralFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.patcher=patch.object(ws,'WORKSPACE_ROOT',Path(self.tmp.name))
        self.patcher.start()
        self.db=ws.create_workspace(ws.new_token())
        self.rid,self.code=ws.create_training_referral(self.db,actor_id=1,action_index=1)

    def tearDown(self):
        self.patcher.stop()
        self.tmp.cleanup()

    def sql(self,statement,params=()):
        with closing(sqlite3.connect(self.db)) as con:
            return con.execute(statement,params).fetchone()[0]

    def test_missing_needs_and_priority_prevent_ready(self):
        ws.transition_referral(self.db,self.rid,actor_id=1,to_status='Under Review',
                               reason='Start review',action_index=2)
        with self.assertRaisesRegex(WorkflowError,'Document at least one'):
            ws.transition_referral(self.db,self.rid,actor_id=1,to_status='Ready for Assignment',
                                   reason='Premature transition',action_index=3)
        self.assertEqual(self.sql('SELECT current_status FROM referrals WHERE referral_id=?',(self.rid,)),
                         'Under Review')
        self.assertEqual(ws.integrity(self.db),('ok',[]))

    def test_full_new_referral_flow(self):
        self.assertTrue(any(r['referral_id']==self.rid for r in ws.referrals(self.db)))
        need_id=ws.record_need(self.db,self.rid,actor_id=1,category_code='FOOD',
                               notes='Synthetic food access concern',safety_flag=False,action_index=2)
        self.assertGreater(need_id,0)
        self.assertEqual(len(ws.documented_needs(self.db,self.rid)),1)
        with self.assertRaisesRegex(WorkflowError,'Confirm a current priority'):
            ws.transition_referral(self.db,self.rid,actor_id=1,to_status='Under Review',
                                   reason='Start review',action_index=3)
            ws.transition_referral(self.db,self.rid,actor_id=1,to_status='Ready for Assignment',
                                   reason='No confirmed priority',action_index=3)
        assessment_id, result=ws.request_priority(self.db,self.rid,actor_id=1,
                                                  information_only=False,action_index=4)
        self.assertEqual(result.priority,'Standard')
        confirmed=ws.confirm_priority(self.db,assessment_id,actor_id=1,
                                      confirmed_priority='Standard',override_reason=None,action_index=5)
        self.assertGreater(confirmed,assessment_id)
        self.assertEqual(ws.latest_priority_assessment(self.db,self.rid)['confirmed_priority'],'Standard')
        ws.transition_referral(self.db,self.rid,actor_id=1,to_status='Ready for Assignment',
                               reason='Needs documented and priority confirmed',action_index=6)
        self.assertEqual(self.sql('SELECT current_status FROM referrals WHERE referral_id=?',(self.rid,)),
                         'Ready for Assignment')
        self.assertEqual(ws.integrity(self.db),('ok',[]))

    def test_new_need_invalidates_previous_priority_confirmation(self):
        ws.record_need(self.db,self.rid,actor_id=1,category_code='FOOD',
                       notes='First need',safety_flag=False,action_index=2)
        assessment,_=ws.request_priority(self.db,self.rid,actor_id=1,
                                         information_only=False,action_index=3)
        ws.confirm_priority(self.db,assessment,actor_id=1,
                            confirmed_priority='Standard',override_reason=None,action_index=4)
        ws.record_need(self.db,self.rid,actor_id=1,category_code='TRANSPORT',
                       notes='Additional need',safety_flag=False,action_index=5)
        ws.transition_referral(self.db,self.rid,actor_id=1,to_status='Under Review',
                               reason='Review',action_index=6)
        with self.assertRaisesRegex(WorkflowError,'Referral needs changed'):
            ws.transition_referral(self.db,self.rid,actor_id=1,to_status='Ready for Assignment',
                                   reason='Stale priority',action_index=7)

    def test_need_rejects_unrelated_actor(self):
        with self.assertRaises(WorkflowError):
            ws.record_need(self.db,self.rid,actor_id=8,category_code='FOOD',
                           notes='Unauthorized',safety_flag=False,action_index=2)
        self.assertEqual(len(ws.documented_needs(self.db,self.rid)),0)

    def test_need_rejects_missing_notes(self):
        with self.assertRaisesRegex(WorkflowError,'Describe'):
            ws.record_need(self.db,self.rid,actor_id=1,category_code='FOOD',
                           notes=' ',safety_flag=False,action_index=2)

    def test_confirm_rejects_override_without_reason(self):
        ws.record_need(self.db,self.rid,actor_id=1,category_code='FOOD',
                       notes='Synthetic need',safety_flag=False,action_index=2)
        assessment_id,_=ws.request_priority(self.db,self.rid,actor_id=1,
                                             information_only=False,action_index=3)
        with self.assertRaisesRegex(WorkflowError,'Override requires explanation'):
            ws.confirm_priority(self.db,assessment_id,actor_id=1,confirmed_priority='Routine',
                                override_reason=None,action_index=4)
        self.assertIsNone(ws.latest_priority_assessment(self.db,self.rid)['confirmed_priority'])

    def test_need_and_priority_changes_stay_in_sandbox(self):
        with closing(sqlite3.connect(f"file:{ws.DEFAULT_DB.resolve()}?mode=ro",uri=True)) as source:
            original=source.execute('SELECT COUNT(*) FROM referrals').fetchone()[0]
        ws.record_need(self.db,self.rid,actor_id=1,category_code='TRANSPORT',
                       notes='Transportation access',safety_flag=False,action_index=2)
        ws.request_priority(self.db,self.rid,actor_id=1,information_only=False,action_index=3)
        with closing(sqlite3.connect(f"file:{ws.DEFAULT_DB.resolve()}?mode=ro",uri=True)) as source:
            self.assertEqual(source.execute('SELECT COUNT(*) FROM referrals').fetchone()[0],original)


if __name__=='__main__':
    unittest.main()
