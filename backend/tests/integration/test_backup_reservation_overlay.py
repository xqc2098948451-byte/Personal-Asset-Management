"""Closed reservation allowance; original actual-occupancy checks still apply."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import pytest

spec = importlib.util.spec_from_file_location('backup_reservation_operator', Path(__file__).resolve().parents[3] / 'ops/server/backup_proof_runtime.py')
operator = importlib.util.module_from_spec(spec); spec.loader.exec_module(operator)
GIB = 1024**3
profile = SimpleNamespace(limits={'minimum_free_bytes': 10*GIB})


def test_approved_reservation_accepts_measured_peak_and_preserves_original_point_checks(monkeypatch):
    calls=[]
    def original(*args, **kwargs):
        calls.append(kwargs); return 1167626912
    monkeypatch.setattr(operator.shutil, 'disk_usage', lambda p:SimpleNamespace(free=29*GIB))
    assert operator.reserved_capacity(original, profile, Path('/packages'), Path('/restores'), reserve=987453166, new_point=True)==1167626912
    assert calls==[{'reserve':0,'new_point':True}]


@pytest.mark.parametrize('used,reserve,free',[(GIB,2*GIB+1,29*GIB),(GIB,GIB,10*GIB)])
def test_reservation_limit_and_reserved_free_space_still_fail_closed(monkeypatch, used, reserve, free):
    from pam.backup.trial import TrialBackupError
    monkeypatch.setattr(operator.shutil, 'disk_usage', lambda p:SimpleNamespace(free=free))
    with pytest.raises(TrialBackupError):
        operator.reserved_capacity(lambda *a,**k:used, profile, Path('/packages'), Path('/restores'), reserve=reserve)


def test_original_actual_occupancy_failure_is_never_overridden():
    def original(*args, **kwargs):raise RuntimeError('original occupancy rejected')
    with pytest.raises(RuntimeError, match='original occupancy'):
        operator.reserved_capacity(original, profile, Path('/packages'), Path('/restores'), reserve=GIB)
