"""Regression tests for closure outcome and structured outreach note validation."""
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest

from outreach_validation import classify_contact_notes, note_conflict
from workflow.referral_engine import ReferralEngine, WorkflowError
from tests.referral_fixtures import prepare_referral

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'database/northstar_care_hub.sqlite'


class NoteClassificationTests(unittest.TestCase):
    def test_known_contact_contradictions(self):
        examples = (
            ('No Answer', 'Talked to client, all set'),
            ('No Answer', 'Client answered the phone, successful contact completed.'),
            ('Reached', 'Call went to voicemail'),
            ('Reached', 'Client did not answer the phone.'),
        )
        for result, notes in examples:
            with self.subTest(result=result, notes=notes):
                self.assertEqual(classify_contact_notes(result, notes), 'block')
                self.assertTrue(note_conflict(result, notes))

    def test_landlord_nonresponse_is_not_client_noncontact(self):
        self.assertEqual(classify_contact_notes('Reached', 'Client reports no response from landlord.'), 'ok')

    def test_multiple_attempts_requires_explanation_not_hard_block(self):
        notes = 'No answer on first try; client called back and we spoke.'
        self.assertEqual(classify_contact_notes('Reached', notes), 'review')
        self.assertFalse(note_conflict('Reached', notes))

    def test_prior_negative_note_not_confused_with_positive_outcome(self):
        self.assertEqual(classify_contact_notes('Reached', 'Spoke with client about housing.'), 'ok')


class WorkflowRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / 'sandbox.sqlite'
        shutil.copy2(SOURCE, self.db)
        self.engine = ReferralEngine(self.db)
        self.rid = self.engine.create_referral(actor_id=1, referral_code='NS-ROUND1-TEST',
                                              client_id=1, department_id=1, location_id=1,
                                              received_at_utc='2026-11-29T12:00:00Z', reason='Regression fixture')
        self.engine.change_status(self.rid, actor_id=1, new_status='Under Review',
                                  reason='Review', at_utc='2026-11-29T12:01:00Z')
        prepare_referral(self.db, self.rid, at_utc='2026-11-29T12:01:00Z')
        self.engine.change_status(self.rid, actor_id=1, new_status='Ready for Assignment',
                                  reason='Ready', at_utc='2026-11-29T12:02:00Z')
        self.engine.assign(self.rid, actor_id=25, coordinator_id=2,
                           reason='Test assignment', at_utc='2026-11-29T12:03:00Z')
        self.engine.change_status(self.rid, actor_id=2, new_status='In Progress',
                                  reason='Started', at_utc='2026-11-29T12:04:00Z')

    def tearDown(self):
        self.temp.cleanup()

    def sql(self, statement, params=()):
        with closing(sqlite3.connect(self.db)) as con:
            return con.execute(statement, params).fetchone()[0]

    def test_partial_closure_with_valid_database_code(self):
        code = Path(ROOT / 'workflow_sandbox_page.py').read_text(encoding='utf-8')
        self.assertIn("'PARTIALLY_MET'", code)
        self.assertNotIn("'PARTIAL'", code)
        self.engine.change_status(self.rid, actor_id=2, new_status='Closed', reason='Partial service',
                                  closure_outcome='PARTIALLY_MET', closure_reason='Some needs remain',
                                  at_utc='2026-11-29T12:05:00Z')
        self.assertEqual(self.sql('SELECT closure_outcome_code FROM referrals WHERE referral_id=?', (self.rid,)),
                         'PARTIALLY_MET')
        self.assertEqual(self.sql('PRAGMA integrity_check'), 'ok')

    def test_direct_engine_rejects_explicit_contradiction(self):
        with self.assertRaisesRegex(WorkflowError, 'contradict'):
            self.engine.record_outreach(self.rid, actor_id=2, channel='Phone', result='No Answer',
                                        notes='Talked to client, all set', at_utc='2026-11-29T12:05:00Z')
        self.assertEqual(self.sql('SELECT COUNT(*) FROM outreach_attempts WHERE referral_id=?', (self.rid,)), 0)

    def test_mixed_notes_require_review_reason_and_audit_it(self):
        notes = 'No answer on first try; client called back and we spoke.'
        with self.assertRaisesRegex(WorkflowError, 'review reason'):
            self.engine.record_outreach(self.rid, actor_id=2, channel='Phone', result='Reached',
                                        successful_contact=True, notes=notes,
                                        at_utc='2026-11-29T12:05:00Z')
        self.engine.record_outreach(self.rid, actor_id=2, channel='Phone', result='Reached',
                                    successful_contact=True, notes=notes,
                                    review_reason='Initial call missed; subsequent callback reached client',
                                    at_utc='2026-11-29T12:05:00Z')
        self.assertEqual(self.sql('SELECT COUNT(*) FROM outreach_attempts WHERE referral_id=?',(self.rid,)), 1)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM audit_events WHERE reason LIKE 'Mixed-contact review:%'"), 1)

    def test_nonclient_no_response_is_saved(self):
        self.engine.record_outreach(self.rid, actor_id=2, channel='Phone', result='Reached',
                                    successful_contact=True, notes='Client reports no response from landlord.',
                                    at_utc='2026-11-29T12:05:00Z')
        self.assertEqual(self.sql('SELECT COUNT(*) FROM outreach_attempts WHERE referral_id=?', (self.rid,)), 1)


if __name__ == '__main__':
    unittest.main()
