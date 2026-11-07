"""Exact dividend NAV publication on the migrated market database."""
from datetime import datetime, timezone
from datetime import timedelta
import sqlite3

from pam.backup import split_all_sources_contract as backup_contract
from pam.backup.split_contract import projection as personal_projection
from pam.market.dividend_live_collection import run_collection
from pam.market.dividend_live_nav import catalog, new_codes, resolve_contract
from pam.market.http import PublicResponse
from pam.market.observations import select_latest
from tests.collector.test_retention_foundation import env, market_template


SLOT = datetime(2026, 11, 8, 10, tzinfo=timezone.utc)


def detail(parent, value='1.2345'):
    identity = catalog()
    name = identity['parents'][parent]['fund_name']
    sections = []
    for number, (code, row) in enumerate(sorted(identity['shares'].items()), 1):
        if row['parent_code'] != parent:
            continue
        sections.append(
            f'<div id="isShowClassification{number}"><table>'
            f'<tr><td>净值日报{row["share_name"]}({code})</td><td>'
            f'<a href="list_net_classification.do?fundCode={parent}&amp;classification={row["classification"]}">更多</a>'
            '</td></tr><tr><td>估值日期</td><td>单位净值</td><td>累计净值</td></tr>'
            f'<tr><td>2026-11-06</td><td>{value}</td><td>1.5000</td></tr></table></div>')
    return (f'<span id="sp_fundCode">{parent}</span><span id="sp_fundName">{name}</span>'
            + ''.join(sections)).encode()


class Reader:
    blocked = False

    def __init__(self, body, at=SLOT):
        self.body = body
        self.at = at
        self.calls = 0

    def get(self, request, *, guard):
        guard()
        self.calls += 1
        return PublicResponse(self.body, {'content-type': 'text/html'},
                              request.url.replace('https://', 'http://', 1), self.at)


def test_parent_fetch_publishes_exact_shares_and_preserves_conflict(env, monkeypatch):
    from pam.market import dividend_live_scope
    from pam.market.models import Observation, RetentionPin

    monkeypatch.setattr(dividend_live_scope, 'slot_parents', lambda slot: ('009051',))
    from pam.market import dividend_live_collection
    monkeypatch.setattr(dividend_live_collection, 'utc_now', lambda: SLOT)
    first = Reader(detail('009051'))
    outcome = run_collection(slot=SLOT, codes=new_codes(), store=env['store'],
        owners=env['owners'], guard=lambda: None, write_guard=lambda: None, transport=first)
    assert outcome['attempted'] == 1 and outcome['accepted'] == 3 and outcome['failed'] == 0
    assert first.calls == 1 and Observation.objects.count() == 3
    for code in ('009051', '009052', '022925'):
        contract = resolve_contract(code)
        row = Observation.objects.get(source__identifier=contract.spec.identifier)
        row.clean()
        selected = select_latest(row.source_id, contract.key)
        assert selected.status == 'ACCEPTED' and selected.rows[0].pk == row.pk
    assert RetentionPin.objects.filter(owner_id='wu013-fund-nav').count() >= 3

    cutoff = (SLOT + timedelta(days=1)).isoformat()
    with sqlite3.connect(env['db']) as db:
        personal = personal_projection(db)
        tables = backup_contract.select_projection(db, cutoff, personal)[0]
    backup_contract.validate_semantics(tables, cutoff, personal)
    backup_contract.validate_body_provenance(tables, env['store'].read, cutoff)

    later = SLOT + timedelta(hours=1)
    monkeypatch.setattr(dividend_live_collection, 'utc_now', lambda: later)
    changed = Reader(detail('009051', '1.3333'), at=later)
    outcome = run_collection(slot=later, codes=new_codes(), store=env['store'],
        owners=env['owners'], guard=lambda: None, write_guard=lambda: None, transport=changed)
    assert outcome['failed'] == 1
    contract = resolve_contract('009051')
    row = Observation.objects.get(source__identifier=contract.spec.identifier, payload__unit_nav='1.2345')
    assert select_latest(row.source_id, contract.key).status == 'CONFLICT'
