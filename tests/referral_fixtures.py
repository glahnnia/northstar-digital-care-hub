"""Synthetic setup utility for tests that start with assignment-ready referrals.

This fixture deliberately inserts a preconfirmed priority; tests of the real
triage workflow live separately in test_new_referral_flow.py.
"""
import sqlite3
from contextlib import closing


def prepare_referral(db, rid, *, at_utc, category="FOOD"):
    with closing(sqlite3.connect(db)) as con:
        with con:
            cur=con.execute(
                """INSERT INTO referral_needs
                   (referral_id,category_code,reported_at_utc,safety_flag,is_active,urgency_notes)
                   VALUES (?,?,?,0,1,?)""",
                (rid,category,at_utc,"Controlled fixture"))
            need_id=cur.lastrowid
            cur=con.execute(
                """INSERT INTO priority_assessments
                   (referral_id,assessed_at_utc,rule_version,recommended_priority,
                    confirmed_priority,needs_review,explanation,confirmed_by_staff_id)
                   VALUES (?,?,'TEST-1','Standard','Standard',0,?,1)""",
                (rid,at_utc,"Confirmed synthetic test fixture"))
            assess_id=cur.lastrowid
            con.execute(
                """INSERT INTO priority_assessment_needs
                   (assessment_id,need_id,rule_id,recommended_need_priority)
                   VALUES (?,?,'TEST-1','Standard')""",(assess_id,need_id))
            con.execute(
                "UPDATE referrals SET current_priority='Standard',updated_at_utc=? WHERE referral_id=?",
                (at_utc,rid))
