"""Phase 4.4 read-only escalation UI data tests."""
import sqlite3
from pathlib import Path
import pytest
from escalation_dashboard import escalation_queue, escalation_summary, escalation_detail, ESCALATION_LABELS
from dashboard_data import DEFAULT_DB


def test_snapshot_counts():
    summary=escalation_summary()
    assert summary['total']==700
    assert summary['open']==230
    assert summary['closed_escalation_active_referral']>0
    assert summary['open_escalation_closed_referral']>=0
    assert summary['total']==sum(summary['by_status'].values())


def test_filter_status_and_severity():
    q=escalation_queue(status='Open',severity='High')
    assert len(q)>0
    assert set(q['status'])=={'Open'}
    assert set(q['severity'])=={'High'}


def test_filter_category():
    q=escalation_queue(category='ESC-03')
    assert len(q)>0
    assert set(q['category'])=={'ESC-03'}
    assert set(q['category_name'])=={ESCALATION_LABELS['ESC-03']}


def test_search_code():
    ref=escalation_queue(limit=1).iloc[0]['referral']
    assert ref in set(escalation_queue(search=ref)['referral'])


def test_reject_invalid_filter():
    with pytest.raises(ValueError): escalation_queue(status="Closed' OR 1=1 --")
    with pytest.raises(ValueError): escalation_queue(limit=100000)


def test_detail_events_and_nonexistent():
    q=escalation_queue(limit=1)
    record,events=escalation_detail(int(q.iloc[0]['escalation_id']))
    assert record['referral_code']==q.iloc[0]['referral']
    assert {'event_time_utc','actor','action_taken'}<=set(events.columns)
    assert escalation_detail(-456789) is None


def test_source_database_unmodified(tmp_path):
    # SQLite backup is intentionally byte-preserving for the source; read-only API
    # cannot create tables or change synthetic records.
    import hashlib
    before=hashlib.sha256(Path(DEFAULT_DB).read_bytes()).digest()
    escalation_summary()
    escalation_queue(status='Closed')
    after=hashlib.sha256(Path(DEFAULT_DB).read_bytes()).digest()
    assert before==after
