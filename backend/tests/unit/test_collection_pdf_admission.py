from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import multiprocessing
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from pam.jobs import calendar_collection_policy as policy, collection_context as context

AT = datetime(2026, 11, 7, 10, tzinfo=timezone.utc)


@pytest.fixture
def active(monkeypatch, tmp_path):
    database = tmp_path / 'collection.sqlite3'
    database.touch()
    from django.db import connection
    monkeypatch.setitem(connection.settings_dict, 'NAME', str(database))
    monkeypatch.setattr(policy, '_value', policy.expected_manifest(AT.isoformat()))
    now = [AT]
    monkeypatch.setattr(context, 'utc_now', lambda: now[0])
    return database, now


def test_pdf_admission_disabled_or_old_slot_keeps_original_timeout(monkeypatch):
    from pam.jobs.collection_pdf_admission import pdf_admission
    monkeypatch.setattr(policy, '_value', None)
    with pdf_admission(25) as limits:
        assert limits == dict(timeout=25)
    monkeypatch.setattr(policy, '_value', policy.expected_manifest(AT.isoformat()))
    with pdf_admission(25) as limits:
        assert limits == dict(timeout=25)
    with context.worker_context('fund-returns', AT-timedelta(hours=1), AT, lambda: pytest.fail('old guard')):
        with pdf_admission(25) as limits:
            assert limits == dict(timeout=25)


@pytest.mark.parametrize('module,name,original', [
    ('fund_announcements', 'extract_pdf', 20),
    ('fund_return_parsers', 'extract_report_pdf', 25),
])
def test_pdf_timeout_clamped_and_late_result_rejected(active, monkeypatch, module, name, original):
    from importlib import import_module
    parser = import_module('pam.market.'+module)
    _, now = active
    seen = []
    def parse(*args, **kwargs):
        seen.append(kwargs)
        now[0] += timedelta(seconds=3)
        return SimpleNamespace(returncode=0, stdout=b'valid text')
    monkeypatch.setattr(parser.subprocess, 'run', parse)
    with context.worker_context('fund-returns', AT, AT+timedelta(seconds=2), lambda: None):
        with pytest.raises(ValueError, match='COLLECTION_WORKER_EXPIRED'):
            getattr(parser, name)(b'%PDF-fixture')
    assert len(seen) == 1 and 0 < seen[0]['timeout'] <= 2 and seen[0]['timeout'] < original
    assert ('pass_fds' in seen[0]) == (os.name == 'posix')


def test_wait_checks_deadline_and_does_not_launch_pdf(active, monkeypatch):
    from pam.jobs import collection_pdf_admission as admission
    from pam.market import fund_return_parsers as parser
    database, now = active
    monkeypatch.setattr(parser.subprocess, 'run', lambda *a, **k: pytest.fail('late parse'))
    monkeypatch.setattr(admission.time, 'sleep', lambda delay: now.__setitem__(0, now[0]+timedelta(seconds=delay)))
    with admission._process_lock(admission._lock_path(database)) as acquired:
        assert acquired
        with context.worker_context('fund-returns', AT, AT+timedelta(seconds=.2), lambda: None):
            with pytest.raises(ValueError, match='COLLECTION_WORKER_EXPIRED'):
                parser.extract_report_pdf(b'%PDF-fixture')


def test_lock_path_rejects_nonregular(active):
    from pam.jobs import collection_pdf_admission as admission
    database, _ = active
    path = admission._lock_path(database)
    path.mkdir()
    with pytest.raises(ValueError, match='COLLECTION_PDF_LOCK_PATH'):
        with admission._process_lock(path):
            pass


def test_lock_path_rejects_symlink(active):
    from pam.jobs import collection_pdf_admission as admission
    database, _ = active
    path = admission._lock_path(database)
    try:
        path.symlink_to(database)
    except OSError:
        pytest.skip('Symlinks require local OS privilege')
    with pytest.raises(ValueError, match='COLLECTION_PDF_LOCK_PATH'):
        with admission._process_lock(path):
            pass


