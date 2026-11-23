"""Windows glue contracts only; no native namespace/cgroup execution claim."""
from pathlib import Path
import shlex
from types import SimpleNamespace
from uuid import UUID


def test_fixed_tmux_scope_launch_is_clean_and_parent_bound():
    from pam.config import trial_backup_bridge as b
    operation = UUID('00000000-0000-4000-8000-000000000001')
    argv = b.child_argv('weekly', operation, 4321)
    assert argv[:3] == ['/usr/bin/systemd-run', '--user', '--scope']
    for field in ('MemoryMax=256M', 'CPUQuota=32%', 'BindsTo=pam-trial-restore-check.service',
                  'After=pam-trial-restore-check.service', 'RuntimeMaxSec=3630'):
        assert field in argv
    command = b.launch_command('weekly', operation, 4321)
    assert command.startswith('umask 077; exec /usr/bin/env -i ')
    assert 'PAM_SECRET_KEY' not in command and 'web.env' not in command
    assert b.worker_argv('weekly')[-3:-1] == ['--verify-existing', '--identity-path']
    assert Path(b.worker_argv('weekly')[-1]).as_posix() == '/home/pamtest/pam-wu040/data/trial-exercise/keys/wu042-test-identity.txt'
    assert '--identity-path' not in b.worker_argv('daily')
    assert b.TIMEOUTS['daily'] == (3600, 3630, 3840)
    assert b.TIMEOUTS['weekly'] == (3600, 3630, 3840)
    assert b.WEEKLY_UNIT_RUNTIME_MAX_SECONDS == 3960


def test_worker_loads_only_fixed_application_variables_without_argv_secret(tmp_path, monkeypatch):
    from pam.config import trial_backup_bridge as b
    config = tmp_path / 'config'
    config.mkdir()
    monkeypatch.setattr(b, 'ROOT', tmp_path)
    monkeypatch.setattr(b, '_private_bytes', lambda path: path.read_bytes())
    fields = {name: 'synthetic' for name in b.APP_ENV}
    fields.update(PAM_SECRET_KEY='SYNTHETIC-SECRET-ONLY' * 3, DJANGO_SETTINGS_MODULE='pam.config.production',
        PAM_ENVIRONMENT='isolated_linux_test', PAM_TRANSPORT_MODE='https',
        PAM_RELEASE_ROOT=str(b.RELEASE), PAM_CONFIG_ROOT=str(config),
        PAM_DATA_ROOT=str(tmp_path / 'data'), PAM_DB_PATH=str(tmp_path / 'data/sqlite/pam-test.sqlite3'),
        PAM_TEST_ORIGIN='https://110.42.240.113')
    (config / 'web.env').write_text('\n'.join(k + '=' + shlex.quote(v) for k, v in fields.items()) + '\nUNRELATED_SECRET=ignored\n')
    result = b.application_env()
    assert result['PAM_SECRET_KEY'] == fields['PAM_SECRET_KEY']
    assert 'UNRELATED_SECRET' not in result
    assert 'SYNTHETIC-SECRET-ONLY' not in ' '.join(b.worker_argv('daily'))
    assert 'PAM_PG_LOCAL_SOCKET' not in result

    (config / 'postgresql-runtime.json').touch()
    import pytest

    with pytest.raises(b.BridgeRejected, match='FIXED_APPLICATION_ENV'):
        b.application_env()
    with (config / 'web.env').open('a') as stream:
        stream.write('PAM_DATABASE_BACKEND=postgresql\nPAM_PG_LOCAL_SOCKET=unexpected\n')
    result = b.application_env()
    assert result['PAM_DATABASE_BACKEND'] == 'postgresql'
    assert result['PAM_PG_LOCAL_SOCKET'] == '1'
    assert 'PAM_PG_LOCAL_SOCKET' not in b.launch_command('daily', UUID(int=1), 1234)
