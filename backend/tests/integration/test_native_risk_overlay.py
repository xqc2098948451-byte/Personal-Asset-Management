"""Fresh interpreters exercise native overlay startup without private runtimes."""
import json
from pathlib import Path
import subprocess
import sys
import textwrap

import pytest


ROOT = Path(__file__).resolve().parents[3]
HELPER = ROOT / "ops/server/native_risk_overlay.py"


@pytest.fixture
def packages(tmp_path):
    base = tmp_path / "base/pam/risk"
    overlay = tmp_path / "overlay/risk"
    base.mkdir(parents=True)
    overlay.mkdir(parents=True)
    (base.parent / "__init__.py").write_text("", encoding="utf-8")
    initializer = "from .aggregate import RiskEvaluation\nfrom .rules import YTMMode, RiskLevel\n__all__ = ['RiskEvaluation', 'YTMMode', 'RiskLevel']\n"
    (base / "__init__.py").write_text(initializer, encoding="utf-8")
    (overlay / "__init__.py").write_text(initializer + "OVERLAY_INIT_EXECUTED = True\n", encoding="utf-8")
    old = "from enum import StrEnum\nclass YTMMode(StrEnum):\n    DISABLED = 'DISABLED'\nclass RiskLevel(StrEnum):\n    GREEN = 'GREEN'\n"
    (base / "rules.py").write_text(old, encoding="utf-8")
    (overlay / "rules.py").write_text(old.replace("    DISABLED = 'DISABLED'", "    DISABLED = 'DISABLED'\n    WEIGHTED_BENCHMARK = 'WEIGHTED_BENCHMARK'"), encoding="utf-8")
    (base / "aggregate.py").write_text("from .rules import RiskLevel, YTMMode\nclass RiskEvaluation:\n    mode_type = YTMMode\n    level_type = RiskLevel\n", encoding="utf-8")
    return base, overlay


def child(packages, body):
    base, overlay = packages
    program = "\n".join((
        "import importlib, importlib.util, json, sys",
        "from pathlib import Path",
        f"base = Path({str(base)!r})",
        f"overlay = Path({str(overlay)!r})",
        "sys.path.insert(0, str(base.parent.parent))",
        f"spec = importlib.util.spec_from_file_location('native_risk_overlay', {str(HELPER)!r})",
        "helper = importlib.util.module_from_spec(spec)",
        "assert spec is not None and spec.loader is not None",
        "spec.loader.exec_module(helper)",
        textwrap.dedent(body),
    ))
    result = subprocess.run([sys.executable, "-I", "-B", "-c", program],
                            capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout)


def test_overlay_paths_precede_eager_init_and_preserve_one_enum_identity(packages):
    result = child(packages, """
        package = helper.install_risk_package(overlay, base)
        from pam.risk import YTMMode, RiskLevel, RiskEvaluation
        from pam.risk.rules import YTMMode as rules_mode, RiskLevel as rules_level
        import pam, pam.risk.aggregate as aggregate
        assert package is pam.risk
        assert package.OVERLAY_INIT_EXECUTED is True
        assert YTMMode is rules_mode is aggregate.YTMMode is RiskEvaluation.mode_type
        assert RiskLevel is rules_level is aggregate.RiskLevel is RiskEvaluation.level_type
        assert YTMMode('WEIGHTED_BENCHMARK') is YTMMode.WEIGHTED_BENCHMARK
        print(json.dumps(dict(package=str(Path(package.__file__).resolve()),
            rules=str(Path(sys.modules['pam.risk.rules'].__file__).resolve()),
            aggregate=str(Path(aggregate.__file__).resolve()),
            search=list(package.__path__))))
    """)
    base, overlay = packages
    assert result == dict(package=str(overlay / "__init__.py"), rules=str(overlay / "rules.py"),
                          aggregate=str(base / "aggregate.py"), search=[str(overlay), str(base)])


