"""Read-only UI adapter for the existing Phase 3.3 assignment engine.

The engine intentionally writes an audit snapshot. This adapter runs it against a
private temporary SQLite backup so the delivered synthetic database is unchanged.
Optional capacity multipliers affect *only* that temporary, explicitly hypothetical
copy. Never use this as a real staffing allocation or authorization mechanism.
"""
from __future__ import annotations

import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from dashboard_data import DEFAULT_DB, SNAPSHOT_UTC
from workflow.assignment_engine import AssignmentEngine
from workflow.referral_engine import WorkflowError


def preview_choices(db_path=DEFAULT_DB):
    """Unassigned referrals with confirmed priorities; derive supervisory scope."""
    db = Path(db_path).resolve()
    with closing(sqlite3.connect(f"file:{db}?mode=ro", uri=True)) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute('''
          SELECT r.referral_id, r.referral_code, r.current_priority,
                 r.current_status, sup.staff_id AS supervisor_id,
                 sup.staff_code AS supervisor_code,
                 t.team_name
          FROM referrals r
          JOIN referral_status_history h ON h.referral_id=r.referral_id
             AND h.from_status IS NULL
          JOIN team_memberships tm ON tm.staff_id=h.actor_staff_id
            AND tm.effective_from_utc<=?
            AND (tm.effective_to_utc IS NULL OR tm.effective_to_utc>?)
          JOIN teams t ON t.team_id=tm.team_id
          JOIN staff sup ON sup.staff_id=tm.supervisor_staff_id
          WHERE r.current_status='Ready for Assignment'
            AND r.current_priority IN ('Critical','High','Standard','Routine')
            AND NOT EXISTS (SELECT 1 FROM staff_assignments a
               WHERE a.referral_id=r.referral_id AND a.unassigned_at_utc IS NULL)
          ORDER BY r.referral_code
        ''',(SNAPSHOT_UTC,SNAPSHOT_UTC)).fetchall()
        return [dict(row) for row in rows]


def preview_recommendation(referral_id, supervisor_id, capacity_multiplier=1.0,
                           db_path=DEFAULT_DB, at_utc=SNAPSHOT_UTC):
    """Execute real recommendation logic on disposable snapshot, not original DB."""
    if not 1 <= capacity_multiplier <= 6:
        raise ValueError('Scenario capacity multiplier must be between 1 and 6')
    path = Path(db_path).resolve()
    with tempfile.TemporaryDirectory(prefix='northstar_assignment_preview_') as folder:
        sandbox = Path(folder) / 'preview.sqlite'
        # sqlite3.Connection.__exit__ commits/rolls back but does NOT close.
        # Close every handle before TemporaryDirectory removes the SQLite file.
        with closing(sqlite3.connect(f'file:{path}?mode=ro', uri=True)) as origin:
            with closing(sqlite3.connect(sandbox)) as destination:
                origin.backup(destination)
        if capacity_multiplier != 1.0:
            with closing(sqlite3.connect(sandbox)) as con:
                with con:  # commit if successful, rollback on failure
                    con.execute(
                        """UPDATE staff SET capacity_units=capacity_units*?
                           WHERE staff_id IN
                           (SELECT staff_id FROM staff_role_assignments
                            WHERE role_code='CNC')""",
                        (float(capacity_multiplier),),
                    )
        result = AssignmentEngine(sandbox).recommend(
            int(referral_id), actor_id=int(supervisor_id),
            at_utc=at_utc, max_candidates=5,
        )
        # Explicitly do not provide approval operation to Streamlit.
        return result
