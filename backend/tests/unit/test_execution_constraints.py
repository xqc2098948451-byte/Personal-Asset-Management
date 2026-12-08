"""Execution feasibility must never act on strategy, accounts or orders."""
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
import importlib.util

import pytest
from pam.risk.rules import DataStatus

DAY = date(2026, 10, 19)
CHECKED = datetime(2026, 10, 19, 10, tzinfo=timezone.utc)


def api():
    assert importlib.util.find_spec('pam.market.purchase_constraints'), 'WU016 constraint contracts missing'
    assert importlib.util.find_spec('pam.market.execution_constraints'), 'WU016 execution evaluator missing'
    from pam.market.purchase_constraints import PurchaseConstraintFact
    from pam.market.execution_constraints import evaluate_purchase_constraint
    return PurchaseConstraintFact, evaluate_purchase_constraint


def fact(**changes):
    cls, _ = api()
    return replace(cls(share_code='019172', share_class='A', currency='CNY', channel='MANAGER_OWN_DIRECT',
        scope='NEW_PURCHASE', status='LIMITED', limit=Decimal('10'), limit_unit='CURRENCY_AMOUNT',
        effective_date=date(2026, 7, 27), source_date=date(2026, 7, 27), checked_at=CHECKED,
        fetched_at=datetime(2026, 10, 18, 14, tzinfo=timezone.utc), source_id='CSRC_EID',
        source_url='http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1543695',
        document_locator='page 2 exact-share daily account cap', evidence_hash='a'*64,
        parser_version='test-official-v1', revision='b'*64, supersedes=(), event_kind='RESTRICTION',
        aggregation_codes=('019172',), threshold_inclusive=None, provenance_json='{}'), **changes)


def evaluate(facts, **changes):
    _, fn = api()
    kwargs = dict(share_code='019172', share_class='A', currency='CNY', channel='MANAGER_OWN_DIRECT',
                  scope='NEW_PURCHASE', assessment_date=DAY, planned_amount=None,
                  source_ok=True, data_status=DataStatus.FRESH)
    kwargs.update(changes)
    return fn(tuple(facts), **kwargs)


def test_fresh_execution_flow_uses_no_business_io_environment_or_clock():
    """Source loaders and read-only IANA calendar data are library inputs only."""
    import json
    from pathlib import Path
    import subprocess
    import sys
    payload = fact().payload()
    code = r'''
import builtins, datetime, importlib.abc, json, os, pathlib, socket, sqlite3, sys, time, zoneinfo
from decimal import localcontext, ROUND_UP
from pathlib import Path
backend = Path.cwd().resolve()
base_prefix, venv_prefix = Path(sys.base_prefix).resolve(), Path(sys.prefix).resolve()
calendar_roots = tuple(Path(root).resolve() for root in zoneinfo.TZPATH)
def forbidden(*args, **kwargs):
    raise AssertionError('Forbidden execution side effect')
class Boundary(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'django','httpx','requests','apscheduler','QuantLib'} or fullname.endswith('.models') or fullname.startswith(('pam.accounts','pam.strategy')):
            raise AssertionError('Forbidden execution import: '+fullname)
sys.meta_path.insert(0,Boundary())
def audit(event,args):
    if event=='open':
        name, mode, flags = args
        path=Path(os.fsdecode(name)).resolve() if isinstance(name,(str,bytes)) else None
        if path is None or flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC):
            forbidden()
        module_source = path.suffix in {'.py','.pyc','.pyd'} and any(path.is_relative_to(root) for root in (backend,base_prefix,venv_prefix))
        calendar = (any(path.is_relative_to(root) for root in calendar_roots)
            or 'tzdata' in path.parts and 'zoneinfo' in path.parts and path.is_relative_to(venv_prefix))
        if not (module_source or calendar):
            forbidden()
sys.addaudithook(audit)
os.getenv = type(os.environ).get = type(os.environ).__getitem__ = forbidden
socket.socket.connect = socket.create_connection = forbidden
sqlite3.connect = forbidden
time.time = time.monotonic = time.perf_counter = forbidden
class ExplicitDate(datetime.date):
    today = classmethod(forbidden)
class ExplicitDatetime(datetime.datetime):
    now = utcnow = today = classmethod(forbidden)
datetime.date, datetime.datetime = ExplicitDate, ExplicitDatetime
from pam.market.purchase_constraints import PurchaseConstraintFact
from pam.market.execution_constraints import evaluate_purchase_constraint
payload = json.loads(PAYLOAD_JSON)
fact = PurchaseConstraintFact.from_payload(payload)
def run():
    return evaluate_purchase_constraint((fact,),share_code=fact.share_code,share_class=fact.share_class,
        currency=fact.currency,channel=fact.channel,scope=fact.scope,assessment_date=datetime.date(2026,10,19))
baseline = run()
assert baseline.execution_status=='CONSTRAINED' and baseline.feasible is True
with localcontext() as ambient:
    ambient.prec, ambient.rounding = 3, ROUND_UP
    assert run()==baseline
assert run()==baseline
assert not any(n.startswith(('django','httpx','requests','apscheduler','QuantLib','pam.accounts','pam.strategy')) for n in sys.modules)
print('PURE_EXECUTION_NO_BUSINESS_IO_ENVIRONMENT_OR_CLOCK')
'''.replace('PAYLOAD_JSON', repr(json.dumps(payload)))
    result = subprocess.run([sys.executable,'-B','-c',code],cwd=Path(__file__).resolve().parents[2],
        capture_output=True,text=True,timeout=30)
    assert result.returncode == 0, result.stdout+result.stderr
    assert 'PURE_EXECUTION_NO_BUSINESS_IO_ENVIRONMENT_OR_CLOCK' in result.stdout