def test_admission_rejects_transaction_before_locking(active, monkeypatch):
    from django.db import connection
    from pam.jobs import collection_pdf_admission as admission
    database, _ = active
    monkeypatch.setattr(connection, 'in_atomic_block', True)
    with context.worker_context('fund-returns', AT, AT+timedelta(seconds=2), lambda: None):
        with pytest.raises(ValueError, match='COLLECTION_PDF_TRANSACTION'):
            with admission.pdf_admission(25):
                pytest.fail('transaction admitted')
    assert not admission._lock_path(database).exists()


def test_parser_failure_releases_admission(active, monkeypatch):
    from pam.jobs import collection_pdf_admission as admission
    from pam.market import fund_return_parsers as parser
    database, _ = active
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], kwargs['timeout'])
    monkeypatch.setattr(parser.subprocess, 'run', timeout)
    with context.worker_context('fund-returns', AT, AT+timedelta(seconds=2), lambda: None):
        with pytest.raises(ValueError, match='FUND_RETURN_PDF_TIMEOUT'):
            parser.extract_report_pdf(b'%PDF-fixture')
        with admission._process_lock(admission._lock_path(database)) as acquired:
            assert acquired is not None


def _hold_lock(database, ready):
    from pam.jobs.collection_pdf_admission import _lock_path, _process_lock
    with _process_lock(_lock_path(database)) as acquired:
        ready.put(bool(acquired))
        time.sleep(30)


def test_process_lock_is_exclusive_and_released_when_holder_killed(active):
    from pam.jobs.collection_pdf_admission import _lock_path, _process_lock
    database, _ = active
    mp = multiprocessing.get_context('spawn')
    ready = mp.Queue()
    holder = mp.Process(target=_hold_lock, args=(str(database), ready))
    holder.start()
    try:
        assert ready.get(timeout=10) is True
        with _process_lock(_lock_path(database)) as acquired:
            assert acquired is None
        holder.terminate()
        holder.join(10)
        assert not holder.is_alive()
        with _process_lock(_lock_path(database)) as acquired:
            assert acquired is not None
    finally:
        if holder.is_alive():
            holder.terminate()
        holder.join(10)


@pytest.mark.skipif(os.name != 'posix', reason='Linux flock descriptor inheritance')
def test_pdf_child_retains_flock_after_only_worker_pid_dies(active, tmp_path):
    from pam.jobs.collection_pdf_admission import _lock_path, _process_lock
    database, _ = active
    backend = str(Path(__file__).resolve().parents[2])
    ready = tmp_path / 'pdf-ready'
    script = '''import os,subprocess,sys,time
sys.path.insert(0,sys.argv[1])
os.environ['DJANGO_SETTINGS_MODULE']='pam.config.settings'
import django
django.setup()
from django.db import connection
from datetime import datetime,timedelta,timezone
from pathlib import Path
from pam.jobs import calendar_collection_policy as policy,collection_context as context
from pam.jobs.collection_pdf_admission import pdf_admission
at=datetime(2026,11,7,10,tzinfo=timezone.utc)
policy.install_policy(policy.expected_manifest(at.isoformat()))
context.utc_now=lambda:at
connection.settings_dict['NAME']=sys.argv[2]
with context.worker_context('fund-returns',at,at+timedelta(seconds=10),lambda:None),pdf_admission(10) as limits:
    limits.pop('timeout')
    child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(2)'],
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**limits)
    Path(sys.argv[3]).write_text(str(child.pid))
    time.sleep(10)
'''
    worker = subprocess.Popen([sys.executable, '-I', '-c', script, backend, str(database), str(ready)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        until = time.monotonic()+10
        while not ready.exists():
            assert worker.poll() is None, worker.stderr.read()
            assert time.monotonic() < until
            time.sleep(.05)
        assert int(ready.read_text()) > 0
        worker.kill(); worker.wait(timeout=5)
        with _process_lock(_lock_path(database)) as acquired:
            assert acquired is None
        until = time.monotonic()+5
        while True:
            with _process_lock(_lock_path(database)) as acquired:
                if acquired is not None:
                    break
            assert time.monotonic() < until
            time.sleep(.05)
    finally:
        if worker.poll() is None:
            worker.kill()
        worker.wait(timeout=5)
