"""Install sealed risk code before its eager package initializer imports rules.

Pure stdlib, no runtime bootstrap or host operations. Call once during native
single-threaded startup, after checking code seals and before importing pam.risk.
A failed installation poisons this process deliberately: terminate it; never
reload or clear risk modules, which could mix incompatible Enum identities.
"""
import importlib
import importlib.util
from pathlib import Path
import sys
from types import ModuleType


def _require_unimported():
    if any(name == "pam.risk" or name.startswith("pam.risk.") for name in sys.modules):
        raise ValueError("NATIVE_RISK_ALREADY_IMPORTED")
    parent = sys.modules.get("pam")
    if parent is not None and hasattr(parent, "risk"):
        raise ValueError("NATIVE_RISK_ALREADY_IMPORTED")


def _validate_binding(package, overlay, base):
    try:
        if (sys.modules["pam.risk"] is not package
                or Path(package.__file__).resolve(strict=True) != overlay / "__init__.py"
                or list(package.__path__) != [str(overlay), str(base)]
                or list(package.__spec__.submodule_search_locations) != [str(overlay), str(base)]):
            raise ValueError()
        for name, module in tuple(sys.modules.items()):
            if not name.startswith("pam.risk."):
                continue
            relative = Path(*name.removeprefix("pam.risk.").split("."))
            candidates = [path for root in (overlay, base) for path in
                          (root / relative / "__init__.py", (root / relative).with_suffix(".py"))
                          if path.is_file()]
            if (not candidates or Path(module.__file__).resolve(strict=True) != candidates[0]
                    or Path(module.__spec__.origin).resolve(strict=True) != candidates[0]):
                raise ValueError()
        rules = sys.modules["pam.risk.rules"]
        if (Path(rules.__file__).resolve(strict=True) != overlay / "rules.py"
                or package.YTMMode is not rules.YTMMode
                or rules.YTMMode("WEIGHTED_BENCHMARK") is not rules.YTMMode.WEIGHTED_BENCHMARK
                or rules.YTMMode.WEIGHTED_BENCHMARK.value != "WEIGHTED_BENCHMARK"):
            raise ValueError()
        for name in package.__all__:
            if hasattr(rules, name) and getattr(package, name) is not getattr(rules, name):
                raise ValueError()
    except (AttributeError, KeyError, OSError, TypeError, ValueError):
        raise ValueError("NATIVE_RISK_BINDING_INVALID") from None


def install_risk_package(overlay_risk: Path, base_risk: Path) -> ModuleType:
    """Execute overlay __init__ with [overlay, base] already bound as its path.

    overlay must contain the sealed __init__.py and rules.py; unchanged siblings
    (aggregate/coverage) fall back to base. Existing package/child/cache identities
    are rejected intact, including prior failed installs. Returns pam.risk.
    """
    _require_unimported()
    try:
        overlay = Path(overlay_risk).resolve(strict=True)
        base = Path(base_risk).resolve(strict=True)
        if (not overlay.is_dir() or not base.is_dir()
                or not (overlay / "__init__.py").is_file()
                or not (overlay / "rules.py").is_file()):
            raise ValueError()
    except (OSError, TypeError, ValueError):
        raise ValueError("NATIVE_RISK_PATH_INVALID") from None

    parent = importlib.import_module("pam")
    _require_unimported()  # A parent initializer must not have imported old risk.
    spec = importlib.util.spec_from_file_location("pam.risk", overlay / "__init__.py",
                                                submodule_search_locations=[str(overlay), str(base)])
    if spec is None or spec.loader is None:
        raise ValueError("NATIVE_RISK_PATH_INVALID")
    package = importlib.util.module_from_spec(spec)
    # Registration precedes execution exactly as in a normal package import.
    # Keep these identities even if execution/validation fails; do not repair.
    sys.modules["pam.risk"] = package
    parent.risk = package
    spec.loader.exec_module(package)
    _validate_binding(package, overlay, base)
    return package