@pytest.mark.parametrize("preload", ["package", "orphan_child", "none_child"])
def test_prior_risk_import_or_cache_entry_is_rejected_without_replacement(packages, preload):
    result = child(packages, f"""
        import types
        if {preload!r} == 'package':
            old = importlib.import_module('pam.risk')
            old_mode = old.YTMMode
        elif {preload!r} == 'orphan_child':
            old = types.ModuleType('pam.risk.rules')
            sys.modules['pam.risk.rules'] = old
        else:
            old = None
            sys.modules['pam.risk.rules'] = None
        before = {{name: module for name, module in sys.modules.items() if name == 'pam.risk' or name.startswith('pam.risk.')}}
        try:
            helper.install_risk_package(overlay, base)
        except ValueError as error:
            assert str(error) == 'NATIVE_RISK_ALREADY_IMPORTED'
        else:
            raise AssertionError('old risk identity must not be replaced')
        after = {{name: module for name, module in sys.modules.items() if name == 'pam.risk' or name.startswith('pam.risk.')}}
        assert before.keys() == after.keys()
        assert all(after[name] is module for name, module in before.items())
        if {preload!r} == 'package':
            assert old.YTMMode is old_mode
            assert 'WEIGHTED_BENCHMARK' not in old_mode.__members__
        print(json.dumps(dict(rejected=True)))
    """)
    assert result == dict(rejected=True)


@pytest.mark.parametrize("broken", ["missing_member", "wrong_export", "foreign_module"])
def test_invalid_overlay_fails_closed_and_cannot_be_reinstalled(packages, broken):
    base, overlay = packages
    if broken == "missing_member":
        (overlay / "rules.py").write_bytes((base / "rules.py").read_bytes())
    elif broken == "wrong_export":
        with (overlay / "__init__.py").open("a", encoding="utf-8") as handle:
            handle.write("class YTMMode:\n    WEIGHTED_BENCHMARK = 'WEIGHTED_BENCHMARK'\n")
    else:
        foreign = base.parent.parent.parent / "foreign.py"
        foreign.write_text("", encoding="utf-8")
        with (overlay / "__init__.py").open("a", encoding="utf-8") as handle:
            handle.write(f"import sys\nsys.modules['pam.risk.rules'].__file__ = {str(foreign)!r}\n")
    assert child(packages, """
        try:
            helper.install_risk_package(overlay, base)
        except ValueError as error:
            assert str(error) == 'NATIVE_RISK_BINDING_INVALID'
        else:
            raise AssertionError('invalid overlay accepted')
        try:
            helper.install_risk_package(overlay, base)
        except ValueError as error:
            assert str(error) == 'NATIVE_RISK_ALREADY_IMPORTED'
        else:
            raise AssertionError('failed process must not repair identities')
        print(json.dumps(dict(rejected=True)))
    """) == dict(rejected=True)


def test_real_repository_eager_init_exports_weighted_mode_with_base_fallbacks(tmp_path):
    actual = ROOT / "backend/pam/risk"
    overlay = tmp_path / "real-overlay/risk"
    overlay.mkdir(parents=True)
    for name in ("__init__.py", "rules.py"):
        (overlay / name).write_bytes((actual / name).read_bytes())
    result = child((actual, overlay), """
        package = helper.install_risk_package(overlay, base)
        from pam.risk import YTMMode, RiskLevel, RiskEvaluation
        import pam.risk.rules as rules
        import pam.risk.aggregate as aggregate
        assert YTMMode is rules.YTMMode
        assert RiskLevel is rules.RiskLevel is aggregate.RiskLevel
        assert RiskEvaluation is aggregate.RiskEvaluation
        assert YTMMode('WEIGHTED_BENCHMARK') is YTMMode.WEIGHTED_BENCHMARK
        assert Path(rules.__file__).resolve() == overlay / 'rules.py'
        assert Path(aggregate.__file__).resolve() == base / 'aggregate.py'
        print(json.dumps(dict(mode=YTMMode.WEIGHTED_BENCHMARK.value)))
    """)
    assert result == dict(mode="WEIGHTED_BENCHMARK")
