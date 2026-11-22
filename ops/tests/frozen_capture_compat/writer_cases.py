"""Synthetic disk fixtures made by the business writer at its frozen source commit."""
from pathlib import Path
import json
import os
import sqlite3
import pytest
from tests.collector.test_retention_foundation import env, market_template
from tests.calculation.test_publication import publication_env
from tests.integration import test_calculation_closure as closure

CASES = ['cash-v2', 'coverage-v2'] if os.environ.get('PROBE_V2') == '1' else ['cash', 'plan', 'coverage', 'zero']


@pytest.mark.parametrize('case', CASES)
def test_snapshot(publication_env, monkeypatch, case):
    from pam.calculation.models import InputCapture
    from pam.calculation.publication import calculate
    from django.db import connection
    if case == 'cash':
        closure.test_long_cash_ledger_captures_and_publishes_bounded_references(publication_env)
    elif case == 'cash-v2':
        closure.test_long_cash_ledger_captures_and_publishes_bounded_references(publication_env, monkeypatch, 12)
    elif case == 'plan':
        from pam.accounts.models import AccountConfirmation, DCAPlan, DCAPlanRevision, FundInstrument
        from pam.core.transactions import run_short_write
        from pam.calculation import inputs
        from pam.calculation.purchase_scope import purchase_input_ids
        from tests.collector.test_fund_disclosure_store import announcement, NOW
        from tests.calculation.test_publication import capture
        e = publication_env
        def add_plan():
            instrument = FundInstrument.objects.create(fund_code='019441')
            plan = DCAPlan.objects.create(owner=e['owner'], module='equity', fund=instrument)
            confirmation = AccountConfirmation.objects.get(owner=e['owner'], module='equity')
            return DCAPlanRevision.objects.create(plan=plan, confirmation=confirmation,
                logical_entity_type='dca_plan', logical_entity_id=plan.pk, as_of_date=confirmation.as_of_date,
                created_at=confirmation.confirmed_at, source_timezone='Asia/Shanghai',
                effective_date=confirmation.as_of_date, amount_minor=10000, active=True,
                frequency_kind='DAILY', frequency_schema_version=1)
        run_short_write(add_plan)
        announcement(e, amount='80')
        capture(e, valuation_date=NOW.date(), valuation_at=NOW, **purchase_input_ids(inputs.account_inputs(e['owner'].pk), NOW))
    elif case == 'zero':
        from tests.assessment_fixtures import fund, revise_fund
        from tests.calculation.test_publication import capture
        held = fund(publication_env, code='019441')
        revise_fund(publication_env, held, units=0)
        capture(publication_env, active_nav_only=True)
    else:
        closure.liability_capture(publication_env, cash='180', fixed=0, all_assets=False, include_bonds=True)
    cap = InputCapture.objects.get()
    manifest = json.loads(cap.manifest)
    assert 'purchase_scope_policy' in manifest
    if case in ('coverage', 'coverage-v2'):
        expected_policy = ('CONFIRMED_BONDS_AND_KNOWN_MONTHS_V1' if case == 'coverage'
                           else 'DATED_BOND_CONFIRMATION_AND_KNOWN_MONTHS_V2')
        assert manifest['coverage_evidence_policy'] == expected_policy
        assert 'cashflow_checkpoint' not in manifest
    if case in ('cash', 'cash-v2'):
        assert manifest['cashflow_checkpoint']['schema'] == ('cashflow-prefix-v1' if case == 'cash' else 'cashflow-prefix-v2')
    result = calculate(cap)
    if case not in ('cash', 'cash-v2'):
        from pam.calculation.publication import publish
        publish(result, owners=publication_env['owners'])
    root = Path(os.environ['PROBE_RESULTS'])
    from tests.result_digest import publication_digest
    expected = dict(id=str(cap.pk), rebalance=result.rebalance_manifest, financial=result.financial_manifest,
                    publication=publication_digest(cap, result))
    (root / (case + '.json')).write_text(json.dumps(expected), encoding='utf8')
    with sqlite3.connect(root / (case + '.db')) as to:
        connection.connection.backup(to)