@pytest.mark.parametrize('amount,feasible,reason', [
    (None, True, 'POSITIVE_PURCHASE_LIMIT'),
    (Decimal('5'), True, 'PLAN_WITHIN_LIMIT_SUBJECT_TO_AGGREGATION'),
    (Decimal('11'), False, 'PLAN_EXCEEDS_PURCHASE_LIMIT'),
    (Decimal('10'), True, 'PLAN_WITHIN_LIMIT_SUBJECT_TO_AGGREGATION'),
])
def test_positive_limit_preserves_purchasability_but_constrains_execution(amount, feasible, reason):
    result = evaluate([fact()], planned_amount=amount)
    assert result.execution_status == 'CONSTRAINED' and result.feasible is feasible
    assert result.reason == reason and result.limit == Decimal('10')


@pytest.mark.parametrize('changes', [{'share_code':'019173'}, {'share_class':'C'}, {'currency':'USD'},
                                   {'channel':'BANK'}, {'channel':'BROKER'}, {'scope':'CONVERSION_IN'}])
def test_other_exact_identity_or_channel_cannot_supply_a_constraint(changes):
    result = evaluate([fact()], **changes)
    assert result.execution_status == 'UNKNOWN' and result.feasible is None
    assert result.data_status == DataStatus.MISSING


def test_full_suspension_blocks_only_execution():
    result = evaluate([fact(status='SUSPENDED', limit=None, limit_unit=None)])
    assert result.execution_status == 'SUSPENDED' and result.feasible is False
    assert result.reason == 'CURRENT_OFFICIAL_SUSPENSION'


def test_open_and_explicit_no_blocking_restriction_are_normal():
    result = evaluate([fact(status='OPEN', limit=None, limit_unit=None)])
    assert result.execution_status == 'NORMAL' and result.feasible is True


def test_resume_must_explicitly_supersede_exact_suspension_and_preserve_its_limit():
    old = fact(status='SUSPENDED', limit=None, limit_unit=None)
    resumed = fact(revision='c'*64, supersedes=(old.revision,), event_kind='RESUMPTION',
                   effective_date=date(2026, 10, 19), source_date=date(2026, 10, 18), limit=Decimal('5'))
    result = evaluate([old, resumed], planned_amount=Decimal('6'))
    assert result.execution_status == 'CONSTRAINED' and result.feasible is False
    assert result.revisions == (resumed.revision,)


def test_later_positive_without_resumption_lineage_cannot_erase_suspension():
    old = fact(status='SUSPENDED', limit=None, limit_unit=None)
    positive = fact(revision='c'*64, effective_date=DAY, source_date=date(2026, 10, 18))
    result = evaluate([old, positive])
    assert result.execution_status == 'UNKNOWN' and result.data_status == DataStatus.CONFLICT


def test_current_official_suspension_has_precedence_over_old_positive():
    old = fact(status='OPEN', limit=None, limit_unit=None)
    pause = fact(status='SUSPENDED', limit=None, limit_unit=None, revision='c'*64,
                 effective_date=DAY, source_date=date(2026, 10, 18))
    assert evaluate([old, pause]).execution_status == 'SUSPENDED'


