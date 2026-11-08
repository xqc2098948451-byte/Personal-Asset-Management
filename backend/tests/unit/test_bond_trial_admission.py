import os
from pathlib import Path
import subprocess
import sys

import pytest


def test_host_admission_is_shared_between_processes_and_throttles_retries(tmp_path):
    from pam.calculation.bonds.admission import trial_admission
    database=tmp_path/'synthetic.sqlite3';database.write_bytes(b'not a live database')
    with trial_admission(1,database=database):
        script="""import os
os.environ['DJANGO_SETTINGS_MODULE']='pam.config.settings'
from pam.calculation.bonds.admission import trial_admission
try:
    with trial_admission(1,database=os.environ['SYNTHETIC_DB']):raise AssertionError('two workers admitted')
except ValueError as exc:
    assert str(exc)=='TRIAL_BUSY',str(exc)
"""
        completed=subprocess.run([sys.executable,'-c',script],env=dict(os.environ,SYNTHETIC_DB=str(database)),
            capture_output=True,text=True,timeout=15)
        assert completed.returncode==0,completed.stderr
    with pytest.raises(ValueError,match='TRIAL_RATE_LIMITED'):
        with trial_admission(1,database=database):pass
    # Metadata contains no submitted financial amounts or positions.
    assert database.with_name(database.name+'.bond-trial-1.lock').stat().st_size<=33


def test_cancellation_is_checked_during_computation(monkeypatch):
    from pam.calculation.bonds import budget
    from pam.calculation.bonds.portfolio_trial import portfolio_cost_return
    from tests.calculation.test_portfolio_trial import instrument,lot,DAY
    calls=[]
    def cancelled():calls.append(1);return len(calls)>5
    with pytest.raises(ValueError,match='TRIAL_DEADLINE'):
        with budget.calculation_budget(cancelled=cancelled):
            portfolio_cost_return([(instrument()['terms'],[lot()])],DAY)
    assert len(calls)>5
