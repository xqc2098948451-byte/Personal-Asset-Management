"""Manifest-bound additive reference extension of the sealed nonproduction RC.

No source request, migration, recovery or service control on import/install.
"""
from hashlib import sha256
import importlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys

ROOT=Path('/home/pamtest/pam-wu040')
BASE=ROOT/'releases/wu042-v2-a22d7575a3908f5304e69377309f65a754018800'
RC='9ff5dd5050d557a3d38378f231778ea47120f5e935d1abc02e9fae572fd6d5e3'
PROFILE='a50ee89f5a461326778fa06522c69399171c22303d631e3b2f3c3c47150774d6'
MONTH='452499bcba447fce4c15df5e8af7583ed5bc6449d8df194174d678627ba19208'
FILES=frozenset(('runtime.py','backup_runtime.py','retirement.py',
 'market/registry.py','market/official_profiles.py','market/source_policy.py','market/official_transport.py',
 'market/reference_models.py','market/bond_reference.py','market/bond_reference_transport.py',
 'market/metric_models.py','market/bond_metric_store.py','market/bond_calculation_terms.py',
 'market/bond_reference_job.py','market/confirmed_bonds.py','market/bond_quote_store.py',
 'market/collection_reports.py','market/adapters/bond_contracts.py',
 'market/migrations/0021_bond_reference_snapshot.py','market/migrations/0022_bond_metric_snapshot.py','api/bonds.py',
 'calculation/inputs.py','calculation/assessment.py','calculation/bonds/market_metrics.py',
 'jobs/valuation_refresh.py','jobs/trial_runtime.py',
 'accounts/confirmation.py','accounts/funds.py','accounts/models.py','accounts/migrations/0008_independent_dca_plan.py',
 'api/holdings.py','history/provenance.py','backup/restore.py','backup/split_contract.py',
 'backup/schema_compat.py','backup/split_all_sources_contract.py','backup/split_market.py','backup/split_restore.py',
 'pam_bond_reference_migrations/__init__.py','pam_dca_migrations/__init__.py'))
REFERENCE_SCOPE=dict(kind='OWNER_BANK_AWARE_CACHE_FIRST_REFERENCE_20261101',
    codes='CURRENT_ACCEPTED_QUOTE_OR_ACTIVE_HOLDING',maximum_codes=1024,
    host='www.chinabond.com.cn',path='/cbiw/GetBase/queryBondByCode',method='POST',
    maximum_requests_per_batch=1024,maximum_batches_per_local_day=12,
    lookup='ALL_CACHE_CHECKS_BEFORE_NETWORK',reuse='VERIFIED_COMPLETE_BASIC_REFERENCE_BY_CODE',
    quote_dependency='BANK_AND_CODE',formal_source_admission=False)
CALCULATION_SCOPE=dict(kind='REFERENCE_PLAIN_CONTRACTUAL_DATE_ESTIMATE',
    version='CN_CONTRACTUAL_DATE_CASHFLOW_V1',maximum_current_codes=1024,
    network_requests=0,trigger='EXISTING_VALUATION_JOB',quote_source=['SOURCE05','2','ABC','0002'],
    price='DIRTY_CNY_PER_100_FACE',settlement='QUOTE_DATE_T0',calendar='CONTRACTUAL_UNADJUSTED',
    legal_effectivity='UNKNOWN',old_quote_rows='IMMUTABLE',capture='HELD_EXACT_INPUTS_ONLY')


def checked(path):
    if any(p.is_symlink()for p in (path,*path.parents)):raise ValueError('REFERENCE_EXTENSION_LINK')
    st=path.stat()
    if not stat.S_ISREG(st.st_mode)or st.st_uid!=1006 or st.st_nlink!=1 or st.st_mode&0o077 or st.st_size>1048576:
        raise ValueError('REFERENCE_EXTENSION_PRIVATE_FILE')
    return path.read_bytes()


def verify(expected):
    here=Path(__file__).absolute().parent;raw=checked(here/'manifest.json')
    if sha256(raw).hexdigest()!=expected or os.getuid()!=1006:raise ValueError('REFERENCE_EXTENSION_MANIFEST')
    m=json.loads(raw)
    if (set(m)!={'kind','source_commit','base_release','base_rc_sha256','profile_sha256','month_sha256','files','entries','backup_prior','reference_scope','calculation_scope'}
        or m['kind']!='PAMCodeDrivenBondReferenceV2Metrics' or re.fullmatch(r'[0-9a-f]{40}',m['source_commit'])is None
        or here!=ROOT/'releases'/('bond-reference-'+m['source_commit'])
        or m['base_release']!=str(BASE) or m['base_rc_sha256']!=RC
        or m['profile_sha256']!=PROFILE or m['month_sha256']!=MONTH or set(m['files'])!=FILES or m['reference_scope']!=REFERENCE_SCOPE
        or m['calculation_scope']!=CALCULATION_SCOPE):
        raise ValueError('REFERENCE_EXTENSION_SCOPE')
    for name,info in m['files'].items():
        value=checked(here/name)
        if set(info)!={'sha256','size'}or len(value)!=info['size']or sha256(value).hexdigest()!=info['sha256']:
            raise ValueError('REFERENCE_EXTENSION_HASH')
    for name,digest in (('trial-profile.json',PROFILE),('test-lifetime.json',MONTH)):
        if sha256(checked(ROOT/'config'/name)).hexdigest()!=digest:raise ValueError('REFERENCE_EXTENSION_BINDING')
    if sha256(checked(BASE/'rc-manifest.json')).hexdigest()!=RC:raise ValueError('REFERENCE_EXTENSION_BASE_RC')
    return m


