"""Record fictional referral needs in the isolated Northstar training workspace.

All writes use the existing referral transaction and permission machinery.
No source historical database is modified by the sandbox UI.
"""
from __future__ import annotations

from workflow.referral_engine import ReferralEngine, require, utc_text
from workflow.triage_engine import TriageEngine


class ReferralNeedsEngine(ReferralEngine):
    def add_need(self, referral_id, *, actor_id, category_code, notes,
                 deadline_at_utc=None, safety_flag=False, at_utc=None):
        at = utc_text(at_utc)
        require(isinstance(notes, str) and bool(notes.strip()),
                "Describe the fictional referral need")
        require(isinstance(safety_flag, bool), "Safety flag must be a boolean")
        if deadline_at_utc is not None:
            deadline_at_utc = utc_text(deadline_at_utc)
            require(deadline_at_utc >= at, "Deadline cannot precede the recorded need")
        with self.transaction() as con:
            roles = self._actor(con, actor_id, at)
            self._require_permission(con, roles, "REFERRAL_REVIEW")
            referral = self._referral(con, referral_id)
            require(referral["current_status"] in
                    ("Received", "Under Review", "Awaiting Information"),
                    "Document needs before the referral is ready for assignment")
            require(TriageEngine._can_triage(con, referral_id, actor_id, roles, at),
                    "Selected staff actor is not authorized for this referral")
            require(at >= referral["received_at_utc"] and at >= referral["updated_at_utc"],
                    "Need documentation predates referral activity")
            require(con.execute(
                "SELECT 1 FROM service_categories WHERE category_code=?",
                (category_code,)).fetchone() is not None,
                "Select a valid referral need category")
            cursor = con.execute(
                """INSERT INTO referral_needs
                   (referral_id,category_code,reported_at_utc,deadline_at_utc,
                    safety_flag,is_active,urgency_notes)
                   VALUES (?,?,?,?,?,1,?)""",
                (referral_id, category_code, at, deadline_at_utc,
                 int(safety_flag), notes.strip()))
            need_id = cursor.lastrowid
            con.execute("UPDATE referrals SET updated_at_utc=? WHERE referral_id=?",
                        (at, referral_id))
            self._event(con, "REFERRAL_NEED_RECORDED", "referral_needs",
                        need_id, actor_id, None,
                        {"referral_id": referral_id, "category": category_code,
                         "safety_flag": safety_flag,
                         "deadline_at_utc": deadline_at_utc},
                        notes.strip(), at)
            return need_id