def test_same_date_conflict_is_not_last_fetch_wins():
    other = fact(revision='c'*64, limit=Decimal('20'))
    for rows in [(fact(), other), (other, fact())]:
        result = evaluate(rows)
        assert result.execution_status == 'UNKNOWN' and result.data_status == DataStatus.CONFLICT


def test_explicit_announcement_correction_resolves_old_same_date_fact():
    old = fact()
    corrected = fact(revision='c'*64, supersedes=(old.revision,), event_kind='CORRECTION',
                     source_date=date(2026, 7, 28), limit=Decimal('5'))
    result = evaluate([old, corrected], planned_amount=Decimal('6'))
    assert result.feasible is False and result.revisions == (corrected.revision,)


@pytest.mark.parametrize('changes', [{'source_ok':False}, {'data_status':DataStatus.STALE}])
def test_failed_check_and_stale_fallback_keep_fact_and_date_but_never_claim_feasible(changes):
    result = evaluate([fact()], **changes)
    assert result.execution_status == 'UNKNOWN' and result.feasible is None
    assert result.constraint_status == 'LIMITED' and result.effective_date == date(2026, 7, 27)
    assert result.data_status == DataStatus.STALE and result.limit == Decimal('10')


def test_unknown_is_explicit_and_not_available():
    result = evaluate([fact(status='UNKNOWN', limit=None, limit_unit=None)])
    assert result.execution_status == 'UNKNOWN' and result.feasible is None


def test_future_effective_event_does_not_replace_current_constraint():
    future = fact(status='SUSPENDED', limit=None, limit_unit=None, revision='c'*64,
                  effective_date=date(2026, 10, 20), source_date=DAY)
    result = evaluate([fact(), future])
    assert result.execution_status == 'CONSTRAINED' and result.limit == Decimal('10')
    assert evaluate([future]).execution_status == 'UNKNOWN'


def test_missing_effective_date_is_not_filled_from_fetch_time():
    result = evaluate([fact(effective_date=None)])
    assert result.execution_status == 'UNKNOWN' and result.feasible is None
    assert result.effective_date is None


def test_unknown_unit_stays_unresolved_and_explicit_boundary_is_honored():
    assert evaluate([fact(limit_unit=None)], planned_amount=Decimal('5')).feasible is None
    assert evaluate([fact(threshold_inclusive=True)], planned_amount=Decimal('10')).feasible is True
    assert evaluate([fact(threshold_inclusive=False)], planned_amount=Decimal('10')).feasible is False


@pytest.mark.parametrize('amount', [Decimal('0'), Decimal('-1'), Decimal('NaN'), 10.0])
def test_invalid_plan_amount_is_rejected(amount):
    with pytest.raises((ValueError, TypeError)):
        evaluate([fact()], planned_amount=amount)


def test_domain_function_has_no_strategy_mutation_or_trading_inputs():
    import inspect
    _, fn = api()
    assert set(inspect.signature(fn).parameters) == {'facts','share_code','share_class','currency','channel',
        'scope','assessment_date','planned_amount','source_ok','data_status'}
    before = fact()
    evaluate([before], planned_amount=Decimal('100'))
    assert before == fact()


def test_resumption_without_a_resolved_predecessor_is_not_a_new_permission():
    result = evaluate([fact(event_kind='RESUMPTION', status='OPEN', limit=None, limit_unit=None)])
    assert result.execution_status == 'UNKNOWN' and result.data_status == DataStatus.CONFLICT


def test_cross_channel_predecessor_cannot_resolve_a_suspension():
    old = fact(status='SUSPENDED', limit=None, limit_unit=None, channel='BANK')
    resumed = fact(revision='c'*64, event_kind='RESUMPTION', supersedes=(old.revision,),
                   effective_date=DAY, source_date=date(2026,10,18))
    assert evaluate([old, resumed]).data_status == DataStatus.CONFLICT


def test_conditional_feasibility_exposes_exact_channel_and_aggregate_scope():
    result = evaluate([fact(aggregation_codes=('019172','019173'))], planned_amount=Decimal('5'))
    assert result.conditional is True
    assert result.aggregation_codes == ('019172','019173')
    assert result.channel == 'MANAGER_OWN_DIRECT' and result.scope == 'NEW_PURCHASE'


def test_source_business_date_uses_explicit_shanghai_timezone_at_midnight():
    f = fact(source_date=DAY, effective_date=DAY,
             fetched_at=datetime(2026,10,18,16,tzinfo=timezone.utc),
             checked_at=datetime(2026,10,18,17,tzinfo=timezone.utc))
    assert evaluate([f]).execution_status == 'CONSTRAINED'
