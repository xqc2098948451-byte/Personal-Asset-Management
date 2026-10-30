"""Single scheduler with an explicit, manifested SOURCE05 navigation provider."""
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


def checked(path):
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('SOURCE05_EXTENSION_LINK')
    info = path.stat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 1006
            or info.st_mode & 0o077 or info.st_nlink != 1):
        raise ValueError('SOURCE05_EXTENSION_PRIVATE_FILE')
    return path.read_bytes()


def load_extension(manifest_sha):
    here = Path(__file__).resolve().parent
    raw = checked(here / 'manifest.json')
    if sha256(raw).hexdigest() != manifest_sha or os.getuid() != 1006:
        raise ValueError('SOURCE05_EXTENSION_MANIFEST')
    value = json.loads(raw)
    if (value['kind'] != 'Source05NavigationExtensionV1' or value['base_release'] != str(BASE)
            or value['base_rc_sha256'] != RC
            or set(value['python_files']) != {'source05_navigation_runtime.py', 'quote_navigation.py'}):
        raise ValueError('SOURCE05_EXTENSION_BINDING')
    for name, digest in value['python_files'].items():
        if sha256(checked(here / name)).hexdigest() != digest:
            raise ValueError('SOURCE05_EXTENSION_HASH')
    if sha256(checked(BASE / 'rc-manifest.json')).hexdigest() != RC:
        raise ValueError('SOURCE05_BASE_RC_CHANGED')
    sys.path.insert(0, str(BASE / 'backend'))
    from pam.config.trial_profile import validate_code_seal
    validate_code_seal(BASE, checked(BASE / 'rc-manifest.json'), version=2)
    name = 'pam.market.quote_navigation'
    if name in sys.modules:
        raise ValueError('SOURCE05_EXTENSION_ALREADY_LOADED')
    spec = importlib.util.spec_from_file_location(name, here / 'quote_navigation.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def quote_handler(profile, module):
    """Same frozen scope, coordinator, publication and receipt; new capture only."""
    from datetime import date
    from django.utils import timezone
    from pam.jobs.models import JobRun
    from pam.jobs.market_refresh import MarketJobFailure
    from pam.jobs.trial_runtime import check_job_scope
    from pam.market.bond_quotes import OwnerTimezonePolicy
    from pam.market.collection_reports import write_collection_report
    from pam.market.confirmed_bonds import ConfirmedBondCollectors
    from pam.market.evidence import BodyStore
    from pam.market.official_transport import GenericOfficialSourceTransport
    from pam.market.retention import OwnerRegistry
    from pam.market.source_policy import SourceCoordinator
    coordinator = SourceCoordinator()
    store, owners = BodyStore(profile.data_root / 'raw-bodies'), OwnerRegistry()
    capture = module.make_navigation_capture(store,
        binary=Path('/opt/pam-wu042/chromium-1248/chrome-headless-shell-linux64/chrome-headless-shell'),
        transport=GenericOfficialSourceTransport(coordinator))
    collector = ConfirmedBondCollectors(store, owners,
        scope_checker=lambda context, operation: check_job_scope(profile, context, operation),
        clock=timezone.now, quote_capture=capture,
        reporter=lambda context, report: write_collection_report(profile, context, report),
        timezone_policy=OwnerTimezonePolicy(date(2026, 10, 19), None))
    def run(context):
        check_job_scope(profile, context, 'callback')
        slot = JobRun.objects.get(pk=context.ref.run_id).scheduled_slot
        coordinator._bind_approved_slot(slot)
        capture.last_failure = None
        try:
            return collector.quotes(context)
        except MarketJobFailure as error:
            failure = getattr(capture, 'last_failure', None) if error.category == 'SOURCE_CAPTURE_FAILED' else None
            if failure:
                category = failure_category(failure)
                if category:
                    raise MarketJobFailure(category) from None
            raise
    return run


def failure_category(failure):
    if failure['reason'] == 'CDP_TIMEOUT' and failure['last_cdp_method'] == 'Page.navigate':
        return 'SOURCE05_NAV_TIMEOUT'
    return {'CDP_TIMEOUT': 'SOURCE05_CDP_TIMEOUT', 'UI_CAPTURE_TIMEOUT': 'SOURCE05_UI_TIMEOUT',
        'QUOTE_WIRE_TIMEOUT': 'SOURCE05_WIRE_TIMEOUT', 'QUOTE_HTTP_STATUS': 'SOURCE05_HTTP_STATUS',
        'QUOTE_SCHEMA_SECURITY': 'SOURCE05_SCHEMA_REJECTED', 'CLOSE_UNKNOWN': 'SOURCE05_CLOSE_UNKNOWN'}.get(failure['reason'])


def main():
    if (len(sys.argv) != 2 or Path.cwd() != BASE / 'backend'
            or os.environ.get('DJANGO_SETTINGS_MODULE') != 'pam.config.production'
            or os.environ.get('PAM_RELEASE_ROOT') != str(BASE)
            or (ROOT / 'config/STOP_REQUESTED').exists()):
        raise ValueError('SOURCE05_SCHEDULER_BINDING')
    module = load_extension(sys.argv[1])
    import django
    django.setup()
    from pam.config.trial_profile import load_trial_profile
    from pam.jobs.trial_runtime import TrialSchedulerRuntime, build_trial_handlers
    profile = load_trial_profile(ROOT / 'config', ROOT, require_observation=True)
    handlers = build_trial_handlers(profile)
    handlers['bond-quote-refresh'] = quote_handler(profile, module)
    runtime = TrialSchedulerRuntime(profile, handlers=handlers)
    try:
        runtime.run()
    except KeyboardInterrupt:
        pass
    finally:
        runtime.close()


if __name__ == '__main__':
    main()
