"""Phase 5 ESC-VAL-001 regression checks, always on a disposable SQLite copy."""
from contextlib import closing
import sqlite3
import shutil
import tempfile
import unittest
from pathlib import Path
from workflow.sla_escalation_engine import EscalationEngine, WorkflowError

BASE=Path(__file__).resolve().parents[1] / 'database' / 'northstar_care_hub.sqlite'
T='2026-11-29T12:30:00Z'


class EscalationScopeTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory(prefix='northstar_review_fix_')
        self.db=Path(self.dir.name)/'sandbox.sqlite'
        shutil.copy2(BASE,self.db)
        self.esc=EscalationEngine(self.db)

    def tearDown(self):
        self.dir.cleanup()

    def test_mismatch_is_reported(self):
        d=self.esc.reviewer_scope(700,at_utc=T)
        self.assertEqual((d['reviewer_id'],d['owner_staff_id'],d['expected_supervisor_id'],d['valid']), (26,18,27,False))

    def test_out_of_scope_actor_cannot_reassign(self):
        with self.assertRaisesRegex(WorkflowError,'outside actor scope'):
            self.esc.reassign_reviewer(700,actor_id=26,new_reviewer_id=27,reason='Correct mismatch',at_utc=T)

    def test_out_of_scope_replacement_is_rejected(self):
        with self.assertRaisesRegex(WorkflowError,'Replacement reviewer outside referral scope'):
            self.esc.reassign_reviewer(700,actor_id=27,new_reviewer_id=26,reason='Incorrect reassignment',at_utc=T)

    def test_reason_is_required(self):
        with self.assertRaisesRegex(WorkflowError,'reason required'):
            self.esc.reassign_reviewer(700,actor_id=27,new_reviewer_id=27,reason='',at_utc=T)

    def test_atomic_reviewer_reassignment_preserves_referral_and_history(self):
        with closing(sqlite3.connect(self.db)) as c, c:
            before_ref=c.execute('SELECT current_status FROM referrals WHERE referral_id=2987').fetchone()[0]
            count_before=c.execute('SELECT count(*) FROM escalation_events WHERE escalation_id=700').fetchone()[0]
        self.assertEqual(self.esc.reassign_reviewer(700,actor_id=27,new_reviewer_id=27,
            reason='ESC-VAL-001 reviewer correction',at_utc=T),27)
        d=self.esc.reviewer_scope(700,at_utc='2026-11-29T12:31:00Z')
        self.assertTrue(d['valid'])
        self.assertEqual(d['reviewer_id'],27)
        with closing(sqlite3.connect(self.db)) as c, c:
            self.assertEqual(c.execute('SELECT current_status FROM referrals WHERE referral_id=2987').fetchone()[0],before_ref)
            self.assertEqual(c.execute('SELECT count(*) FROM escalation_events WHERE escalation_id=700').fetchone()[0],count_before+1)
            audit=c.execute("SELECT before_json,after_json,reason FROM audit_events WHERE action_type='ESCALATION_REVIEWER_REASSIGNED' AND object_id='700' ORDER BY audit_event_id DESC LIMIT 1").fetchone()
            self.assertIsNotNone(audit)
            self.assertIn('26',audit[0])
            self.assertIn('27',audit[1])
            self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(),[])

    def test_full_lifecycle_after_reassignment_referral_unchanged(self):
        self.esc.reassign_reviewer(700,actor_id=27,new_reviewer_id=27,
            reason='Correct team',at_utc='2026-11-29T12:30:00Z')
        self.assertEqual(self.esc.transition(700,actor_id=27,to_status='Under Review',
            action_taken='Case assessed',at_utc='2026-11-29T12:32:00Z'),'Under Review')
        self.assertEqual(self.esc.transition(700,actor_id=27,to_status='Action Taken',
            action_taken='Corrective plan documented',at_utc='2026-11-29T12:34:00Z'),'Action Taken')
        self.assertEqual(self.esc.transition(700,actor_id=27,to_status='Closed',
            action_taken='Completed review',closure_disposition='Resolved coordination problem',at_utc='2026-11-29T12:36:00Z'),'Closed')
        with closing(sqlite3.connect(self.db)) as c, c:
            self.assertEqual(c.execute('SELECT current_status FROM referrals WHERE referral_id=2987').fetchone()[0],'Assigned')
            self.assertEqual(c.execute('SELECT current_status FROM escalations WHERE escalation_id=700').fetchone()[0],'Closed')

    def test_other_supervisor_is_rejected_after_correction(self):
        self.esc.reassign_reviewer(700,actor_id=27,new_reviewer_id=27,reason='Fix',at_utc=T)
        with self.assertRaisesRegex(WorkflowError,'outside actor scope'):
            self.esc.transition(700,actor_id=26,to_status='Under Review',action_taken='Wrong team',at_utc='2026-11-29T12:32:00Z')

    def test_open_rejects_mismatched_assigned_reviewer(self):
        # Create a separate escalation type for this referral, free of existing duplicate.
        with self.assertRaisesRegex(WorkflowError,'Reviewer outside referral scope'):
            self.esc.open(2987,actor_id=18,code='ESC-06',severity='High',reason='Complex need',
                at_utc='2026-11-29T12:30:00Z',reviewer_id=26)

if __name__=='__main__':
    unittest.main()
