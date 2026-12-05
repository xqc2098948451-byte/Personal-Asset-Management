"""Read exact optional-source manifests and verify their durable setting bindings."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from pam.jobs.collection_scope import encoded
from .fund_product_summary_scope import BASE_PROFILE, BASE_RC, _config_bytes


def collector_job(key, job_key, start_at, config, *, interval_seconds=3600):
    return dict(id=str(uuid5(NAMESPACE_URL, key + BASE_PROFILE)), job_key=job_key, handler_key=job_key,
                enabled=True, config_version=1, config=config, version_bindings={key: 1, 'trial-runtime': 1},
                start_at=start_at, interval_seconds=interval_seconds, missed_policy='LATEST',
                misfire_grace_seconds=900, max_attempts=1)


def installed(value, current, expected, error):
    representation = encoded(value)
    if representation != encoded(expected) or current is not None and encoded(current) != representation:
        raise ValueError(error)
    return deepcopy(value)


def profile_enabled(value, profile):
    return value is not None and (profile is None or
        (profile.profile_sha256, profile.rc_manifest_sha256) == (BASE_PROFILE, BASE_RC))


class SourceSeal:
    def __init__(self, key, prefix):
        self.key = key
        self.prefix = prefix

    def load(self, root, value, previous, install):
        path = Path(root) / (self.key + '.json')
        if not path.exists() and not path.is_symlink():
            if value is not None or previous is not None:
                raise ValueError(self.prefix + '_CONFIG_REMOVED')
            return None
        raw = _config_bytes(path)
        binding = (str(path.absolute()), sha256(raw).hexdigest())
        if previous is not None and previous != binding:
            raise ValueError(self.prefix + '_CONFIG_CHANGED')
        from pam.config.trial_profile import strict_json

        install(strict_json(raw))
        return binding

    def require_live(self, expected, enabled, *, error=None):
        from pam.jobs.models import SystemSetting

        row = SystemSetting.objects.filter(pk=self.key).values_list('version', 'value').first()
        self._validate(row, expected, enabled, error)

    def require_sql(self, database, expected, enabled, *, error=None):
        row = database.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?', (self.key,)).fetchone()
        self._validate((row[0], json.loads(row[1])) if enabled and row and row[0] == 1 else None,
                       expected, enabled, error)

    def _validate(self, row, expected, enabled, error):
        if not enabled or row is None or row[0] != 1 or encoded(row[1]) != encoded(expected):
            raise ValueError(error or self.prefix + '_SETTING_MISMATCH')


def recheck_seal(binding, load):
    if binding is not None:
        load(Path(binding[0]).parent)