def install(expected,*,activate=False):
    m=verify(expected);here=Path(__file__).absolute().parent
    if (os.environ.get('DJANGO_SETTINGS_MODULE')!='pam.config.production' or os.environ.get('PAM_RELEASE_ROOT')!=str(BASE)
        or Path.cwd()!=BASE/'backend' or (ROOT/'config/STOP_REQUESTED').exists()):
        raise ValueError('REFERENCE_EXTENSION_ENVIRONMENT')
    sys.path.insert(0,str(BASE/'backend'))
    from pam.config.trial_profile import validate_code_seal
    validate_code_seal(BASE,checked(BASE/'rc-manifest.json'),version=2)
    for name,relative in (('pam.market','market'),('pam.market.adapters','market/adapters'),('pam.backup','backup'),('pam.api','api'),
            ('pam.calculation','calculation'),('pam.calculation.bonds','calculation/bonds'),('pam.jobs','jobs'),
            ('pam.accounts','accounts'),('pam.history','history')):
        package=importlib.import_module(name)
        if str(here/relative)not in package.__path__:package.__path__.insert(0,str(here/relative))
    import django
    django.setup()
    # Base model identities stay intact. Only the new model is registered.
    from pam.market import models,reference_models,metric_models
    models.BondReferenceSnapshot=reference_models.BondReferenceSnapshot
    models.BondMetricSnapshot=metric_models.BondMetricSnapshot
    # MigrationLoader deliberately reloads an imported migration package. A
    # one-time __path__ mutation is lost on reload; this explicit package
    # reconstructs both sealed paths every time its initializer is executed.
    sys.path.insert(0,str(here))
    from django.conf import settings
    settings.MIGRATION_MODULES={**settings.MIGRATION_MODULES,'market':'pam_bond_reference_migrations','accounts':'pam_dca_migrations'}
    if activate:
        from pam.jobs import trial_runtime
        original=trial_runtime._build_confirmed_handlers
        def build(profile,store,owners):
            handlers=original(profile,store,owners)
            collector=handlers['bond-contract-refresh'].__self__
            collector.reference_enrichment=True
            collector.reference_missing_only=True
            from pam.market.bond_reference import register_reference_owner
            register_reference_owner(owners)
            return handlers
        trial_runtime._build_confirmed_handlers=build
    return m


def entry(mode,m):
    if mode not in ('web','scheduler'):raise ValueError('REFERENCE_EXTENSION_MODE')
    prior=m['entries'][mode];root=Path(prior['root'])
    if (root.parent!=ROOT/'releases' or set(prior)!={'root','entry','manifest_sha256'}
        or prior['entry']not in ('bond_public_web.py','eid_public_runtime.py')):raise ValueError('REFERENCE_EXTENSION_PRIOR')
    raw=checked(root/'manifest.json')
    if sha256(raw).hexdigest()!=prior['manifest_sha256']:raise ValueError('REFERENCE_EXTENSION_PRIOR_MANIFEST')
    old=json.loads(raw)
    if sha256(checked(root/prior['entry'])).hexdigest()!=old['python_files'][prior['entry']]:raise ValueError('REFERENCE_EXTENSION_PRIOR_ENTRY')
    spec=importlib.util.spec_from_file_location('_pam_reference_prior_'+mode,root/prior['entry'])
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    sys.argv=[str(root/prior['entry']),prior['manifest_sha256']]
    module.main()


def main():
    if len(sys.argv)>=3 and sys.argv[1]=='preflight':
        digest=sys.argv[2];args=sys.argv[3:]
        expected=['--release-root',str(BASE),'--config-root',str(ROOT/'config'),
            '--data-root',str(ROOT/'data'),'--test-root',str(ROOT)]
        if args!=expected:raise ValueError('REFERENCE_EXTENSION_PREFLIGHT_ARGV')
        install(digest)
        from pam.config import preflight
        sys.argv=[preflight.__file__,*args]
        return preflight.main()
    if len(sys.argv)!=3 or sys.argv[1]not in ('web','scheduler'):raise ValueError('REFERENCE_EXTENSION_ARGV')
    mode,digest=sys.argv[1:];m=install(digest,activate=mode=='scheduler');entry(mode,m)


if __name__=='__main__':main()
