"""Build a separately addressed trial interpreter from a closed, hash-locked wheelhouse."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
from zipfile import ZipFile

from model import digest, fingerprint, packed, require

OLD = '/home/pamtest/pam-wu040/runtime/venv'
BASE = Path(OLD).parent
LOCKS = ('requirements.lock', 'requirements-postgresql.lock')


def canonical(name):
    return re.sub(r'[-_.]+', '-', name).lower()


def requirements(locks):
    result = {}
    for name in LOCKS:
        logical = locks[name].decode().replace('\\\r\n', ' ').replace('\\\n', ' ')
        for row in logical.splitlines():
            row = row.split('#', 1)[0].strip()
            if not row or row in ('-r requirements.lock', '--only-binary :all:'):
                continue
            match = re.fullmatch(r'([\w.-]+)==([\w.+-]+)((?:\s+--hash=sha256:[0-9a-f]{64})+)', row)
            require(match, 'UNSUPPORTED_LOCK_LINE')
            project, version, hashes = match.groups()
            key = canonical(project)
            require(key not in result, 'REPEATED_REQUIREMENT')
            result[key] = (version, set(re.findall(r'sha256:([0-9a-f]{64})', hashes)))
    require('psycopg-binary' in result and 'certifi' in result, 'PG_TLS_LOCK')
    return result


def wheel_spec(locks, path):
    required = requirements(locks)
    pins, seen, expanded = {}, set(), 0
    for wheel in sorted(path.glob('*.whl')):
        require(re.fullmatch(r'[A-Za-z0-9_.+-]+\.whl', wheel.name) and not wheel.is_symlink(), 'WHEEL_PATH')
        project, version, *_ = wheel.name.split('-')
        key = canonical(project)
        require(key in required and key not in seen and version == required[key][0], 'UNEXPECTED_WHEEL')
        raw = wheel.read_bytes()
        pin = fingerprint(raw)
        require(pin['sha256'] in required[key][1], 'WHEEL_HASH_' + key)
        with ZipFile(wheel) as archive:
            expanded += sum(i.file_size for i in archive.infolist())
        seen.add(key)
        pins[wheel.name] = pin
    require(seen == set(required), 'INCOMPLETE_WHEELHOUSE')
    lock_hash = digest(packed([pins, {n:digest(b) for n,b in locks.items()}]))
    return dict(root=(BASE / ('venv-quality-' + lock_hash[:20])).as_posix(), wheels=pins,
                lock_files={n:v.decode() for n,v in locks.items()}, expanded=expanded,
                versions={k:v[0] for k,v in required.items()})


def tree(path):
    require(path.is_dir() and not any(p.is_symlink() for p in (path, *path.parents)), 'VENV_ROOT')
    summary = hashlib.sha256()
    count = size = 0
    for p in sorted(path.rglob('*')):
        st = p.lstat()
        if stat.S_ISLNK(st.st_mode):
            value = ['link', os.readlink(p)]
        elif stat.S_ISDIR(st.st_mode):
            value = ['directory']
        else:
            require(stat.S_ISREG(st.st_mode), 'VENV_FILE_TYPE')
            with p.open('rb') as f:
                value = ['file', st.st_size, hashlib.file_digest(f, 'sha256').hexdigest()]
            require((st.st_ino, st.st_mtime_ns, st.st_size) ==
                    (p.stat().st_ino, p.stat().st_mtime_ns, p.stat().st_size), 'VENV_FILE_DRIFT')
            size += st.st_size
        count += 1
        summary.update(packed([p.relative_to(path).as_posix(), st.st_mode, *value]))
    with (path/'bin/python').open('rb') as f:
        interpreter = hashlib.file_digest(f, 'sha256').hexdigest()
    return dict(root=str(path), tree_sha256=summary.hexdigest(), entries=count, size=size, executable_sha256=interpreter)


VERIFY = """import importlib.metadata as m,json,os,pathlib,re,socket,ssl,sys,urllib.parse
import certifi,psycopg,psycopg.pq
root=pathlib.Path(sys.argv[1]);expected=json.loads(sys.argv[2]);server=sys.argv[3]
assert pathlib.Path(sys.prefix)==root and pathlib.Path(sys.executable)==root/'bin/python'
norm=lambda s:re.sub('[-_.]+','-',s).lower()
found={norm(x.metadata['Name']):x.version for x in m.distributions()}
assert found==expected and psycopg.pq.__impl__=='binary'
assert pathlib.Path(certifi.where()).resolve().is_relative_to(root)
ctx=ssl.create_default_context(cafile=certifi.where())
assert ctx.verify_mode==ssl.CERT_REQUIRED and ctx.check_hostname and len(ctx.get_ca_certs())>0
with socket.create_connection(('127.0.0.1',443),timeout=10) as sock:
    with ctx.wrap_socket(sock,server_hostname=server) as tls: assert tls.getpeercert()
