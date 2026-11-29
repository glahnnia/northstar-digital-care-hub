"""Phase 4.4 read-only escalation UI data tests."""
import sqlite3
from pathlib import Path
import pytest
from escalation_dashboard import escalation_queue, escalation_summary, escalation_detail, ESCALATION_LABELS, REFERRAL_LIFECYCLE_FILTERS, lifecycle_review_label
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



def test_cross_lifecycle_review_filter_matches_summary():
    summary=escalation_summary()
    exceptions=escalation_queue(referral_lifecycle='Open escalation / closed referral')
    assert len(exceptions)==summary['open_escalation_closed_referral']
    assert len(exceptions)>0
    assert set(exceptions['referral_status'])=={'Closed'}
    assert all(status!='Closed' for status in exceptions['status'])
    assert set(exceptions['lifecycle_review'])=={
        'Review exception: open escalation on closed referral'
    }


def test_cross_lifecycle_review_filters_cover_all_records():
    total=0
    for choice in REFERRAL_LIFECYCLE_FILTERS[1:]:
        queue=escalation_queue(referral_lifecycle=choice)
        total+=len(queue)
        if choice.endswith('closed referral'):
            assert set(queue['referral_status']) <= {'Closed'}
        else:
            assert 'Closed' not in set(queue['referral_status'])
    assert total==escalation_summary()['total']


def test_cross_lifecycle_filters_combine_with_status_severity_and_search():
    queue=escalation_queue(referral_lifecycle='Open escalation / closed referral', severity='High')
    assert all(s!='Closed' for s in queue['status'])
    assert set(queue['severity']) <= {'High'}
    if not queue.empty:
        ref=queue.iloc[0]['referral']
        filtered=escalation_queue(referral_lifecycle='Open escalation / closed referral',
                                  severity='High',search=ref)
        assert ref in set(filtered['referral'])


def test_cross_lifecycle_rejects_invalid_filter():
    with pytest.raises(ValueError):
        escalation_queue(referral_lifecycle="Open' OR 1=1 --")


def test_lifecycle_label_has_no_automatic_disposition():
    assert lifecycle_review_label('Under Review','Closed').startswith('Review exception')
    assert lifecycle_review_label('Closed','Closed')=='Both records closed'
    assert lifecycle_review_label('Open','Assigned')=='Open escalation on active referral'


def test_cross_lifecycle_empty_results_have_required_columns():
    queue=escalation_queue(referral_lifecycle='Open escalation / closed referral',
                           search='NO-SUCH-REFERRAL-00000')
    assert queue.empty
    assert 'lifecycle_review' in queue.columns


def test_source_database_unmodified(tmp_path):
    # SQLite backup is intentionally byte-preserving for the source; read-only API
    # cannot create tables or change synthetic records.
    import hashlib
    before=hashlib.sha256(Path(DEFAULT_DB).read_bytes()).digest()
    escalation_summary()
    escalation_queue(status='Closed')
    after=hashlib.sha256(Path(DEFAULT_DB).read_bytes()).digest()
    assert before==after
