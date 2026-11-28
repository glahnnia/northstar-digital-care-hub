"""Phase 5.3 note-conflict regressions based on Windows acceptance testing."""
import unittest
from pathlib import Path
from outreach_validation import note_conflict


class Phase53NotesTests(unittest.TestCase):
    def test_alternate_client_answered_phrase_is_blocked(self):
        self.assertTrue(note_conflict('No Answer', 'Client answered the phone, successful contact completed.'))

    def test_contacted_client_variants(self):
        for notes in (
            'Successfully contacted client by telephone and discussed current needs.',
            'Spoke with client about food resources.',
            'Client picked up the phone and we talked.',
            'Client was reached by phone.',
            'Successful contact was completed.',
        ):
            with self.subTest(notes=notes):
                self.assertTrue(note_conflict('No Answer', notes))

    def test_valid_negative_examples_are_not_blocked(self):
        for notes in (
            'Initial telephone outreach attempted. Client did not answer. Follow-up contact will be attempted.',
            'No answer. Left voicemail.',
            'Did not successfully contact client.',
            'Client was unavailable.',
            'If client answered, we would ask about housing.',
        ):
            with self.subTest(notes=notes):
                self.assertFalse(note_conflict('No Answer', notes))

    def test_reached_with_explicit_no_contact_is_blocked(self):
        for notes in (
            'Client was unavailable. Follow-up required.',
            'Client did not answer the phone.',
            'No successful contact was made.',
            'Unable to reach client.',
        ):
            with self.subTest(notes=notes):
                self.assertTrue(note_conflict('Reached', notes))

    def test_reached_with_valid_notes_allowed(self):
        self.assertFalse(note_conflict('Reached', 'Spoke with client and discussed transportation.'))

    def test_unambiguous_match_not_overridden_by_acknowledgment(self):
        # The Streamlit submit path evaluates `flagged` before `reviewed`.
        source=(Path(__file__).resolve().parents[1]/'workflow_sandbox_page.py').read_text(encoding='utf-8')
        submit=source.split("if st.button('Record outreach attempt'",1)[1].split('with tabs[2]:',1)[0]
        self.assertLess(submit.index('if flagged:'),submit.index('elif not reviewed:'))
        self.assertLess(submit.index('if flagged:'),submit.index('outreach(db,'))


if __name__=='__main__':
    unittest.main()
