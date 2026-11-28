"""Deterministic, fully synthetic Northstar Digital Care Hub seed generator.

Run from the package root: python scripts/generate_synthetic_data.py
Rebuilds database/northstar_care_hub.sqlite from database/schema.sql.
This is a data *simulation*, not the Phase 3 production workflow engine.
"""
from __future__ import annotations
import json, random, sqlite3
from datetime import date, datetime, timedelta, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from collections import Counter

BASE = Path(__file__).resolve().parents[1]
DB = BASE / 'database' / 'northstar_care_hub.sqlite'
SCHEMA = BASE / 'database' / 'schema.sql'
REPORT = BASE / 'data' / 'synthetic_data_summary.json'
RNG = random.Random(20261128)
UTC = timezone.utc
LOCAL = ZoneInfo('America/Los_Angeles')  # Fictional Northstar organization calendar
AS_OF = datetime(2026, 11, 15, 23, 59, tzinfo=UTC)
START = datetime(2025, 11, 1, tzinfo=UTC)
END = datetime(2026, 10, 31, 23, 59, tzinfo=UTC)
HOLS = {date(2025,11,27), date(2025,12,25), date(2026,1,1), date(2026,1,19),
        date(2026,2,16), date(2026,5,25), date(2026,6,19), date(2026,7,3),
        date(2026,9,7), date(2026,10,12),date(2026,11,11)}  # Illustrative hub closures

def ts(d: datetime) -> str:
    return d.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')

def add_business_days(receipt: datetime, days: int) -> datetime:
    """Phase 1 agreed rule: receipt day is day zero, due 5 PM on Nth business date.
    After-hours/closed dates begin counting from next open date (business-day zero).
    """
    local=receipt.astimezone(LOCAL)
    d=local.date()
    if d.weekday()>=5 or d in HOLS or local.time()>=time(17,0):
        d += timedelta(days=1)
        while d.weekday()>=5 or d in HOLS: d+=timedelta(days=1)
    for _ in range(days):
        d+=timedelta(days=1)
        while d.weekday()>=5 or d in HOLS: d+=timedelta(days=1)
    return datetime.combine(d,time(17,0),LOCAL).astimezone(UTC)

def dt_between(lo,hi):
    return lo + timedelta(seconds=RNG.randint(0,max(0,int((hi-lo).total_seconds()))))

def delta_hours(a,b): return (b-a).total_seconds()/3600

