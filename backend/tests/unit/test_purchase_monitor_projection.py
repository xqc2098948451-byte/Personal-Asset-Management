from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace


def test_exact_cap_release_cannot_open_dca_or_clear_another_cap():
    from pam.api.purchase_monitor import active_events

    common = dict(customer='ALL', channel='ALL', aggregation='DAILY_ACCOUNT_SHARE',
                  inclusive=True, end_date=None, limit='10000000')
    cap = dict(common, operation='PURCHASE', effect='LIMITED', effective_date='2026-11-17',
               published_on='2026-11-17',document_id='1620452')
    canceled = dict(cap, effect='LIMIT_REMOVED', effective_date='2026-11-23', previous_effective_date='2026-11-17',
                    published_on='2026-11-20',document_id='1622638')
    dca = dict(cap, operation='DCA', limit='1500000')
    assert active_events([cap, canceled, dca], '2026-11-22') == [dca, cap]
    assert active_events([cap, canceled, dca], '2026-11-23') == [dca, canceled]
    later = dict(cap, effective_date='2026-11-18', document_id='1621111')
    assert active_events([cap, canceled, later], '2026-11-23') == [later, canceled]
    conflict = dict(later, limit='1500000', document_id='1621112')
    assert active_events([later, conflict], '2026-11-23')[0]['effect'] == 'CONFLICT'


def test_collection_scope_keeps_unchecked_parents_due_after_preferred_parents():
    from pam.market.purchase_monitor_collection import due_parents, review_window

    day = date(2026, 11, 22)
    parents = {'000307': {'shares': {'000307': 'A'}}, '021707': {'shares': {'021707': 'A'}},
               '160719': {'shares': {'160719': 'BASE'}}}
    checks = {'021707': {'checked_on': '2026-11-21'}, '160719': {'reviewed_on': day.isoformat()}}
    assert due_parents(parents, checks, {'021707'}, day) == ['021707', '000307']
    assert review_window(day, {}) == (date(2025, 11, 22), day, 0)
    assert review_window(day, checks['021707']) == (date(2026, 11, 14), day, 0)
    checks['021707']['attempt_on'] = day.isoformat()
    assert due_parents(parents, checks, {'021707'}, day) == ['000307', '021707']


def test_same_day_rolling_pass_retries_documents_without_rechecking_completed_catalogues():
    from pam.market.purchase_monitor_collection import due_parents

    day = date(2026, 12, 2)
    parents = {code: {'shares': {code: 'A'}} for code in ('021707', '020602', '009051')}
    checks = {
        '021707': {'reviewed_on': day.isoformat(), 'status': 'CHECKED'},
        '020602': {'reviewed_on': day.isoformat(), 'status': 'CHECKED_WITH_PENDING_DOCUMENTS',
                   'pending_documents': {'102': {'reason': 'NOTICE_DOWNLOAD_FAILED'}}},
    }
    assert due_parents(parents, checks, {'021707'}, day) == ['009051', '020602']


def test_completed_group_skips_source_claim_and_ignores_other_groups(monkeypatch):
    from pam.authentication import managed_accounts, owner
    from pam.market import purchase_monitor_collection as monitor

    at = datetime(2026, 12, 2, 3, 8, tzinfo=timezone.utc)
    monkeypatch.setattr(monitor.settings, 'ENVIRONMENT', 'formal')
    monkeypatch.setattr(monitor.collection_context, 'current',
                        lambda: ('gold-announcements', at, at + timedelta(minutes=15)))
    monkeypatch.setattr(owner, 'get_owner', lambda: None)
    monkeypatch.setattr(managed_accounts, 'investor_ids', lambda: ())
    monkeypatch.setattr(monitor, 'universe', lambda: {
        '000307': {'pool': 'GOLD', 'shares': {'000307': 'A'}},
        '021707': {'pool': 'DIVIDEND', 'shares': {'021707': 'A'}},
    })
    monkeypatch.setattr(monitor, 'checks_state',
                        lambda: {'000307': {'reviewed_on': '2026-12-02', 'status': 'CHECKED'}})
    receipts = []
    monkeypatch.setattr(monitor, 'commit_batch', lambda _, key, value, __: receipts.append((key, value)))

    def forbidden():
        raise AssertionError('Completed group touched the source budget')

    monitor.run_monitor(SimpleNamespace(clock=lambda: at), object(), group='GOLD', begin=forbidden)
    assert receipts == [(monitor.ROUND_BATCH, {'reason': monitor.ALREADY_COMPLETE, 'requests': 0})]


def test_retry_uses_archived_document_after_parse_failure(monkeypatch):
    from pam.market import purchase_monitor_collection as monitor

    day = date(2026, 12, 2)
    row = {'uploadInfoId': '102', 'reportSendDate': day.isoformat()}
    page = SimpleNamespace(pk='catalogue')
    pdf = SimpleNamespace(pk='document')
    previous = {'pending_documents': {'102': monitor._pending_entry(page, row, day, 'NOTICE_PARSE_FAILED', pdf)}}
    monkeypatch.setattr(monitor, '_retained', lambda _, key: {
        'catalogue': (b'catalogue', page), 'document': (b'pdf', pdf),
    }[key])
    monkeypatch.setattr(monitor, 'decode_catalogue', lambda _: (1, [row]))
    published = []

    def publish(parent, body, item, *, evidence, catalog_evidence, **kwargs):
        published.append((parent, body, item, evidence.pk, catalog_evidence.pk))
        return SimpleNamespace(payload={'disposition': 'PARSED'})

    def forbidden(*args):
        raise AssertionError('Available archived evidence was downloaded again')

    monkeypatch.setattr(monitor, 'publish_notice', publish)
    assert monitor._retry_documents(SimpleNamespace(owners=None), object(), '000307', previous,
                                    day, forbidden, lambda: True) == {}
    assert published == [('000307', b'pdf', row, 'document', 'catalogue')]
