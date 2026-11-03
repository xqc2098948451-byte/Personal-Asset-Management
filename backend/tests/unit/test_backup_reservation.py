from types import SimpleNamespace
import pytest

from pam.backup.reservation import reserved_capacity
from pam.backup.trial import TrialBackupError

GIB=1024**3

def original(profile, packages, restores, *, reserve, new_point):
    assert reserve == 0
    if profile.used > 2*GIB:
        raise TrialBackupError('TRIAL_PRIVATE_WRITE_PEAK_CAPACITY')
    if new_point and profile.points_full:
        raise TrialBackupError('TRIAL_PERSONAL_POINT_CAPACITY')
    return profile.used

def profile(used=1704720426):
    return SimpleNamespace(used=used,points_full=False,limits={'minimum_free_bytes':10*GIB})

def disk(monkeypatch,free=30*GIB):
    monkeypatch.setattr('pam.backup.reservation.shutil.disk_usage',lambda path:SimpleNamespace(free=free))

def test_real_forecast_above_three_gib_keeps_actual_cap(monkeypatch,tmp_path):
    disk(monkeypatch)
    assert reserved_capacity(original,profile(),tmp_path,tmp_path,reserve=1578190804)==1704720426

def test_four_gib_forecast_is_still_bounded(monkeypatch,tmp_path):
    disk(monkeypatch)
    p=profile()
    with pytest.raises(TrialBackupError,match='TRIAL_PRIVATE_WRITE_PEAK_CAPACITY'):
        reserved_capacity(original,p,tmp_path,tmp_path,reserve=4*GIB-p.used+1)

def test_actual_two_gib_budget_remains_authoritative(monkeypatch,tmp_path):
    disk(monkeypatch)
    with pytest.raises(TrialBackupError,match='TRIAL_PRIVATE_WRITE_PEAK_CAPACITY'):
        reserved_capacity(original,profile(2*GIB+1),tmp_path,tmp_path,reserve=0)

def test_original_point_count_and_new_point_flag_preserved(monkeypatch,tmp_path):
    disk(monkeypatch);p=profile();p.points_full=True
    with pytest.raises(TrialBackupError,match='TRIAL_PERSONAL_POINT_CAPACITY'):
        reserved_capacity(original,p,tmp_path,tmp_path,reserve=1,new_point=True)

def test_minimum_free_space_includes_full_reserve(monkeypatch,tmp_path):
    disk(monkeypatch,free=10*GIB+199)
    with pytest.raises(TrialBackupError,match='TRIAL_MINIMUM_FREE_CAPACITY'):
        reserved_capacity(original,profile(),tmp_path,tmp_path,reserve=200)

@pytest.mark.parametrize('reserve',[-1,True,1.5])
def test_invalid_nonzero_reservation_is_rejected(monkeypatch,tmp_path,reserve):
    disk(monkeypatch)
    with pytest.raises(TrialBackupError,match='TRIAL_PRIVATE_WRITE_PEAK_CAPACITY'):
        reserved_capacity(original,profile(),tmp_path,tmp_path,reserve=reserve)
