import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


BACKEND = Path(__file__).resolve().parents[2]
FORMAL_ENV = {
    'DJANGO_SETTINGS_MODULE': 'pam.config.formal',
    'PAM_ENVIRONMENT': 'formal',
    'PAM_SECRET_KEY': 's' * 50,
    'PAM_FORMAL_ORIGIN': 'https://formal.example',
    'PAM_PG_CAPABILITY_KEY': 'a' * 64,
    'PAM_FORMAL_PG_DATABASE': 'pam_formal_settings_test',
    'PAM_FORMAL_PG_USER': 'pam_formal_settings_test',
    'PAM_FORMAL_PG_PASSWORD': 'test-password-only',
}


def load_formal_settings(**overrides):
    # Django's base settings may already be imported in the pytest process.
    env = {name: value for name, value in os.environ.items() if not name.startswith('PAM_')}
    return subprocess.run(
        [sys.executable, '-B', '-c', '''
import json
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

try:
    result = [settings.PAM_DISPLAY_SNAPSHOTS_ENABLED, settings.PAM_PG_SCHEDULER_ENABLED,
              settings.DATABASES['default'].get('CONN_MAX_AGE'), settings.DATABASES['default']['CONN_HEALTH_CHECKS']]
except ImproperlyConfigured as exc:
    raise SystemExit(str(exc)) from None
print(json.dumps(result))
'''],
        cwd=BACKEND, env={**env, **FORMAL_ENV, **overrides},
        capture_output=True, text=True, timeout=15,
    )


def test_formal_defaults_enable_snapshots_and_disable_scheduler_and_connection_reuse():
    result = load_formal_settings()
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == [True, False, 0, False]


@pytest.mark.parametrize('age', [0, 1, 3600])
def test_formal_accepts_explicit_switches_and_bounded_connection_age(age):
    result = load_formal_settings(PAM_DISPLAY_SNAPSHOTS_ENABLED='false',
                                  PAM_FORMAL_SCHEDULER_ENABLED='1',
                                  PAM_FORMAL_CONN_MAX_AGE=str(age))
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == [False, True, age, age > 0]


@pytest.mark.parametrize(('name', 'value', 'expected_error'), [
    ('PAM_DISPLAY_SNAPSHOTS_ENABLED', '', 'PAM_DISPLAY_SNAPSHOTS_ENABLED must be true or false.'),
    ('PAM_DISPLAY_SNAPSHOTS_ENABLED', 'True', 'PAM_DISPLAY_SNAPSHOTS_ENABLED must be true or false.'),
    ('PAM_DISPLAY_SNAPSHOTS_ENABLED', '1', 'PAM_DISPLAY_SNAPSHOTS_ENABLED must be true or false.'),
    ('PAM_DISPLAY_SNAPSHOTS_ENABLED', 'false ', 'PAM_DISPLAY_SNAPSHOTS_ENABLED must be true or false.'),
    ('PAM_FORMAL_SCHEDULER_ENABLED', '', 'Invalid formal setting: PAM_FORMAL_SCHEDULER_ENABLED.'),
    ('PAM_FORMAL_SCHEDULER_ENABLED', 'true', 'Invalid formal setting: PAM_FORMAL_SCHEDULER_ENABLED.'),
    ('PAM_FORMAL_SCHEDULER_ENABLED', '2', 'Invalid formal setting: PAM_FORMAL_SCHEDULER_ENABLED.'),
    ('PAM_FORMAL_SCHEDULER_ENABLED', '0 ', 'Invalid formal setting: PAM_FORMAL_SCHEDULER_ENABLED.'),
    ('PAM_FORMAL_CONN_MAX_AGE', '', 'Invalid formal setting: PAM_FORMAL_CONN_MAX_AGE.'),
    ('PAM_FORMAL_CONN_MAX_AGE', '-1', 'Invalid formal setting: PAM_FORMAL_CONN_MAX_AGE.'),
    ('PAM_FORMAL_CONN_MAX_AGE', '3601', 'Invalid formal setting: PAM_FORMAL_CONN_MAX_AGE.'),
    ('PAM_FORMAL_CONN_MAX_AGE', '1.5', 'Invalid formal setting: PAM_FORMAL_CONN_MAX_AGE.'),
    ('PAM_FORMAL_CONN_MAX_AGE', ' 1', 'Invalid formal setting: PAM_FORMAL_CONN_MAX_AGE.'),
    ('PAM_FORMAL_CONN_MAX_AGE', '1_0', 'Invalid formal setting: PAM_FORMAL_CONN_MAX_AGE.'),
    ('PAM_FORMAL_CONN_MAX_AGE', '9' * 5000, 'Invalid formal setting: PAM_FORMAL_CONN_MAX_AGE.'),
])
def test_formal_rejects_invalid_environment_values(name, value, expected_error):
    result = load_formal_settings(**{name: value})
    assert result.returncode == 1
    assert result.stderr.strip() == expected_error


@pytest.mark.parametrize('restore_settings', [{}, {'PAM_MANAGED_RESTORE_DATABASE': 'pam_formal_restore_test'}])
def test_scheduler_stays_disabled_on_restore_databases(restore_settings):
    result = load_formal_settings(PAM_FORMAL_PG_DATABASE='pam_formal_restore_test',
                                  PAM_FORMAL_SCHEDULER_ENABLED='1', **restore_settings)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == [True, False, 0, False]
