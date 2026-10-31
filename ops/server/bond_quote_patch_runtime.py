"""Explicit shared quote-validation patch over the sealed test RC.

No source requests or service mutation in this loader; existing manifested web
and single-scheduler entry points remain responsible for their normal work.
"""
from hashlib import sha256
import importlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import sys

ROOT=Path('/home/pamtest/pam-wu040')
BASE=ROOT/'releases/wu042-v2-a22d7575a3908f5304e69377309f65a754018800'
RC='9ff5dd5050d557a3d38378f231778ea47120f5e935d1abc02e9fae572fd6d5e3'


def checked(path):
    if any(p.is_symlink() for p in (path,*path.parents)):raise ValueError('QUOTE_PATCH_LINK')
    info=path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=1006 or info.st_mode&0o077 or info.st_nlink!=1 or info.st_size>1048576:
        raise ValueError('QUOTE_PATCH_PRIVATE_FILE')
    return path.read_bytes()


def load_patch(expected, *, allow_protected_read=False):
    root=Path(__file__).resolve().parent;raw=checked(root/'manifest.json')
    if sha256(raw).hexdigest()!=expected or os.getuid()!=1006:raise ValueError('QUOTE_PATCH_MANIFEST')
    manifest=json.loads(raw)
    files={'bond_quote_patch_runtime.py','bond_quote_store.py','bonds.py'}
    if (manifest['kind']!='BoundedBondQuoteValidationPatchV1' or manifest['base_release']!=str(BASE)
            or manifest['base_rc_sha256']!=RC or set(manifest['python_files'])!=files
            or os.environ.get('DJANGO_SETTINGS_MODULE')!='pam.config.production'
            or os.environ.get('PAM_RELEASE_ROOT')!=str(BASE) or Path.cwd()!=BASE/'backend'
            or ((ROOT/'config/STOP_REQUESTED').exists() and not allow_protected_read)):
        raise ValueError('QUOTE_PATCH_BINDING')
    for name,digest in manifest['python_files'].items():
        if sha256(checked(root/name)).hexdigest()!=digest:raise ValueError('QUOTE_PATCH_HASH')
    sys.path.insert(0,str(BASE/'backend'))
    from pam.config.trial_profile import validate_code_seal
    if sha256(checked(BASE/'rc-manifest.json')).hexdigest()!=RC:raise ValueError('QUOTE_PATCH_BASE_RC')
    validate_code_seal(BASE,checked(BASE/'rc-manifest.json'),version=2)
    import django
    django.setup()
    for target,name in [('pam.market.bond_quote_store','bond_quote_store.py'),('pam.api.bonds','bonds.py')]:
        if target in sys.modules:raise ValueError('QUOTE_PATCH_ALREADY_IMPORTED')
        parent,attribute=target.rsplit('.',1);package=importlib.import_module(parent)
        spec=importlib.util.spec_from_file_location(target,root/name);module=importlib.util.module_from_spec(spec)
        sys.modules[target]=module
        spec.loader.exec_module(module);setattr(package,attribute,module)
    return manifest


def main():
    if len(sys.argv)!=3 or sys.argv[1] not in ('web','scheduler'):raise ValueError('QUOTE_PATCH_MODE')
    mode=sys.argv[1];manifest=load_patch(sys.argv[2]);prior=manifest['entries'][mode]
    root=Path(prior['root']);raw=checked(root/'manifest.json')
    if sha256(raw).hexdigest()!=prior['manifest_sha256']:raise ValueError('QUOTE_PATCH_PRIOR_MANIFEST')
    original=json.loads(raw)
    if sha256(checked(root/prior['entry'])).hexdigest()!=original['python_files'][prior['entry']]:raise ValueError('QUOTE_PATCH_PRIOR_ENTRY')
    sys.path.insert(0,str(root));spec=importlib.util.spec_from_file_location('verified_quote_prior_'+mode,root/prior['entry'])
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    sys.argv=[str(root/prior['entry']),prior['manifest_sha256']]
    module.main()


if __name__=='__main__':main()
