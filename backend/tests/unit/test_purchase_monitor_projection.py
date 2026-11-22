from datetime import date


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
