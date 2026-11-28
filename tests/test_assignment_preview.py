"""Phase 4.3 read-only preview adapter regression tests."""
import hashlib

import pytest

from assignment_preview import preview_choices, preview_recommendation
from dashboard_data import DEFAULT_DB


def test_recommendation_options_have_supervisory_scope():
    choices = preview_choices()
    assert choices
    assert all(x['supervisor_id'] and x['current_status'] == 'Ready for Assignment' for x in choices)


def test_baseline_and_hypothetical_do_not_modify_source_db():
    before = hashlib.sha256(DEFAULT_DB.read_bytes()).digest()
    first = preview_choices()[0]
    baseline = preview_recommendation(first['referral_id'], first['supervisor_id'])
    what_if = preview_recommendation(first['referral_id'], first['supervisor_id'], 3.0)
    assert baseline.referral_id == what_if.referral_id
    assert baseline.requested_by_staff_id == first['supervisor_id']
    assert what_if.rule_version == 'ASG-1.0'
    assert hashlib.sha256(DEFAULT_DB.read_bytes()).digest() == before


def test_wrong_supervisor_cannot_obtain_team_recommendation():
    first = preview_choices()[0]
    wrong = 25 if first['supervisor_id'] != 25 else 26
    with pytest.raises(Exception, match='team|supervis|another'):
        preview_recommendation(first['referral_id'], wrong)


def test_invalid_capacity_scenarios_are_rejected():
    first = preview_choices()[0]
    with pytest.raises(ValueError):
        preview_recommendation(first['referral_id'], first['supervisor_id'], 0)
    with pytest.raises(ValueError):
        preview_recommendation(first['referral_id'], first['supervisor_id'], 7)


def test_what_if_returns_candidate_explanations():
    first = preview_choices()[0]
    result = preview_recommendation(first['referral_id'], first['supervisor_id'], 4.0)
    assert result.candidates
    assert all(c.reasons and c.score >= 0 for c in result.candidates)
    assert all(c.projected_load_units <= c.capacity_units for c in result.candidates)


def test_all_sqlite_connections_closed_before_temporary_directory_cleanup(monkeypatch):
    """Windows requires releasing every SQLite handle before deleting temp files."""
    import sqlite3
    import assignment_preview

    original_connect = sqlite3.connect
    opened = []

    class TrackingConnection(sqlite3.Connection):
        was_closed = False

        def close(self):
            self.was_closed = True
            return super().close()

    def tracking_connect(*args, **kwargs):
        kwargs['factory'] = TrackingConnection
        con = original_connect(*args, **kwargs)
        opened.append(con)
        return con

    monkeypatch.setattr(assignment_preview.sqlite3, 'connect', tracking_connect)
    first = preview_choices()[0]
    preview_recommendation(first['referral_id'], first['supervisor_id'], 3.0)
    assert opened
    assert all(con.was_closed for con in opened), 'A SQLite connection was left open'


def test_failed_recommendation_releases_sqlite_connections(monkeypatch):
    """A rejected supervisor should not leave a temporary DB locked."""
    import sqlite3
    import assignment_preview

    original_connect = sqlite3.connect
    opened = []

    class TrackingConnection(sqlite3.Connection):
        was_closed = False

        def close(self):
            self.was_closed = True
            return super().close()

    def tracking_connect(*args, **kwargs):
        kwargs['factory'] = TrackingConnection
        con = original_connect(*args, **kwargs)
        opened.append(con)
        return con

    monkeypatch.setattr(assignment_preview.sqlite3, 'connect', tracking_connect)
    first = preview_choices()[0]
    wrong = 25 if first['supervisor_id'] != 25 else 26
    with pytest.raises(Exception):
        preview_recommendation(first['referral_id'], wrong)
    assert opened
    assert all(con.was_closed for con in opened)
