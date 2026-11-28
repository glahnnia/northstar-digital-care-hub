"""Synthetic-only priority engine tests; reference DB is never mutated."""
from contextlib import closing
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from workflow.triage_engine import TriageEngine, WorkflowError

ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'database/northstar_care_hub.sqlite'
T0='2026-11-29T12:00:00Z'
T1='2026-11-29T12:01:00Z'
T2='2026-11-29T12:02:00Z'
T3='2026-11-29T12:03:00Z'
T4='2026-11-29T12:04:00Z'

class TriageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=Path(self.tmp.name)/'run.sqlite'
        shutil.copy2(SRC,self.db)
        self.eng=TriageEngine(self.db)
        self.rid=self.eng.create_referral(actor_id=1,referral_code='NS-TRI-TEST',client_id=1,department_id=1,
                                          location_id=1,received_at_utc=T0)
    def tearDown(self): self.tmp.cleanup()
    def sql(self,sql,params=()):
        with closing(sqlite3.connect(self.db)) as con, con: return con.execute(sql,params).fetchall()
    def add(self,category='FOOD',deadline=None,safety=0,at=T0):
        with closing(sqlite3.connect(self.db)) as c, c:
            c.execute('INSERT INTO referral_needs (referral_id,category_code,reported_at_utc,deadline_at_utc,safety_flag,urgency_notes) VALUES (?,?,?,?,?,?)',
                      (self.rid,category,at,deadline,safety,'Synthetic structured triage test'))
            return c.execute('SELECT last_insert_rowid()').fetchone()[0]
    def recommend(self,at=T1,**kwargs):
        return self.eng.recommend(self.rid,actor_id=1,at_utc=at,**kwargs)
    def test_no_needs_flags_review_not_routine(self):
        id_,rec=self.recommend()
        self.assertIsNone(rec.priority)
        self.assertTrue(rec.needs_review)
        self.assertEqual(self.sql('SELECT recommended_priority FROM priority_assessments WHERE assessment_id=?',(id_,))[0][0],None)
    def test_multiple_needs_highest_priority(self):
        self.add('FOOD'); self.add('UTILITIES','2026-11-30T10:00:00Z'); self.add('CAREGIVER')
        id_,rec=self.recommend()
        self.assertEqual(rec.priority,'High')
        self.assertIn('TRI-06',rec.applied_rules)
        self.assertEqual(len(self.sql('SELECT * FROM priority_assessment_needs WHERE assessment_id=?',(id_,))),3)
    def test_immediate_safety_beats_info_only_and_requires_review(self):
        self.add('FOOD',safety=1)
        id_,rec=self.recommend(information_only=True)
        self.assertEqual(rec.priority,'Critical')
        self.assertTrue(rec.needs_review)
        self.assertIn('TRI-01',rec.applied_rules)
    def test_standard_and_routine_are_distinct(self):
        self.add('TRANSPORT')
        id_,rec=self.recommend()
        self.assertEqual(rec.priority,'Standard')
        id2,rec2=self.recommend(at=T2,information_only=True)
        self.assertEqual(rec2.priority,'Routine')
    def test_overdue_deadline_is_high(self):
        self.add('HOUSING',deadline='2026-11-29T12:00:30Z')
        self.assertEqual(self.recommend()[1].priority,'High')
    def test_non_critical_standard_confirmation_updates_live_priority(self):
        self.add('FOOD'); aid,_=self.recommend()
        confirmed=self.eng.confirm(aid,actor_id=1,confirmed_priority='Standard',at_utc=T2)
        self.assertNotEqual(confirmed,aid)
        self.assertEqual(self.sql('SELECT current_priority FROM referrals WHERE referral_id=?',(self.rid,))[0][0],'Standard')
        self.assertEqual(self.sql('SELECT confirmed_priority FROM priority_assessments WHERE assessment_id=?',(aid,))[0][0],None)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM priority_assessments WHERE referral_id=?',(self.rid,))[0][0],2)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM audit_events WHERE action_type="PRIORITY_CONFIRMED" AND object_id=?',(str(confirmed),))[0][0],1)
    def test_override_requires_reason(self):
        self.add('FOOD'); aid,_=self.recommend()
        with self.assertRaises(WorkflowError):
            self.eng.confirm(aid,actor_id=1,confirmed_priority='High',at_utc=T2)
        self.assertIsNone(self.sql('SELECT current_priority FROM referrals WHERE referral_id=?',(self.rid,))[0][0])
        confirmed=self.eng.confirm(aid,actor_id=1,confirmed_priority='High',at_utc=T2,override_reason='Documented time-sensitive issue')
        self.assertEqual(self.sql('SELECT override_reason FROM priority_assessments WHERE assessment_id=?',(confirmed,))[0][0],'Documented time-sensitive issue')
    def test_critical_downgrade_supervisor_only(self):
        self.add('FOOD',safety=1); aid,_=self.recommend()
        with self.assertRaises(WorkflowError):
            self.eng.confirm(aid,actor_id=1,confirmed_priority='High',at_utc=T2,override_reason='Review')
        confirmed=self.eng.confirm(aid,actor_id=25,confirmed_priority='High',at_utc=T2,override_reason='Safety flag entered in error; supervisor verified')
        self.assertEqual(self.sql('SELECT confirmed_priority FROM priority_assessments WHERE assessment_id=?',(confirmed,))[0][0],'High')
    def test_missing_info_requires_supervisor_confirmation(self):
        aid,_=self.recommend()
        with self.assertRaises(WorkflowError):
            self.eng.confirm(aid,actor_id=1,confirmed_priority='Standard',at_utc=T2,override_reason='Reviewed')
        self.eng.confirm(aid,actor_id=25,confirmed_priority='Standard',at_utc=T2,override_reason='Verified source documentation')
    def test_stale_assessment_is_rejected(self):
        self.add('FOOD')
        old,_=self.recommend()
        new,_=self.recommend(at=T2)
        with self.assertRaises(WorkflowError):
            self.eng.confirm(old,actor_id=1,confirmed_priority='Standard',at_utc=T3)
        self.eng.confirm(new,actor_id=1,confirmed_priority='Standard',at_utc=T3)
    def test_changed_needs_requires_reassessment(self):
        self.add('FOOD'); aid,_=self.recommend()
        self.add('CAREGIVER',at=T1)
        with self.assertRaises(WorkflowError):
            self.eng.confirm(aid,actor_id=1,confirmed_priority='Standard',at_utc=T2)
    def test_outside_scope_fails_without_history(self):
        self.add('FOOD')
        with self.assertRaises(WorkflowError):
            self.eng.recommend(self.rid,actor_id=2,at_utc=T1)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM priority_assessments WHERE referral_id=?',(self.rid,))[0][0],0)
    def test_history_is_append_only(self):
        self.add('FOOD'); aid,_=self.recommend()
        self.eng.confirm(aid,actor_id=1,confirmed_priority='Standard',at_utc=T2)
        with self.assertRaises(sqlite3.IntegrityError):
            with closing(sqlite3.connect(self.db)) as c, c:
                c.execute('UPDATE priority_assessments SET recommended_priority="High" WHERE assessment_id=?',(aid,))
    def test_same_need_id_changed_safety_flag_rejected(self):
        nid=self.add('FOOD'); aid,_=self.recommend()
        with closing(sqlite3.connect(self.db)) as c, c:
            c.execute('UPDATE referral_needs SET safety_flag=1 WHERE need_id=?',(nid,))
        with self.assertRaises(WorkflowError):
            self.eng.confirm(aid,actor_id=1,confirmed_priority='Standard',at_utc=T2)

    def test_reassessment_preserves_previous_confirmed_priority(self):
        nid=self.add('FOOD'); aid,_=self.recommend()
        confirmed=self.eng.confirm(aid,actor_id=1,confirmed_priority='Standard',at_utc=T2)
        with closing(sqlite3.connect(self.db)) as c, c:
            c.execute('UPDATE referral_needs SET safety_flag=1 WHERE need_id=?',(nid,))
        new,rec=self.recommend(at=T3)
        self.assertEqual(rec.priority,'Critical')
        self.eng.confirm(new,actor_id=25,confirmed_priority='Critical',at_utc=T4)
        self.assertEqual(self.sql('SELECT current_priority FROM referrals WHERE referral_id=?',(self.rid,))[0][0],'Critical')
        self.assertEqual(self.sql('SELECT confirmed_priority FROM priority_assessments WHERE assessment_id=?',(confirmed,))[0][0],'Standard')

    def test_duplicate_confirmation_is_rejected(self):
        self.add('FOOD'); aid,_=self.recommend()
        self.eng.confirm(aid,actor_id=1,confirmed_priority='Standard',at_utc=T2)
        with self.assertRaises(WorkflowError):
            self.eng.confirm(aid,actor_id=1,confirmed_priority='Standard',at_utc=T3)

    def test_reference_database_unchanged_by_tests(self):
        self.assertEqual(len(self.sql('PRAGMA foreign_key_check')),0)
        self.assertEqual(self.sql('PRAGMA integrity_check')[0][0],'ok')

if __name__=='__main__': unittest.main()
