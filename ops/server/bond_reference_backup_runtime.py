"""Carry the reference schema into every existing isolated backup child.

The original bridge, capacity checks and crypto implementation are retained.
The one historical failed-point completion role is deliberately unavailable.
"""
import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module)
    return module


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--manifest-sha',required=True)
    parser.add_argument('mode',choices=('bridge','manage'))
    args,remaining=parser.parse_known_args()
    here=Path(__file__).absolute().parent
    feature=load('_pam_backup_reference_extension',here/'runtime.py')
    manifest=feature.verify(args.manifest_sha)
    info=manifest['backup_prior'];prior_root=Path(info['root'])
    if set(info)!={'root','manifest_sha256'}or prior_root.parent!=feature.ROOT/'releases':
        raise ValueError('REFERENCE_BACKUP_PRIOR')
    raw=feature.checked(prior_root/'manifest.json')
    if sha256(raw).hexdigest()!=info['manifest_sha256']:raise ValueError('REFERENCE_BACKUP_MANIFEST')
    old=json.loads(raw)
    if sha256(feature.checked(prior_root/'runtime.py')).hexdigest()!=old['files']['runtime.py']['sha256']:
        raise ValueError('REFERENCE_BACKUP_RUNTIME')
    prior=load('_pam_reference_prior_backup',prior_root/'runtime.py')
    old=prior.verify_manifest(info['manifest_sha256'])
    # Preserve the existing exact retirement proof implementation.
    if feature.checked(here/'retirement.py')!=feature.checked(prior_root/'retirement.py'):
        raise ValueError('REFERENCE_BACKUP_RETIREMENT_CHANGED')
    original=prior.install_proof
    def install_proof():
        feature.install(args.manifest_sha)
        original()
    prior.install_proof=install_proof
    # The original bridge refers to __file__ when constructing both supervisor
    # and route-less worker argv. Every child therefore re-verifies this bundle.
    prior.__file__=str(Path(__file__).absolute())
    if args.mode=='bridge':return prior.bridge(args.manifest_sha,remaining)
    return prior.manage(remaining)


if __name__=='__main__':raise SystemExit(main())