print(json.dumps({'distributions':len(found),'psycopg':psycopg.__version__,'certifi':certifi.__version__,'tls':True}))
"""


def command(cmd, timeout=180):
    env = {**os.environ, 'PYTHONDONTWRITEBYTECODE':'1', 'PIP_CONFIG_FILE':os.devnull,
           'PIP_DISABLE_PIP_VERSION_CHECK':'1'}
    result = subprocess.run(cmd, env=env, capture_output=True, timeout=timeout)
    require(result.returncode == 0, 'VENV_' + str(result.returncode) + '_' + Path(str(cmd[0])).name)
    return result.stdout


def check_parents(spec):
    for parent in spec['parents']:
        path = Path(parent['root'])
        require(path.parent == BASE and tree(path) == parent, 'VENV_PARENT_CHANGED')


def stage(spec, store, receipt, server):
    old = Path(OLD)
    check_parents(spec)
    root = Path(spec['root'])
    require(root.parent == BASE and re.fullmatch(r'venv-quality-[a-f0-9]{20}', root.name), 'VENV_TARGET')
    proof = root.parent / (root.name + '.json')
    if root.exists():
        require(not root.is_symlink() and proof.is_file() and not proof.is_symlink() and
                tree(root) == json.loads(proof.read_bytes()), 'VENV_EXISTING_OR_INCOMPLETE')
    else:
        # Build in a unique directory. Use --copies and fix generated console entry shebangs
        # before its atomic publication; native role entry always uses the versioned bin/python.
        import tempfile
        scratch = Path(tempfile.mkdtemp(prefix='.quality-venv-', dir=root.parent))
        try:
            command([str(old/'bin/python'), '-I', '-B', '-m', 'venv', '--copies', '--without-pip', str(scratch)])
            py = str(scratch/'bin/python')
            for name, text in spec['lock_files'].items():
                require(name in LOCKS, 'LOCK_FILE')
                (scratch/name).write_text(text, encoding='utf-8')
            pip = [str(old/'bin/python'), '-I', '-B', '-m', 'pip', '--isolated', '--python', py]
            command([*pip, 'install', '--no-index', '--find-links', str(store), '--require-hashes',
                     '--only-binary=:all:', '--no-compile', '--no-cache-dir', '-r', str(scratch/LOCKS[1])], 360)
            command([*pip, 'check'])
            for path in [scratch/'pyvenv.cfg', *(scratch/'bin').iterdir()]:
                if path.is_symlink() or not path.is_file():
                    continue
                raw = path.read_bytes()
                if str(scratch).encode() in raw:
                    require(b'\0' not in raw, 'BINARY_PREFIX_REFERENCE')
                    path.write_bytes(raw.replace(str(scratch).encode(), str(root).encode()))
            # Compute the finished, immutable tree before rename; both objects must match on retry.
            identity = {**tree(scratch), 'root':str(root)}
            if proof.exists():
                require(json.loads(proof.read_bytes()) == identity, 'VENV_STAGED_IDENTITY')
            else:
                with proof.open('xb') as f:
                    f.write(packed(identity)); f.flush(); os.fsync(f.fileno())
            scratch.rename(root)
        finally:
            if scratch.exists():
                shutil.rmtree(scratch)
    result = json.loads(command([str(root/'bin/python'), '-I', '-B', '-c', VERIFY, str(root),
                                 json.dumps(spec['versions']), server]))
    receipt.update(tree=tree(root), verification=result)
    check_parents(spec)
