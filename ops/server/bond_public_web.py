"""Manifested web-only extension over the sealed a22 trial backend.

It does not claim to be part of the original RC. The independent deployment
manifest binds every extension byte; the original profile, scheduler and seal
remain authoritative for all existing runtime operations.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import sys

BASE = Path('/home/pamtest/pam-wu040/releases/wu042-v2-a22d7575a3908f5304e69377309f65a754018800')
RC = '9ff5dd5050d557a3d38378f231778ea47120f5e935d1abc02e9fae572fd6d5e3'


def waitress_arguments():
    # runner.run accepts sys.argv, including argv[0], unlike parse_args.
    return ['waitress-serve', '--listen=127.0.0.1:18000', '--trusted-proxy=127.0.0.1',
            '--trusted-proxy-headers=x-forwarded-proto', 'pam.config.wsgi:application']


def checked(path):
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('WEB_EXTENSION_LINK_REJECTED')
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 1006 or info.st_mode & 0o077 or info.st_nlink != 1:
        raise ValueError('WEB_EXTENSION_PRIVATE_FILE_REQUIRED')
    return path.read_bytes()


def main():
    root = Path(__file__).resolve().parent
    raw = checked(root / 'manifest.json')
    if len(sys.argv) != 2 or sha256(raw).hexdigest() != sys.argv[1]:
        raise ValueError('WEB_EXTENSION_MANIFEST_PIN_MISMATCH')
    manifest = json.loads(raw)
    if (manifest['kind'] != 'BondPublicWebExtensionV1' or manifest['base_release'] != str(BASE)
            or manifest['base_rc_sha256'] != RC or os.getuid() != 1006
            or Path.cwd().resolve() != BASE / 'backend'
            or os.environ.get('DJANGO_SETTINGS_MODULE') != 'pam.config.production'
            or os.environ.get('PAM_RELEASE_ROOT') != str(BASE)
            or (BASE.parents[1] / 'config/STOP_REQUESTED').exists()):
        raise ValueError('WEB_EXTENSION_BINDING_REJECTED')
    required = {'bond_public_web.py', 'bond_public_settings.py', 'bond_public_urls.py', 'bond_market.py'}
    if set(manifest['python_files']) != required:
        raise ValueError('WEB_EXTENSION_FILE_SET_REJECTED')
    for name, digest in manifest['python_files'].items():
        if sha256(checked(root / name)).hexdigest() != digest:
            raise ValueError('WEB_EXTENSION_HASH_MISMATCH')
    if sha256(checked(BASE / 'rc-manifest.json')).hexdigest() != RC:
        raise ValueError('BASE_RC_CHANGED')
    # Verify the actual sealed files, not only the RC JSON, before loading Django.
    sys.path.insert(0, str(BASE / 'backend'))
    from pam.config.trial_profile import validate_code_seal
    validate_code_seal(BASE, checked(BASE / 'rc-manifest.json'), version=2)
    sys.path.insert(0, str(root))
    os.environ['DJANGO_SETTINGS_MODULE'] = 'bond_public_settings'
    from waitress.runner import run
    raise SystemExit(run(waitress_arguments()))


if __name__ == '__main__':
    main()
