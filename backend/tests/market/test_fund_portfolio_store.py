from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from django.db import IntegrityError, connection
from pam.market import fund_portfolio_store as store
from pam.market.fund_portfolio_collection import Disclosure
from pam.market.fund_portfolio_parsers import Position, Report
from pam.market.fund_portfolio_resolver import Candidate
from pam.market.fund_portfolio_transport import DocumentRequest
from tests.collector.test_retention_foundation import env, market_template

AT = datetime(2026, 10, 24, tzinfo=timezone.utc)
END = date(2026, 9, 30)


def sample(code='016452', target=True):
    item = Position('FUND', 'CN', '159525', 'ETF', Decimal('0.9500')) if target else Position(
        'EQUITY', 'US', 'NVDA', 'NVIDIA', Decimal('0.012'))
    return Report(code, (code, '016453') if target else (code,), 'FB030', END, (item,), item if target else None)


def seed(env, number=1, report=None):
    ev = store.archive_body(env['store'], env['owners'], 'document', b'%PDF-' + str(number).encode(),
                            at=AT+timedelta(minutes=number), write_guard=lambda: None)
    candidate = Candidate('016452', 'FB030', date(2026, 10, 20), DocumentRequest(str(number)), '2026年第3季度报告')
    return store.publish(Disclosure('016453', candidate, ev.body_id, report or sample()), ev,
                         write_guard=lambda: None)


def test_supersession_and_guards(env, monkeypatch):
    first, second = seed(env), seed(env, 2)
    assert second.payload['supersedes_id'] == str(first.pk)
    assert second.payload['target_etf']['weight_of_nav'] == '0.95'
    assert second.target_etf_code == '159525'
    assert store.FundShareParentEvidence.objects.count() == 4
    assert env['owners'].resolve(store.OWNER, str(first.evidence_id))
    monkeypatch.setattr(store, 'parse_report', lambda raw, **kw: sample() if raw == b'%PDF-1' else None)
    assert store.replay(env['store'], first.evidence, share_code='016453', parent_code='016452') == sample()
    with pytest.raises(IntegrityError), connection.cursor() as cursor:
        cursor.execute("UPDATE market_fundportfoliodisclosure SET parent_code='111111'")


@pytest.mark.parametrize('weight', ['0.950', '0e95', '0095', '.95', '1.1', '1E-3', 'NaN', 0.95])
def test_noncanonical_weight(env, weight):
    row = seed(env)
    row.payload['holdings'][0]['weight_of_nav'] = weight
    row.payload_hash = store.digest(row.payload)
    with pytest.raises(ValueError, match='POSITION'):
        row.clean()


def test_publication_rolls_back_all_mappings(env, monkeypatch):
    prior = seed(env)
    original = store.FundShareParentEvidence.clean

    def fail(self):
        original(self)
        if self.share_code == '016453':
            raise ValueError('bad mapping')
    monkeypatch.setattr(store.FundShareParentEvidence, 'clean', fail)
    with pytest.raises(ValueError, match='bad mapping'):
        seed(env, 2)
    assert store.FundPortfolioDisclosure.objects.get() == prior
    assert store.FundShareParentEvidence.objects.count() == 2
