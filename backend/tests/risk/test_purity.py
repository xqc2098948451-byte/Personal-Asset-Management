"""Fresh interpreter: deny infrastructure while evaluating every risk domain."""

import ast
from pathlib import Path
import subprocess
import sys


def test_risk_complete_flow_without_db_network_files_environment_or_clock():
    backend = Path(__file__).resolve().parents[2]
    code = r'''
import builtins, datetime, importlib.abc, os, pathlib, socket, sqlite3, sys, time, zoneinfo
from decimal import Decimal, localcontext, ROUND_UP

def forbidden(*args, **kwargs):
    raise AssertionError("Forbidden side effect")

class ImportBoundary(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'django', 'httpx', 'requests', 'apscheduler', 'QuantLib'} or fullname in {'pam.accounts', 'pam.strategy'} or fullname.endswith('.models'):
            raise AssertionError("Forbidden import: " + fullname)

sys.meta_path.insert(0, ImportBoundary())
builtins.open = forbidden
pathlib.Path.open = pathlib.Path.read_text = pathlib.Path.read_bytes = forbidden
os.getenv = type(os.environ).get = type(os.environ).__getitem__ = forbidden
socket.socket.connect = socket.socket.connect_ex = socket.create_connection = forbidden
sqlite3.connect = forbidden
time.time = time.time_ns = time.monotonic = time.perf_counter = forbidden

class ExplicitDate(datetime.date):
    today = classmethod(forbidden)

class ExplicitDatetime(datetime.datetime):
    now = utcnow = today = classmethod(forbidden)

datetime.date, datetime.datetime = ExplicitDate, ExplicitDatetime
from tests.calculation.helpers import ACCOUNT, DAY, D, STRATEGY, context
from pam.calculation.context import InputDate, Reason, make_metric
from pam.risk import *

def run():
    results = []
    for i, domain in enumerate((RiskDomain.ALLOCATION, RiskDomain.BOND_DURATION, RiskDomain.BOND_YTM, RiskDomain.LIQUIDITY)):
        unit = 'years' if domain == RiskDomain.BOND_DURATION else 'fraction'
        value = D('0.6') if i == 0 else None
        metric = make_metric(context(), value, unit, (InputDate('account', ACCOUNT, DAY),),
            (ACCOUNT,), inputs={'domain': domain}, reason=Reason.INPUT_MISSING if value is None else None)
        dep = DependencyInput('metric', metric, DataStatus.STALE, True, None, (), ())
        definition = RuleDefinition('rule_' + str(i), 'v1', domain, 'portfolio', True,
            ('metric', 'parameters'), unit, Applicability.APPLICABLE, None)
        rule = IntervalRule(definition, IntervalTarget(D('0.2'), D('0.4'), D('0.05'), D('0.1'), unit), 'metric', 'parameters')
        results.append(evaluate_interval(rule, strategy_version_ref=STRATEGY, dependencies=(dep,), ytm_mode=YTMMode.DISABLED))
    definition = RuleDefinition('qdii', 'v1', RiskDomain.EXECUTION, 'portfolio', True,
        ('metric', 'parameters'), 'execution_state', Applicability.APPLICABLE, None)
    rule = ExecutionRule(definition, ExecutionPolicy(((ExecutionState.SUSPENDED, RiskLevel.YELLOW),)), 'metric', 'parameters')
    dep = ExecutionInput('metric', ExecutionState.SUSPENDED, DataStatus.FRESH, True, None,
        (InputDate('account', ACCOUNT, DAY),), (ACCOUNT,))
    results.append(evaluate_execution(rule, strategy_version_ref=STRATEGY, dependencies=(dep,)))
    result = aggregate_risk(tuple(results), strategy_version_ref=STRATEGY,
        data_evaluation=DataEvaluation(DataStatus.STALE, ()), info_items=(InfoItem('explanation', 'manual_review', (), ()),))
    assert result.investment_risk_status == 'RED'
    assert not result.evaluation_coverage.complete and len(result.unknown_rules) == 2
    assert result.evaluation_coverage.not_applicable_rules == 1
    assert result.data_evaluation.data_status == 'STALE'
    assert result.known_findings[0].data_date == DAY
    return result

baseline = run()
with localcontext() as ambient:
    ambient.prec, ambient.rounding, ambient.Emax = 3, ROUND_UP, 9
    assert baseline == run()
assert baseline == run()
assert not any(n.startswith(('django', 'httpx', 'requests', 'apscheduler', 'QuantLib')) for n in sys.modules)
print('PURE_RISK_DETERMINISTIC_NO_SIDE_EFFECTS')
'''
    result = subprocess.run([sys.executable, "-S", "-c", code], cwd=backend,
        capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PURE_RISK_DETERMINISTIC_NO_SIDE_EFFECTS" in result.stdout


def test_risk_imports_remain_inside_stdlib_and_allowed_pure_modules():
    root = Path(__file__).resolve().parents[2] / "pam" / "risk"
    stdlib = {"dataclasses", "datetime", "decimal", "enum", "typing"}
    for path in root.glob("*.py"):
        if path.name == 'lifecycle.py':
            # WU021's persistence adapter is outside the frozen WU009 pure rules.
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                assert all(alias.name.split(".")[0] in stdlib for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and not node.level:
                assert node.module.split(".")[0] in stdlib or node.module.startswith("pam.calculation.") or node.module in {"pam.core.values", "pam.core.references"}
