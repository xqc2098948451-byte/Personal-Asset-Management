"""Fresh interpreter with no site packages; deny side effects at runtime."""

import ast
from pathlib import Path
import subprocess
import sys


def test_complete_calculation_flow_without_database_network_files_environment_or_clock():
    backend = Path(__file__).resolve().parents[2]
    code = r'''
import builtins, datetime, importlib.abc, os, pathlib, socket, sqlite3, sys, time, zoneinfo
from decimal import localcontext, ROUND_UP, InvalidOperation, Decimal

def forbidden(*args, **kwargs):
    raise AssertionError("Forbidden side effect")

class ImportBoundary(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'django', 'httpx', 'requests', 'apscheduler', 'QuantLib'} or fullname in {'pam.core.models', 'pam.accounts', 'pam.strategy'} or fullname.endswith('.models'):
            raise AssertionError("Forbidden import: " + fullname)

sys.meta_path.insert(0, ImportBoundary())
# Imports require Python's source loader; calculation code cannot use filesystem APIs.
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
from tests.calculation.helpers import context, D
from tests.calculation.test_valuation import holding, fx
from tests.calculation.test_allocation import vector
from tests.calculation.test_goals import goal
from tests.calculation.test_drawdown import series
from pam.calculation.valuation import value_fund
from pam.calculation.allocation import calculate_allocation, distance_to_interval
from pam.calculation.goals import assess_goal, project_assets
from pam.calculation.drawdown import maximum_drawdown

def run():
    ctx, inputs = vector()
    valued = value_fund(ctx, holding(nav_currency='USD', fx=fx()))
    allocation = calculate_allocation(ctx, inputs)
    assessed = assess_goal(ctx, allocation, goal())
    drawdown = maximum_drawdown(ctx, series())
    assert valued.market_value.value == D('175')
    assert allocation.personal_total.value == D('105')
    assert assessed.completion.value == D('0.7')
    assert drawdown.loss_magnitude_fraction.value == D('0.25')
    assert distance_to_interval(D('0.6'), D('0.2'), D('0.4')) == D('0.2')
    assert project_assets(D('100'), D('0'), D('10'), D('5')) == D('150')
    return valued, allocation, assessed, drawdown

baseline = run()
with localcontext() as ambient:
    ambient.prec = 3
    ambient.rounding = ROUND_UP
    ambient.Emax = 9
    ambient.traps[InvalidOperation] = False
    assert baseline == run()
assert baseline == run()
assert not any(n.startswith(('django', 'httpx', 'requests', 'apscheduler', 'QuantLib')) for n in sys.modules)
print('PURE_FLOW_DETERMINISTIC_NO_SIDE_EFFECTS')
'''
    # Fixture modules use pytest only to declare tests; supply a minimal decorator
    # during this isolated run so no third-party package is needed at all.
    shim = "import types\np = types.ModuleType('pytest')\np.mark = types.SimpleNamespace(parametrize=lambda *a, **k: lambda f: f)\nsys.modules['pytest'] = p\n"
    code = code.replace("from tests.calculation.helpers import", shim + "from tests.calculation.helpers import")
    result = subprocess.run([sys.executable, "-S", "-c", code], cwd=backend,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PURE_FLOW_DETERMINISTIC_NO_SIDE_EFFECTS" in result.stdout


def test_calculation_imports_stay_inside_pure_stdlib_and_core_values_references():
    root = Path(__file__).resolve().parents[2] / "pam" / "calculation"
    allowed_stdlib = {"dataclasses", "datetime", "decimal", "enum", "hashlib", "json", "collections", "re", "typing"}
    for path in root.glob("*.py"):
        # WU021 explicitly registers this namespace as a Django app. These
        # infrastructure adapters are outside the unchanged WU008 pure boundary.
        if path.name in {'apps.py', 'models.py', 'inputs.py', 'assessment.py', 'publication.py'}:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                assert all(alias.name.split(".")[0] in allowed_stdlib for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and not node.level:
                assert node.module.split(".")[0] in allowed_stdlib or node.module in {"pam.core.values", "pam.core.references"}
