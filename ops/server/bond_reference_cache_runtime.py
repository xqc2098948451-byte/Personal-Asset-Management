"""Scheduler-only cache-first addendum over the already active reference seal."""
from hashlib import sha256
from pathlib import Path
import importlib
import importlib.util
import json
import os
import stat
import sys

ROOT=Path('/home/pamtest/pam-wu040')
PRIOR=ROOT/'releases/bond-reference-964cff3de52fa09c8453b7dbde0c9432e84169ce'
PRIOR_SHA='d1f5d628134c3ec968a9a0198cdb712ca7ed8fcf45d6c770735fdcbb6d7f3b9e'
SCOPE=dict(kind='OWNER_BANK_AWARE_CACHE_FIRST_REFERENCE_20261101',maximum_codes=1024,
    maximum_quote_sides=2048,lookup='ALL_CACHE_CHECKS_BEFORE_NETWORK',reuse='VERIFIED_COMPLETE_BASIC_REFERENCE_BY_CODE',
    quote_dependency='BANK_AND_CODE',maximum_requests='ACTUAL_MISSING_CODES',daily_batches='ADMITTED_HOURLY_SLOTS',
    per_code_attempts_per_day=1,host_interval_seconds=5,formal_source_admission=False)


def checked(path):
    if any(p.is_symlink()for p in (path,*path.parents)):raise ValueError('REFERENCE_CACHE_LINK')
    st=path.stat()
    if not stat.S_ISREG(st.st_mode)or st.st_uid!=1006 or st.st_nlink!=1 or st.st_mode&0o077 or st.st_size>1048576:
        raise ValueError('REFERENCE_CACHE_FILE')
    return path.read_bytes()


def install(expected):
    here=Path(__file__).absolute().parent
    raw=checked(here/'manifest.json')
    if sha256(raw).hexdigest()!=expected:raise ValueError('REFERENCE_CACHE_MANIFEST')
    m=json.loads(raw)
    if (set(m)!={'kind','source_commit','prior_root','prior_sha256','scope','files'}
            or m['kind']!='PAMCacheFirstBondReferenceV2'or m['prior_root']!=str(PRIOR)
            or m['prior_sha256']!=PRIOR_SHA or m['scope']!=SCOPE):
        raise ValueError('REFERENCE_CACHE_SCOPE')
    if set(m['files'])!={'runtime.py','market/bond_reference.py','market/bond_reference_job.py'}:
        raise ValueError('REFERENCE_CACHE_MEMBERS')
    for name,info in m['files'].items():
        body=checked(here/name)
        if set(info)!={'size','sha256'}or len(body)!=info['size']or sha256(body).hexdigest()!=info['sha256']:
            raise ValueError('REFERENCE_CACHE_HASH')
    old_raw=checked(PRIOR/'manifest.json')
    if sha256(old_raw).hexdigest()!=PRIOR_SHA:raise ValueError('REFERENCE_CACHE_PRIOR')
    old=json.loads(old_raw);entry=checked(PRIOR/'runtime.py')
    if sha256(entry).hexdigest()!=old['files']['runtime.py']['sha256']:raise ValueError('REFERENCE_CACHE_PRIOR_ENTRY')
    spec=importlib.util.spec_from_file_location('_pam_cache_first_prior',PRIOR/'runtime.py')
    prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
    previous=prior.install(PRIOR_SHA,activate=True)
    market=importlib.import_module('pam.market')
    market.__path__.insert(0,str(here/'market'))
    for name in ('bond_reference','bond_reference_job'):
        key='pam.market.'+name
        if key in sys.modules and Path(sys.modules[key].__file__).absolute()!=here/'market'/(name+'.py'):
            raise ValueError('REFERENCE_CACHE_ALREADY_IMPORTED')
        importlib.import_module(key)
    from pam.jobs import trial_runtime
    original=trial_runtime._build_confirmed_handlers
    def build(profile,store,owners):
        handlers=original(profile,store,owners)
        handlers['bond-contract-refresh'].__self__.reference_missing_only=True
        return handlers
    trial_runtime._build_confirmed_handlers=build
    return m,prior,previous


def main():
    if len(sys.argv)!=2:raise ValueError('REFERENCE_CACHE_ARGV')
    _,prior,previous=install(sys.argv[1])
    prior.entry('scheduler',previous)


if __name__=='__main__':main()