def seed():
    DB.unlink(missing_ok=True)
    c=sqlite3.connect(DB)
    c.execute('PRAGMA foreign_keys=ON')
    c.executescript(SCHEMA.read_text(encoding='utf-8'))
    c.execute('BEGIN')
    c.executemany('INSERT INTO service_locations(location_id,location_code,location_name) VALUES (?,?,?)',[
        (1,'NS-NORTH','Northstar North Campus'),(2,'NS-CENTRAL','Northstar Central Clinic'),
        (3,'NS-EAST','Northstar East Medical Center'),(4,'NS-WEST','Northstar West Clinic'),
        (5,'NS-SOUTH','Northstar South Campus'),(6,'NS-VIRTUAL','Northstar Virtual Services')])
    for i in range(1,5):
        c.execute('INSERT INTO teams(team_id,team_code,team_name) VALUES (?,?,?)', (i,f'NAV-{i:02}',f'Care Navigation Team {i}'))
    c.execute("INSERT INTO operating_calendars VALUES (1,'Northstar simulated weekday operations','America/Los_Angeles','2025-11-01',NULL)")
    for day in range(1,8):
        c.execute('INSERT INTO calendar_hours VALUES (?,?,?,?,?)',(1,day,'08:00','17:00',1) if day<=5 else (1,day,None,None,0))
    for idx,d in enumerate(sorted(HOLS),1):
        c.execute('INSERT INTO calendar_exceptions VALUES (?,?,?,?,?,?,?)',(idx,1,d.isoformat(),0,None,None,'Synthetic holiday closure'))
    c.executemany('INSERT INTO sla_policies(sla_policy_id,policy_version,priority,target_value,target_unit,calendar_id,effective_from_utc,approaching_fraction) VALUES (?,?,?,?,?,?,?,?)',[
        (1,'SLA-1.0','Critical',2,'CLOCK_HOURS',None,'2025-01-01T00:00:00Z',0.25),
        (2,'SLA-1.0','High',1,'BUSINESS_DAYS',1,'2025-01-01T00:00:00Z',0.25),
        (3,'SLA-1.0','Standard',3,'BUSINESS_DAYS',1,'2025-01-01T00:00:00Z',0.25),
        (4,'SLA-1.0','Routine',5,'BUSINESS_DAYS',1,'2025-01-01T00:00:00Z',0.25)])
    # All names below fictional and generated from controlled, nonidentifying placeholders.
    for i in range(1,31):
        role='CNC' if i<=24 else 'SUP' if i<=28 else 'ADM' if i==29 else 'QRA'
        team=(i-1)//6+1 if role=='CNC' else (i-25)+1 if role=='SUP' else None
        c.execute('INSERT INTO staff(staff_id,staff_code,display_name,capacity_units,created_at_utc) VALUES (?,?,?,?,?)',
                  (i,f'NS-{role}-{i:03}',f'Synthetic Staff {i:02}',RNG.choice([12.,15.,18.,20.]) if role=='CNC' else 0.,'2025-10-01T00:00:00Z'))
        c.execute('INSERT INTO staff_role_assignments(staff_id,role_code,effective_from_utc) VALUES (?,?,?)',(i,role,'2025-10-01T00:00:00Z'))
        c.execute('INSERT INTO staff_languages VALUES (?,?,?)',(i,'en','Fluent'))
        if role=='CNC' and i%3==0: c.execute('INSERT INTO staff_languages VALUES (?,?,?)',(i,'es','Fluent' if i%6==0 else 'Working'))
        if role=='CNC':
            for code in RNG.sample(['HOUSING','FOOD','TRANSPORT','UTILITIES','FINANCIAL','CAREGIVER'],k=RNG.randint(2,4)):
                c.execute('INSERT INTO staff_expertise VALUES (?,?)',(i,code))
    # Insert memberships only after every referenced supervisor has been created.
    for i in range(1,29):
        role='CNC' if i<=24 else 'SUP'
        team=(i-1)//6+1 if role=='CNC' else i-24
        c.execute('INSERT INTO team_memberships(staff_id,team_id,supervisor_staff_id,effective_from_utc) VALUES (?,?,?,?)',
                  (i,team,24+team if role=='CNC' else None,'2025-10-01T00:00:00Z'))
    categories=['HOUSING','FOOD','TRANSPORT','UTILITIES','FINANCIAL','CAREGIVER']
    for k,code in enumerate(categories):
        for n in range(1,5):
            rid=k*4+n
            c.execute('INSERT INTO service_resources(resource_id,resource_code,resource_name,category_code,coverage_area) VALUES (?,?,?,?,?)',
                      (rid,f'RS-{rid:03}',f'Synthetic {code.title()} Resource {n}',code,RNG.choice(['North','South','West','East','Systemwide'])))
    for i in range(1,2601):
        c.execute('INSERT INTO synthetic_clients VALUES (?,?,?,?)',
                  (i,f'SYN-CLIENT-{i:05}',RNG.choices(['en','es'],weights=[0.79,0.21])[0],'2025-10-01T00:00:00Z'))

    counts=Counter(); event_id=0; audit_id=0
    def status_event(ref_id, from_s, to_s, when, actor, reason):
        nonlocal event_id,audit_id
        event_id+=1
        c.execute('INSERT INTO referral_status_history VALUES (?,?,?,?,?,?,?,?)',
                  (event_id,ref_id,from_s,to_s,ts(when),actor,reason,'WF-1.0'))
        audit_id+=1
        c.execute('INSERT INTO audit_events(audit_event_id,occurred_at_utc,actor_staff_id,action_type,object_table,object_id,before_json,after_json,reason) VALUES (?,?,?,?,?,?,?,?,?)',
                  (audit_id,ts(when),actor,'STATUS_CHANGE','referrals',str(ref_id),json.dumps({'status':from_s}),json.dumps({'status':to_s}),reason))
    need_id=0; ass_id=0; ass_need_id=0; assign_id=0; out_id=0; obligation_id=0; sla_event_id=0; esc_id=0; esc_ev_id=0; linked_id=0
    for i in range(1,3001):
        received=dt_between(START,END)
        client=RNG.randint(1,2600)
        source=RNG.randint(1,6)
        location=RNG.randint(1,6)
        wants=RNG.choices([1,2,3,4],weights=[58,29,11,2])[0]
        cats=RNG.sample(categories,k=wants)
        urgent=RNG.random()
        priority='Critical' if urgent<0.024 else 'High' if urgent<0.21 else 'Standard' if urgent<0.79 else 'Routine'
        need_review=RNG.random()<0.035
        override=RNG.random()<0.025 and not need_review
        recommended=priority
        if override: recommended=RNG.choice([p for p in ['Critical','High','Standard','Routine'] if p!=priority])
        # A small set of urgent cases are initially flagged for review and not finalized immediately.
        confirm=priority  # Flagged records are human-reviewed before confirmation in this snapshot.
        reviewer=RNG.randint(1,24)
        role_supervisor=25+(reviewer-1)//6
        c.execute('INSERT INTO referrals(referral_id,referral_code,client_id,department_id,location_id,received_at_utc,current_status,current_priority,created_at_utc,updated_at_utc) VALUES (?,?,?,?,?,?,?,?,?,?)',
                  (i,f'NS-{i:05}',client,source,location,ts(received),'Received',confirm,ts(received),ts(received)))
        need_refs=[]
        for j,cat in enumerate(cats):
            need_id+=1; need_refs.append(need_id)
            safety=(priority=='Critical' and j==0)
            deadline=received+timedelta(hours=RNG.randint(8,48)) if priority=='High' and j==0 else None
            c.execute('INSERT INTO referral_needs VALUES (?,?,?,?,?,?,?,?)',
                      (need_id,i,cat,ts(received),ts(deadline) if deadline else None,int(safety),1,
                       'Synthetic time-sensitive circumstance' if safety or deadline else 'Simulated community-based care request'))
        ass_id+=1
        assessment_time=received+timedelta(minutes=RNG.randint(3,75))
        c.execute('INSERT INTO priority_assessments VALUES (?,?,?,?,?,?,?,?,?,?)',
                  (ass_id,i,ts(assessment_time),'TRI-1.0',recommended,confirm,int(need_review),
                   'Synthetic assessment based on documented needs',reviewer,
                   'Synthetic priority override: staff review' if override else None))
        for j,nid in enumerate(need_refs):
            ass_need_id+=1
            c.execute('INSERT INTO priority_assessment_needs VALUES (?,?,?,?)',
                      (ass_id,nid,'TRI-01' if priority=='Critical' and j==0 else 'TRI-02' if priority=='High' and j==0 else 'TRI-04',
                       recommended if j==0 else 'Standard'))
        # Early review -> assignment -> contact/service flow. Some referrals wait for additional information.
        now=received+timedelta(minutes=RNG.randint(3,75))
        status_event(i,None,'Received',received,reviewer,'Referral recorded')
        cur='Received'
        steps=[]
        review_wait=RNG.random()<0.10
        admin_close=RNG.random()<0.038 and priority!='Critical'
        hold_status=None if admin_close else RNG.choices([None,'Awaiting Information','Ready for Assignment','Assigned'],weights=[92,3,3,2])[0]
        if review_wait:
            steps=['Under Review','Awaiting Information','Under Review']
        else: steps=['Under Review']
        if admin_close: steps+=['Closed']
        elif hold_status=='Awaiting Information':
            if steps[-1]!='Awaiting Information': steps.append('Awaiting Information')
        elif hold_status=='Ready for Assignment': steps+=['Ready for Assignment']
        elif hold_status=='Assigned': steps+=['Ready for Assignment','Assigned']
        else: steps+=['Ready for Assignment','Assigned','In Progress']
        t=now
        state_times={'Received':received}
        for s in steps:
            t+=timedelta(minutes=RNG.randint(10,140) if s!='Under Review' or cur!='Awaiting Information' else RNG.randint(60,1600))
            status_event(i,cur,s,t,role_supervisor if s=='Assigned' else reviewer,'Synthetic permitted workflow progression')
            if s!='Closed':
                c.execute('UPDATE referrals SET current_status=?,updated_at_utc=? WHERE referral_id=?',(s,ts(t),i))
            cur=s;state_times[s]=t
        active_coordinator=RNG.randint(1,24)
        assign_time=state_times.get('Assigned')
        if assign_time:
            assign_id+=1
            c.execute('INSERT INTO staff_assignments(assignment_id,referral_id,staff_id,assigned_at_utc,approved_by_staff_id,assignment_reason) VALUES (?,?,?,?,?,?)',
                      (assign_id,i,active_coordinator,ts(assign_time),25+(active_coordinator-1)//6,'Synthetic workload-based assignment'))
        # Outreach attempts; successful contact is distinct from timely initial attempt.
        attempts=[]
        outreach_n=0 if admin_close or hold_status else RNG.choices([0,1,2,3,4,5],weights=[8,30,26,19,12,5])[0]
        first_out=max(timedelta(minutes=1),timedelta(hours=RNG.choices([1,7,18,48,96,168],weights=[12,20,25,20,15,8])[0]))
        next_at=state_times.get('In Progress',t)+first_out
        for j in range(outreach_n):
            if next_at>AS_OF:break
            out_id+=1
            reached=RNG.random()<0.48 if j>0 else RNG.random()<0.35
            result='Reached' if reached else RNG.choice(['No Answer','Voicemail','Undeliverable'])
            c.execute('INSERT INTO outreach_attempts VALUES (?,?,?,?,?,?,?,?,?)',
                      (out_id,i,active_coordinator,ts(next_at),RNG.choice(['Phone','Phone','SMS','Email']),result,1,int(reached),'Synthetic outreach event'))
            attempts.append((out_id,next_at,reached))
            next_at+=timedelta(hours=RNG.randint(18,92))
        # SLA anchored at referral receipt with at most one versioned, current obligation.
        obligation_id+=1
        due=received+timedelta(hours=2) if confirm=='Critical' else add_business_days(received,{'High':1,'Standard':3,'Routine':5}[confirm])
        first=attempts[0] if attempts else None
        final_result=None
        resolved=None
        if first:
            resolved=first[1]
            final_result='Met' if first[1]<=due else 'Missed'
        elif admin_close:
            resolved=t
            final_result='Missed'
        c.execute('INSERT INTO referral_sla_obligations(obligation_id,referral_id,sla_policy_id,assessment_id,starts_at_utc,due_at_utc,met_by_outreach_id,resolved_at_utc,final_result) VALUES (?,?,?,?,?,?,?,?,?)',
                  (obligation_id,i,{'Critical':1,'High':2,'Standard':3,'Routine':4}[confirm],ass_id,ts(received),ts(due),first[0] if first and first[1]<=due else None,
                   ts(resolved) if resolved else None,final_result))
        sla_event_id+=1
        c.execute('INSERT INTO sla_events VALUES (?,?,?,?,?,?)',
                  (sla_event_id,obligation_id,'Created',ts(received),None,'SLA created using synthetic simulation rules'))
        if first:
            sla_event_id+=1
            c.execute('INSERT INTO sla_events VALUES (?,?,?,?,?,?)',
                      (sla_event_id,obligation_id,'Completed' if final_result=='Met' else 'Breached',ts(first[1]),active_coordinator,'First qualifying attempt recorded'))
        elif due<AS_OF or admin_close:
            sla_event_id+=1
            breach_when=t if admin_close and t<due else due+timedelta(seconds=1)
            c.execute('INSERT INTO sla_events VALUES (?,?,?,?,?,?)',
                      (sla_event_id,obligation_id,'Breached',ts(breach_when),None,'No qualifying outreach attempt; administrative closure' if admin_close and t<due else 'No qualifying outreach attempt by deadline'))
        # A subset has second *immutable* reassessment; initial obligation remains as it was.
        if not admin_close and not hold_status and RNG.random()<0.09:
            reass_at=t+timedelta(hours=RNG.randint(3,24))
            if reass_at<AS_OF:
                old_priority=confirm
                new_priority=RNG.choice([p for p in ['Critical','High','Standard','Routine'] if p!=old_priority])
                ass_id+=1
                c.execute('INSERT INTO priority_assessments VALUES (?,?,?,?,?,?,?,?,?,?)',
                          (ass_id,i,ts(reass_at),'TRI-1.0',new_priority,new_priority,0,'Synthetic priority reassessment',active_coordinator,None))
                c.execute('UPDATE referrals SET current_priority=?,updated_at_utc=? WHERE referral_id=?',(new_priority,ts(reass_at),i))
                # Due-time versioning is Phase 3 logic; do not pretend recalculation was implemented.
                counts['reassessed']+=1
        # Resource records linked consistently to referral need and resource category.
        if assign_time:
            for cat,nid in zip(cats,need_refs):
                if RNG.random()<0.55:
                    linked_id+=1
                    resource_id=categories.index(cat)*4+RNG.randint(1,4)
                    c.execute('INSERT INTO referral_resources VALUES (?,?,?,?,?,?,?,?)',
                              (linked_id,i,nid,resource_id,active_coordinator,ts(max(assign_time,t)),
                               RNG.choice(['Suggested','Contacted','Connected','Unavailable']), 'Synthetic resource navigation'))
        # Escalation can close independently of referral.
        reason=None; code=None
        if priority=='Critical':code='ESC-01';reason='Synthetic immediate safety flag'
        elif not first and due<AS_OF and RNG.random()<0.50:code='ESC-02';reason='No timely initial outreach'
        elif len(attempts)>=3 and not any(x[2] for x in attempts[:3]) and RNG.random()<0.80:code='ESC-03';reason='Three unsuccessful attempts trigger review'
        elif not admin_close and RNG.random()<0.10:code=RNG.choice(['ESC-04','ESC-05','ESC-06']);reason='Synthetic operational barrier'
        if code:
            esc_at=min(AS_OF, max(received+timedelta(minutes=5), due if code=='ESC-02' else (attempts[min(2,len(attempts)-1)][1] if code=='ESC-03' and attempts else t)))
            esc_id+=1
            c.execute('INSERT INTO escalations(escalation_id,referral_id,escalation_code,severity,current_status,opened_at_utc,opened_by_staff_id,assigned_reviewer_id,reason) VALUES (?,?,?,?,?,?,?,?,?)',
                      (esc_id,i,code,priority,'Open',ts(esc_at),active_coordinator if assign_time else reviewer,role_supervisor,reason))
            esc_ev_id+=1
            c.execute('INSERT INTO escalation_events VALUES (?,?,?,?,?,?,?)',(esc_ev_id,esc_id,None,'Open',ts(esc_at),reviewer,'Escalation opened'))
            if esc_at+timedelta(hours=RNG.randint(2,96))<AS_OF and RNG.random()<0.68:
                review_at=esc_at+timedelta(hours=1)
                close_at=review_at+timedelta(hours=RNG.randint(1,72))
                if close_at>AS_OF: close_at=AS_OF
                c.execute("UPDATE escalations SET current_status='Closed',closed_at_utc=?,closed_by_staff_id=?,closure_disposition=? WHERE escalation_id=?",
                          (ts(close_at),RNG.choice([role_supervisor,29]),'Reviewed and documented corrective action; referral may remain active',esc_id))
                for old,new,when in [('Open','Under Review',review_at),('Under Review','Action Taken',close_at-timedelta(minutes=1)),('Action Taken','Closed',close_at)]:
                    esc_ev_id+=1
                    c.execute('INSERT INTO escalation_events VALUES (?,?,?,?,?,?,?)',(esc_ev_id,esc_id,old,new,ts(when),role_supervisor,'Synthetic supervisor follow-up'))
        # Close most mature referrals, while retaining an active backlog and exceptions.
        if admin_close:
            closing=t
            outcome=RNG.choice(['DUPLICATE','OUT_OF_SCOPE','ADMIN_OTHER'])
            c.execute('UPDATE referrals SET current_status=?,closure_outcome_code=?,closure_reason=?,closed_at_utc=?,updated_at_utc=? WHERE referral_id=?',
                      ('Closed',outcome,'Synthetic review-stage administrative closure',ts(closing),ts(closing),i))
        elif not hold_status and RNG.random()<0.73 and t+timedelta(days=RNG.randint(2,28))<AS_OF:
            closing=max(t+timedelta(days=RNG.randint(2,18)),(attempts[-1][1]+timedelta(hours=2)) if attempts else t)
            if closing<AS_OF:
                reached=any(a[2] for a in attempts)
                outcome=RNG.choices(['NEED_MET','PARTIALLY_MET','NEED_UNMET','DECLINED','UNREACHABLE'],
                                    weights=[50,20,13,9,8] if reached else [5,4,15,10,66])[0]
                # avoid unsupported unresolved closure for fewer than three attempts
                if outcome=='UNREACHABLE' and len(attempts)<3: outcome='NEED_UNMET'
                status_event(i,'In Progress','Closed',closing,active_coordinator,'Documented synthetic closure')
                c.execute('UPDATE referrals SET current_status=?,closure_outcome_code=?,closure_reason=?,closed_at_utc=?,updated_at_utc=? WHERE referral_id=?',
                          ('Closed',outcome,'Synthetic documented closure after navigation',ts(closing),ts(closing),i))
                # after closure no open case owner
                c.execute('UPDATE staff_assignments SET unassigned_at_utc=?,release_reason=? WHERE referral_id=? AND unassigned_at_utc IS NULL',
                          (ts(closing+timedelta(seconds=1)),'Case closed',i))
                counts['closed']+=1
            else:
                c.execute("UPDATE referrals SET current_status='In Progress',updated_at_utc=? WHERE referral_id=?",(ts(t),i))
        else:
            if not admin_close and not hold_status:
                c.execute("UPDATE referrals SET current_status='In Progress',updated_at_utc=? WHERE referral_id=?",(ts(t),i))
        counts['referrals']+=1
    c.commit()
    rows = {table:c.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] for table in [
        'service_locations','teams','staff','synthetic_clients','referrals','referral_needs','priority_assessments',
        'referral_status_history','staff_assignments','outreach_attempts','referral_sla_obligations',
        'sla_events','escalations','escalation_events','audit_events','referral_resources']}
    report={'seed':20261128,'historical_window':'2025-11-01 through 2026-10-31 UTC',
            'simulation_as_of':'2026-11-15T23:59:00Z', 'fictional_time_zone':'America/Los_Angeles',
            'counts':rows,'current_referral_statuses':dict(c.execute('SELECT current_status,COUNT(*) FROM referrals GROUP BY current_status')),
            'closure_outcomes':dict(c.execute('SELECT closure_outcome_code,COUNT(*) FROM referrals WHERE current_status="Closed" GROUP BY closure_outcome_code')),
            'notes':['Synthetic names and organizations only','This generator is a snapshot builder, not a policy-authorizing workflow engine',
                     'Changes in priority are historized; Phase 3 engine must recalculate a superseding SLA obligation on change',
                     'Holiday calendar uses illustrative closures, not an asserted employer calendar']}
    REPORT.write_text(json.dumps(report,indent=2),encoding='utf-8')
    c.close()
    print(json.dumps(report,indent=2))

if __name__=='__main__':seed()
