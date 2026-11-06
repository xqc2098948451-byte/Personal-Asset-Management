from datetime import datetime,timedelta,timezone
from django.db import connection
from pathlib import Path
import json,subprocess,sys
import pytest
from pam.market.host_admission import acquire,defer,release

AT=datetime(2026,11,6,10,tzinfo=timezone.utc)


def test_lock_wait_resamples_clock_instead_of_false_rollback(strategy_disk,monkeypatch):
    from pam.market import host_admission as admission
    host='eid.csrc.gov.cn';end=AT+timedelta(minutes=15)
    assert acquire(host,'newer-worker',end,at=AT+timedelta(seconds=1))
    samples=iter((AT,AT+timedelta(seconds=2),AT+timedelta(seconds=3)))
    monkeypatch.setattr(admission,'utc_now',lambda:next(samples))
    assert admission.acquire(host,'older-delayed-worker',end)is False


def test_shared_fifo_budget_and_retry_after_survive_instances(strategy_disk):
    host='eid.csrc.gov.cn';end=AT+timedelta(minutes=15)
    assert acquire(host,'first',end,at=AT)
    assert not acquire(host,'second',end,at=AT)
    assert not acquire(host,'third',end,at=AT+timedelta(seconds=6))
    assert acquire(host,'second',end,at=AT+timedelta(seconds=6))
    defer(host,AT+timedelta(seconds=60),at=AT+timedelta(seconds=7))
    assert not acquire(host,'third',end,at=AT+timedelta(seconds=13))
    assert acquire(host,'third',end,at=AT+timedelta(seconds=60))
    assert not connection.in_atomic_block


def test_expired_dead_ticket_does_not_block_next_live_worker(strategy_disk):
    host='eid.csrc.gov.cn';end=AT+timedelta(minutes=15)
    assert acquire(host,'first',end,at=AT)
    assert not acquire(host,'dead',AT+timedelta(seconds=2),at=AT)
    assert acquire(host,'alive',end,at=AT+timedelta(seconds=6))
    assert not acquire(host,'cancelled',end,at=AT+timedelta(seconds=7))
    release(host,'cancelled')
    assert acquire(host,'next',end,at=AT+timedelta(seconds=12))
    with pytest.raises(ValueError):acquire('unapproved.example','bad',end,at=AT)


def test_two_isolated_python_processes_share_the_same_gate(strategy_disk):
    program='''
import sys,json
from datetime import datetime,timedelta
from django.conf import settings
settings.configure(INSTALLED_APPS=['pam.jobs'],USE_TZ=True,DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':sys.argv[1],'OPTIONS':{'transaction_mode':'IMMEDIATE','timeout':5}}})
import django;django.setup()
from pam.market.host_admission import acquire
at=datetime.fromisoformat(sys.argv[3]);print(json.dumps(acquire('eid.csrc.gov.cn',sys.argv[2],at+timedelta(minutes=1),at=at)))
'''
    database=str(connection.settings_dict['NAME'])
    def child(key,at):
        result=subprocess.run([sys.executable,'-c',program,database,key,at.isoformat()],capture_output=True,text=True,timeout=15)
        assert result.returncode==0,result.stderr[-1200:]
        return json.loads(result.stdout)
    assert child('process-one',AT)is True
    assert child('process-two',AT)is False
    assert child('process-two',AT+timedelta(seconds=6))is True
