import os,sqlite3,shutil,tempfile,unittest
from datetime import datetime,timezone
from workflow.sla_escalation_engine import SLAMonitor,EscalationEngine,WorkflowError
from workflow.referral_engine import ReferralEngine
BASE=os.path.join(os.path.dirname(__file__),'..','database','northstar_care_hub.sqlite')

class Phase34Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir=tempfile.mkdtemp()
        cls.path=os.path.join(cls.dir,'test.sqlite')
        shutil.copy2(BASE,cls.path)
        cls.sla=SLAMonitor(cls.path)
        cls.esc=EscalationEngine(cls.path)
        cls.w=ReferralEngine(cls.path)
        cls.seq=0
        c=sqlite3.connect(cls.path)
        cls.cnc=c.execute("SELECT staff_id FROM staff_role_assignments WHERE role_code='CNC' LIMIT 1").fetchone()[0]
        cls.sup=c.execute("SELECT staff_id FROM staff_role_assignments WHERE role_code='SUP' LIMIT 1").fetchone()[0]
        cls.adm=c.execute("SELECT staff_id FROM staff_role_assignments WHERE role_code='ADM' LIMIT 1").fetchone()[0]
        cls.analyst=c.execute("SELECT staff_id FROM staff_role_assignments WHERE role_code='QRA' LIMIT 1").fetchone()[0]
        # Select a synthetic client and organization values from the delivered DB.
        cls.client=c.execute('select client_id from synthetic_clients limit 1').fetchone()[0]
        cls.dept=c.execute('select department_id from departments limit 1').fetchone()[0]
        cls.location=c.execute('select location_id from service_locations limit 1').fetchone()[0]
        c.close()

    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.dir)

    def ref(self,priority='High',at='2026-11-30T18:00:00Z'):
        Phase34Tests.seq+=1
        rid=self.w.create_referral(actor_id=self.cnc,referral_code=f'PH34-{self.seq:04}',client_id=self.client,
                                     department_id=self.dept,location_id=self.location,received_at_utc=at)
        c=sqlite3.connect(self.path)
        c.execute('update referrals set current_priority=? where referral_id=?',(priority,rid))
        c.commit();c.close()
        return rid

    def test_business_day_normal(self):
        rid=self.ref(at='2026-11-30T18:00:00Z') # Mon 10am PST
        oid,due=self.sla.create_obligation(rid,actor_id=self.cnc,at_utc='2026-11-30T18:01:00Z')
        self.assertEqual(due,'2026-12-02T01:00:00Z')  # Tue 5pm PST
        c=sqlite3.connect(self.path);c.row_factory=sqlite3.Row
        self.assertEqual(SLAMonitor.status(c,oid,'2026-11-30T19:00:00Z'),'On Track')
        c.close()

    def test_friday_afterhours(self):
        rid=self.ref(at='2026-12-05T03:00:00Z')  # Friday 7pm PST
        _,due=self.sla.create_obligation(rid,actor_id=self.cnc,at_utc='2026-12-05T03:01:00Z')
        self.assertEqual(due,'2026-12-09T01:00:00Z') # Tuesday 5pm PST

    def test_holiday_exclusion(self):
        rid=self.ref(at='2026-12-24T18:00:00Z')
        # The delivered calendar stops in November 2026; explicitly configure this test holiday.
        c=sqlite3.connect(self.path)
        c.execute("INSERT INTO calendar_exceptions(calendar_id,exception_date,is_open,reason) VALUES(1,'2026-12-25',0,'Test holiday closure')")
        c.commit();c.close()
        _,due=self.sla.create_obligation(rid,actor_id=self.cnc,at_utc='2026-12-24T18:01:00Z')
        self.assertEqual(due,'2026-12-29T01:00:00Z') # Mon 5pm excluding Christmas Friday

    def test_critical_clock_hours(self):
        rid=self.ref('Critical','2026-12-05T03:00:00Z')
        _,due=self.sla.create_obligation(rid,actor_id=self.cnc,at_utc='2026-12-05T03:01:00Z')
        self.assertEqual(due,'2026-12-05T05:00:00Z')

    def test_no_duplicate_obligation_and_supervisor_supersede(self):
        rid=self.ref('Standard')
        first,_=self.sla.create_obligation(rid,actor_id=self.cnc,at_utc='2026-11-30T18:01:00Z')
        with self.assertRaises(WorkflowError): self.sla.create_obligation(rid,actor_id=self.cnc,at_utc='2026-11-30T18:02:00Z')
        c=sqlite3.connect(self.path);c.execute("update referrals set current_priority='High' where referral_id=?",(rid,));c.commit();c.close()
        with self.assertRaises(WorkflowError):self.sla.create_obligation(rid,actor_id=self.cnc,at_utc='2026-11-30T18:02:00Z',supersede=True)
        new,due=self.sla.create_obligation(rid,actor_id=self.sup,at_utc='2026-11-30T18:03:00Z',supersede=True)
        self.assertNotEqual(first,new)
        c=sqlite3.connect(self.path)
        self.assertEqual(c.execute('select supersedes_obligation_id from referral_sla_obligations where obligation_id=?',(new,)).fetchone()[0],first)
        c.close()

    def test_qualifying_attempt_not_successful_conversation(self):
        rid=self.ref()
        oid,_=self.sla.create_obligation(rid,actor_id=self.cnc,at_utc='2026-11-30T18:01:00Z')
        c=sqlite3.connect(self.path)
        c.execute("INSERT INTO outreach_attempts(referral_id,staff_id,attempted_at_utc,channel,result,is_qualifying,successful_contact,notes) VALUES(?,?,?,'Phone','No Answer',1,0,'test')",(rid,self.cnc,'2026-11-30T20:00:00Z'))
        c.commit();c.close()
        self.assertEqual(self.sla.reconcile_outreach(oid,actor_id=self.cnc,at_utc='2026-11-30T21:00:00Z'),'Met')
        with self.assertRaises(WorkflowError):self.sla.reconcile_outreach(oid,actor_id=self.cnc,at_utc='2026-11-30T22:00:00Z')

    def test_late_qualifying_attempt_missed(self):
        rid=self.ref('Critical')
        oid,_=self.sla.create_obligation(rid,actor_id=self.cnc,at_utc='2026-11-30T18:01:00Z')
        c=sqlite3.connect(self.path)
        c.execute("INSERT INTO outreach_attempts(referral_id,staff_id,attempted_at_utc,channel,result,is_qualifying,successful_contact,notes) VALUES(?,?,?,'Phone','Reached',1,1,'test')",(rid,self.cnc,'2026-11-30T21:30:00Z'))
        c.commit();c.close()
        self.assertEqual(self.sla.reconcile_outreach(oid,actor_id=self.cnc,at_utc='2026-11-30T22:00:00Z'),'Missed')

    def test_missing_outreach_does_not_finalize(self):
        rid=self.ref()
        oid,_=self.sla.create_obligation(rid,actor_id=self.cnc,at_utc='2026-11-30T18:01:00Z')
        with self.assertRaises(WorkflowError):self.sla.reconcile_outreach(oid,actor_id=self.cnc,at_utc='2026-12-03T01:00:00Z')

    def test_escalation_lifecycle_preserves_referral(self):
        rid=self.ref()
        eid=self.esc.open(rid,actor_id=self.cnc,code='ESC-04',severity='High',reason='No resources',at_utc='2026-11-30T19:00:00Z')
        with self.assertRaises(WorkflowError):self.esc.open(rid,actor_id=self.cnc,code='ESC-04',severity='High',reason='duplicate',at_utc='2026-11-30T19:01:00Z')
        with self.assertRaises(WorkflowError):self.esc.transition(eid,actor_id=self.cnc,to_status='Under Review',action_taken='Review',at_utc='2026-11-30T19:02:00Z')
        with self.assertRaises(WorkflowError):self.esc.transition(eid,actor_id=self.sup,to_status='Closed',action_taken='skip',at_utc='2026-11-30T19:02:00Z')
        self.esc.transition(eid,actor_id=self.sup,to_status='Under Review',action_taken='Review',at_utc='2026-11-30T19:02:00Z')
        self.esc.transition(eid,actor_id=self.sup,to_status='Action Taken',action_taken='Alternative provider requested',at_utc='2026-11-30T19:03:00Z')
        with self.assertRaises(WorkflowError):self.esc.transition(eid,actor_id=self.adm,to_status='Closed',action_taken='Done',at_utc='2026-11-30T19:04:00Z')
        self.esc.transition(eid,actor_id=self.adm,to_status='Closed',action_taken='Alternative confirmed',closure_disposition='Resource navigation plan established',at_utc='2026-11-30T19:04:00Z')
        c=sqlite3.connect(self.path)
        self.assertEqual(c.execute('select current_status from referrals where referral_id=?',(rid,)).fetchone()[0],'Received')
        self.assertEqual(c.execute('select count(*) from escalation_events where escalation_id=?',(eid,)).fetchone()[0],4)
        c.close()

    def test_readonly_trigger_review_and_no_automatic_closure(self):
        rid=self.ref('Critical')
        c=sqlite3.connect(self.path)
        c.execute("INSERT INTO referral_needs(referral_id,category_code,reported_at_utc,safety_flag,is_active) VALUES(?,(SELECT category_code FROM service_categories LIMIT 1),?,1,1)",(rid,'2026-11-30T18:01:00Z'))
        c.commit();c.close()
        self.assertIn('ESC-01',self.esc.evaluate_triggers(rid,as_of_utc='2026-11-30T19:00:00Z'))
        c=sqlite3.connect(self.path)
        self.assertEqual(c.execute('SELECT count(*) FROM escalations WHERE referral_id=?',(rid,)).fetchone()[0],0)
        c.close()


    def test_three_attempts_two_local_business_days(self):
        rid=self.ref()
        c=sqlite3.connect(self.path)
        for at in ('2026-11-30T18:00:00Z','2026-11-30T20:00:00Z','2026-12-01T18:00:00Z'):
            c.execute("INSERT INTO outreach_attempts(referral_id,staff_id,attempted_at_utc,channel,result,is_qualifying,successful_contact,notes) VALUES(?,?,?,'Phone','No Answer',1,0,'test')",(rid,self.cnc,at))
        c.commit();c.close()
        self.assertIn('ESC-03',self.esc.evaluate_triggers(rid,as_of_utc='2026-12-01T19:00:00Z'))
        c=sqlite3.connect(self.path)
        self.assertEqual(c.execute('SELECT current_status FROM referrals WHERE referral_id=?',(rid,)).fetchone()[0],'Received')
        c.close()

    def test_overdue_without_qualifying_attempt(self):
        rid=self.ref('Critical')
        self.sla.create_obligation(rid,actor_id=self.cnc,at_utc='2026-11-30T18:01:00Z')
        self.assertIn('ESC-02',self.esc.evaluate_triggers(rid,as_of_utc='2026-11-30T21:00:00Z'))

    def test_early_outreach_not_counted(self):
        rid=self.ref('Critical')
        oid,_=self.sla.create_obligation(rid,actor_id=self.cnc,at_utc='2026-11-30T18:01:00Z')
        c=sqlite3.connect(self.path)
        c.execute("INSERT INTO outreach_attempts(referral_id,staff_id,attempted_at_utc,channel,result,is_qualifying,successful_contact,notes) VALUES(?,?,?,'Phone','Reached',1,1,'test')",(rid,self.cnc,'2026-11-30T17:00:00Z'))
        c.commit();c.close()
        with self.assertRaises(WorkflowError):self.sla.reconcile_outreach(oid,actor_id=self.cnc,at_utc='2026-11-30T19:00:00Z')

    def test_analyst_cannot_open_escalation(self):
        rid=self.ref()
        with self.assertRaises(WorkflowError):
            self.esc.open(rid,actor_id=self.analyst,code='ESC-04',severity='High',reason='No resources',at_utc='2026-11-30T19:00:00Z')

if __name__=='__main__': unittest.main()
