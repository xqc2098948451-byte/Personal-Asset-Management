"""Real backend processes preserve interrupted synthetic work across release roots."""

from datetime import date
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
from urllib.request import urlopen
from urllib.error import HTTPError

from django.db import connections
import pytest

from tests.collector.test_retention_foundation import NOW, add, env, market_template  # noqa: F401
from tests.integration.test_linux_runtime import preflight_layout


def fingerprint(db, body_root):
    with sqlite3.connect('file:' + str(db) + '?mode=ro', uri=True) as conn:
        assert conn.execute('PRAGMA quick_check').fetchone()[0] == 'ok'
        assert not conn.execute('PRAGMA foreign_key_check').fetchall()
        rows = {name: sorted(map(repr, conn.execute('SELECT * FROM "' + name + '"')))
                for name, in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        schema = list(conn.execute('SELECT type,name,sql FROM sqlite_master ORDER BY type,name'))
    bodies = {str(p.relative_to(body_root)): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in body_root.rglob('*') if p.is_file()}
    return hashlib.sha256(json.dumps([rows, schema, bodies], sort_keys=True).encode()).hexdigest()


def test_release_switch_and_rollback_keep_nonempty_pending_state(env, tmp_path, monkeypatch):
    from pam.jobs.models import JobBatch, JobDefinition, JobRun

    protected = add(env, body=b'synthetic protected body')
    env['r'].pin_inputs('test-owner', 'release-preservation', [protected.pk],
        pin_class='CURRENT_CALCULATION', reason='synthetic release test', durable=True, require_body=True)
    pending = add(env, when=date(2020, 2, 2), body=b'synthetic interrupted body')
    decision = env['service'].body_candidate(pending.evidence.body_id, NOW)
    assert decision.eligible
    with monkeypatch.context() as patch:
        def interrupted(_identity):
            raise OSError('synthetic interruption before file removal')
        patch.setattr(env['store'], '_remove', interrupted)
        with pytest.raises(OSError, match='synthetic interruption'):
            with env['service']._prepared_body_prune(decision):
                pytest.fail('The interruption must prevent body removal')
    pending.evidence.body.refresh_from_db()
    assert pending.evidence.body.availability == 'PRUNING'
    assert pending.evidence.body.prune_intent is not None
    assert env['store'].path(pending.evidence.body_id).is_file()
    definition = JobDefinition.objects.create(job_key='synthetic-release-check',
        handler_key='synthetic-disabled', enabled=False, start_at=NOW, interval_seconds=60)
    run = JobRun.objects.create(definition=definition, scheduled_slot=NOW, status='RUNNING',
        config_version=1, checkpoint={'next_batch': 2, 'synthetic': True})
    JobBatch.objects.create(run=run, batch_key='first', checkpoint={'next_batch': 2},
        result={'committed_synthetic_rows': 1}, committed_at=NOW)
    connections.close_all()

    root = tmp_path / 'release-switch'
    root.mkdir(mode=0o700)
    process_env, old_backend, db, preflight = preflight_layout(root)
    process_env.pop('PAM_AUTH_DB_PATH', None)
    shutil.copyfile(env['db'], db)
    db.chmod(0o600)
    new_release = root / 'releases' / 'upgrade'
    shutil.copytree(old_backend.parent, new_release)
    expected = fingerprint(db, env['store'].root)
    # Only backend roots change; the synthetic schema/data/body/config are durable.
    for backend in (old_backend, new_release / 'backend', old_backend):
        selected = backend.parent
        runtime_env = {**process_env, 'PAM_RELEASE_ROOT': str(selected),
                       'PYTHONDONTWRITEBYTECODE': '1', 'PAM_TEST_ORIGIN': 'https://127.0.0.1:8443'}
        command = [str(selected) if value == str(old_backend.parent) else value for value in preflight]
        checked = subprocess.run(command, cwd=backend, env=runtime_env, capture_output=True, text=True)
        assert checked.returncode == 0, checked.stderr
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        process = subprocess.Popen([sys.executable, '-m', 'waitress',
            f'--listen=127.0.0.1:{port}', 'pam.config.wsgi:application'], cwd=backend,
            env=runtime_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(200):
                assert process.poll() is None, 'Backend exited before readiness'
                try:
                    with urlopen(f'http://127.0.0.1:{port}/alive/', timeout=1) as reply:
                        assert json.load(reply) == {'status': 'alive'}
                    break
                except HTTPError as error:
                    pytest.fail(f'Backend returned HTTP {error.code}')
                except OSError:
                    time.sleep(0.05)
            else:
                pytest.fail('Backend readiness timed out')
            assert fingerprint(db, env['store'].root) == expected
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        assert fingerprint(db, env['store'].root) == expected
