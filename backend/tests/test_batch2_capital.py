from datetime import UTC, date, datetime, timedelta
from itertools import permutations
from types import SimpleNamespace

import pytest

from pam.calculation.asymmetric_capital import clean_fmsa, remaining_limits
from pam.market.fmsa_sync import rolling_signal
from pam.market.purchase_rules import DIRECT, purchase_channel, resolve_purchase
from tests.accounts.test_dca_deduction import AT, DAY, bind, book  # noqa: F401


def points(day):
    return [dict(date=str(day - timedelta(days=i)), value=50 if not i else 100) for i in range(252)]


def test_market_disclosure_early_close_and_reassessment(monkeypatch):
    monkeypatch.setattr('pam.market.calendar_runtime.enabled', lambda: False)
    day = date(2026, 11, 25)
    before = datetime(2026, 11, 27, 17, 59, tzinfo=UTC)
    after = before + timedelta(minutes=1)
    signal = rolling_signal(points(day), as_of=before)
    assert signal['freshness'] == 'FRESH'
    snapshot = SimpleNamespace(fetched_at=before, signals={'sp500': signal}, valuation={})
    item = clean_fmsa(snapshot, after.date(), after)['signals']['sp500']
    assert (item['freshness'], item['reason'], item['drawdown']) == ('STALE', 'DISCLOSURE_OVERDUE', '-0.5')
    assert item['data_date'] == str(day) and item['fetched_at'] == before.isoformat()
    with pytest.raises(ValueError, match='Future'):
        rolling_signal(points(after.date() + timedelta(days=1)), as_of=after)
    assert not clean_fmsa(snapshot, day - timedelta(days=1), after)['signals']


def test_stale_sync_never_notifies_drawdown(monkeypatch, db):
    import httpx
    from pam.market import fmsa_sync as sync
    monkeypatch.setenv('PAM_FMSA_TOKEN', 'fake-token')
    monkeypatch.setenv('PAM_FMSA_BASE_URL', 'https://example.invalid')
    monkeypatch.setattr('pam.market.calendar_runtime.enabled', lambda: False)
    monkeypatch.setattr(sync.timezone, 'now', lambda: datetime(2026, 11, 30, 22, tzinfo=UTC))
    alerts = []
    monkeypatch.setattr(sync, 'notify', lambda rule, *args, **kw: alerts.append(rule))
    monkeypatch.setattr(sync, 'record_service', lambda *args: None)
    reply = httpx.MockTransport(lambda req: httpx.Response(200, json=(
        points(date(2026, 11, 25)) if 'series' in req.url.params else {'pe': 20})))
    snapshot = sync.sync_fmsa(transport=reply)
    assert snapshot.signals['sp500']['freshness'] == 'STALE' and not alerts


def test_bucket_conflict_freezes_only_related_pool():
    accounts = [dict(entity=dict(fund_code='A', bucket=b)) for b in ('sp500', 'nasdaq100')]
    facts = [dict(code='A', state='NORMAL', aggregation_codes=['B']), dict(code='C', state='NORMAL')]
    for order in permutations(accounts):
        for rows in permutations(facts):
            conflicts = []
            assert remaining_limits(order, rows, {}, 500, {'C': 'sp500'}, conflicts=conflicts) == {
                'sp500': 500, 'nasdaq100': 0}
            assert conflicts == [dict(reason='FUND_BUCKET_CONFLICT', codes=['A', 'B'], buckets=['nasdaq100', 'sp500'])]


def test_channel_shared_pool_notices_and_exact_boundary():
    event = dict(share_code='A', currency='CNY', channel=DIRECT, status='LIMITED',
                 effective_date=str(DAY), source_date=str(DAY), revision='1', limit='5',
                 threshold_inclusive=False, aggregation_codes=['A', 'B'])
    spent = {DIRECT: {'A': 100, 'B': 50}, 'OTHER': {'A': 200}}
    notice = dict(effect='LIMITED', limit='6', channel='ALL')
    def check(amount, notices):
        return resolve_purchase('A', purchase_channel(dict(channel=DIRECT)), DAY,
                                [event], notices, spent, amount_minor=amount)
    result = check(300, [notice])
    assert not result['reason']
    assert check(301, [notice])['reason'] == 'DCA_PURCHASE_LIMIT_EXCEEDED'
    assert check(350, [])['reason'] == 'DCA_PURCHASE_LIMIT_EXCEEDED'
    assert check(1, [dict(effect='CONFLICT')])['reason'] == 'DCA_PURCHASE_PERMISSION_REQUIRES_REVIEW'
    assert check(1, [dict(effect='SUSPENDED')])['reason'] == 'DCA_PURCHASE_SUSPENDED'
    assert resolve_purchase('A', purchase_channel(None), DAY, [event], [], spent)['fact']['status'] == 'UNKNOWN'
    fact = dict(code='A', state='CONSTRAINED', boundaries=result['boundaries'], aggregation_codes=result['codes'])
    assert remaining_limits([], [fact], {}, 1000, {'A': 'sp500'})['sp500'] == 300


def test_disclosure_index_single_pass():
    from pam.market.fund_disclosure_store import disclosure_index
    rows = (dict(data=dict(payload=dict(events=[dict(share_code=code)]), observed_at=AT.isoformat()),
                 identity=code) for code in ('A', 'B', 'C'))
    index = disclosure_index(rows, DAY)
    assert [index[key][0]['disclosure_identity'] for key in 'ABCA'] == list('ABCA')


def test_snapshot_index(db):
    from django.db import connection
    from pam.strategy.models import FmsaSnapshot
    with connection.cursor() as cursor:
        indexes = connection.introspection.get_constraints(cursor, FmsaSnapshot._meta.db_table)
    assert indexes['fmsa_fetched_id_idx']['columns'] == ['fetched_at', 'id']


def test_bound_capture_query_budget_and_frozen_channel(book, django_assert_max_num_queries):
    from pam.accounts.dca_deduction import refresh_deductions
    from pam.accounts.dca_effects import capture_effects
    from pam.calculation.inputs import account_inputs
    from pam.calculation.capital_state import capture_capital
    _, owner, _, _ = book
    bind(book)
    refresh_deductions(owner.pk, at=AT)
    accounts = account_inputs(owner.pk)
    with django_assert_max_num_queries(5):
        effects = capture_effects(owner.pk, accounts, DAY, AT)
    assert effects['funds'] and sum(effects['cash'].values()) < 0
    state = capture_capital(owner.pk, DAY, AT, accounts)
    assert DIRECT in state['notices']['021707']
    assert state['spent_by_channel'][DIRECT] == state['spent']
