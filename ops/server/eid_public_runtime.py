"""One scheduler: reviewed public EID transport and the existing SOURCE05 provider."""
from pathlib import Path
from hashlib import sha256
import importlib.util
import json
import os
import stat
import sys

ROOT = Path('/home/pamtest/pam-wu040')
BASE = ROOT / 'releases/wu042-v2-a22d7575a3908f5304e69377309f65a754018800'
RC = '9ff5dd5050d557a3d38378f231778ea47120f5e935d1abc02e9fae572fd6d5e3'
SOURCE05 = ROOT / 'releases/source05-nav-bedd7343dfdec84d32bb1ab541c6db7ed2c420c8'
SOURCE05_MANIFEST = '0b4dbb691bb4231322e28fd81a21ceb264bbde9fa4db1947104cfd21bccead96'
FUND_KEYS = ('fund-nav-refresh', 'fund-universe-refresh', 'purchase-constraint-refresh')


def checked(path):
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('EID_EXTENSION_LINK')
    info = path.stat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 1006
            or info.st_mode & 0o077 or info.st_nlink != 1 or info.st_size > 1024 * 1024):
        raise ValueError('EID_EXTENSION_PRIVATE_FILE')
    return path.read_bytes()


def load_extension(manifest_sha):
    here = Path(__file__).resolve().parent
    raw = checked(here / 'manifest.json')
    if sha256(raw).hexdigest() != manifest_sha or os.getuid() != 1006:
        raise ValueError('EID_EXTENSION_MANIFEST')
    value = json.loads(raw)
    if (value['kind'] != 'ConfirmedEIDPublicTransportExtensionV1'
            or value['base_release'] != str(BASE) or value['base_rc_sha256'] != RC
            or value['source05_provider'] != str(SOURCE05)
            or value['source05_manifest_sha256'] != SOURCE05_MANIFEST
            or value['eid_scheme'] != 'http'
            or set(value['python_files']) != {'eid_public_runtime.py'}):
        raise ValueError('EID_EXTENSION_BINDING')
    if sha256(checked(here / 'eid_public_runtime.py')).hexdigest() != value['python_files']['eid_public_runtime.py']:
        raise ValueError('EID_EXTENSION_HASH')
    source05_raw = checked(SOURCE05 / 'manifest.json')
    if sha256(source05_raw).hexdigest() != SOURCE05_MANIFEST:
        raise ValueError('EID_SOURCE05_MANIFEST')
    source05_manifest = json.loads(source05_raw)
    if sha256(checked(SOURCE05 / 'source05_navigation_runtime.py')).hexdigest() != source05_manifest['python_files']['source05_navigation_runtime.py']:
        raise ValueError('EID_SOURCE05_RUNTIME')
    spec = importlib.util.spec_from_file_location('verified_existing_source05_provider', SOURCE05 / 'source05_navigation_runtime.py')
    provider = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(provider)
    quote_module = provider.load_extension(SOURCE05_MANIFEST)
    return provider, quote_module


def fund_handlers(profile):
    from django.utils import timezone
    from pam.jobs.trial_runtime import check_job_scope
    from pam.market.collection_reports import write_collection_report
    from pam.market.confirmed_funds import ConfirmedFundCollectors
    from pam.market.eid_transport import EIDHTTP
    from pam.market.evidence import BodyStore
    from pam.market.retention import OwnerRegistry
    store, owners = BodyStore(profile.data_root / 'raw-bodies'), OwnerRegistry()
    collector = ConfirmedFundCollectors(store, owners,
        scope_checker=lambda context, operation: check_job_scope(profile, context, operation),
        clock=timezone.now, client=EIDHTTP(clock=timezone.now, scheme='http'),
        reporter=lambda context, report: write_collection_report(profile, context, report))
    return dict(zip(FUND_KEYS, (collector.nav, collector.universe, collector.constraints)))


def build_handlers(profile, provider, quote_module):
    from pam.jobs.trial_runtime import build_trial_handlers
    handlers = build_trial_handlers(profile)
    if set(handlers) != {*FUND_KEYS, 'bond-quote-refresh', 'bond-contract-refresh', 'valuation-risk-refresh'}:
        raise ValueError('EID_HANDLER_SCOPE')
    handlers.update(fund_handlers(profile))
    handlers['bond-quote-refresh'] = provider.quote_handler(profile, quote_module)
    return handlers


def main():
    if (len(sys.argv) != 2 or Path.cwd() != BASE / 'backend'
            or os.environ.get('DJANGO_SETTINGS_MODULE') != 'pam.config.production'
            or os.environ.get('PAM_RELEASE_ROOT') != str(BASE)
            or (ROOT / 'config/STOP_REQUESTED').exists()):
        raise ValueError('EID_SCHEDULER_BINDING')
    provider, quote_module = load_extension(sys.argv[1])
    import django
    django.setup()
    from pam.config.trial_profile import load_trial_profile
    from pam.jobs.trial_runtime import TrialSchedulerRuntime
    profile = load_trial_profile(ROOT / 'config', ROOT, require_observation=True)
    runtime = TrialSchedulerRuntime(profile, handlers=build_handlers(profile, provider, quote_module))
    try:
        runtime.run()
    except KeyboardInterrupt:
        pass
    finally:
        runtime.close()


if __name__ == '__main__':
    main()
