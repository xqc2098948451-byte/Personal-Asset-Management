"""Inspect the exact release archives on the operator machine before upload."""
import io
from pathlib import PurePosixPath
import re
import stat
from zipfile import BadZipFile, ZipFile

from model import digest, fingerprint, member_name, require


NON_RUNTIME = re.compile(
    r'(?:^|[-_.])(?:tests?|testing|testserver|test[-_]?data|pytest|conftest|fixtures?|vitest|playwright|'
    r'testcases?|mock[-_]?data|sample[-_]data|synthetic|rehearsals?|drills?|'
    r'acceptance[-_]evidence)(?:$|[-_.])|\.spec(?:\.|$)|^work[-_]units$',
    re.IGNORECASE,
)
NON_RUNTIME_SUFFIXES = {
    '.age', '.bak', '.db', '.db3', '.dump', '.gz', '.log', '.pyc', '.rar', '.7z',
    '.sqlite', '.sqlite3', '.sqlite-wal', '.sqlite3-wal', '.sqlite-shm', '.sqlite3-shm',
    '.tar', '.tgz', '.whl', '.xz', '.zip', '.zst',
}
NON_RUNTIME_HEADERS = (
    b'SQLite format 3\0', b'PGDMP', b'age-encryption.org/v1',
    b'PK\x03\x04', b'PK\x05\x06', b'\x1f\x8b\x08', b'\xfd7zXZ\x00',
    b'\x28\xb5\x2f\xfd', b'7z\xbc\xaf\x27\x1c', b'Rar!\x1a\x07',
)
DEV_WHEELS = re.compile(
    r'(?:pytest(?:[_-].*)?|hypothesis|coverage|tox|nox|unittest2|factory_boy|playwright)',
    re.IGNORECASE,
)
STATIC_SUFFIXES = {
    '.avif', '.css', '.gif', '.ico', '.jpeg', '.jpg', '.js', '.json', '.mjs',
    '.otf', '.png', '.svg', '.ttf', '.webp', '.woff', '.woff2', '.wasm',
}


def runtime_member(name, archive, *, wheel=False):
    # Wheel paths can contain a plus sign, for example tzdata's Etc/GMT+1.
    member_name(name.replace('+', '-') if wheel else name)
    path = PurePosixPath(name)
    require(path.parts and not any(NON_RUNTIME.search(part) for part in path.parts)
            and not any(part.lower() == 'evidence' for part in path.parts[:-1])
            and path.suffix.lower() not in NON_RUNTIME_SUFFIXES,
            f'RELEASE_NON_RUNTIME {archive}:{name}')
    return path


def runtime_header(raw, name):
    require(not raw.startswith(NON_RUNTIME_HEADERS) and raw[257:262] != b'ustar',
            f'RELEASE_NON_RUNTIME_CONTENT {name}')


def archive_members(archive, label, *, wheel=False):
    seen = set()
    for entry in archive.infolist():
        name = entry.filename.removesuffix('/')
        runtime_member(name, label, wheel=wheel)
        directory = entry.is_dir()
        file_type = stat.S_IFMT(entry.external_attr >> 16)
        require(entry.orig_filename == entry.filename and name.casefold() not in seen
                and (wheel or not directory) and not (entry.flag_bits & 1)
                and file_type in (0, stat.S_IFDIR if directory else stat.S_IFREG),
                f'RELEASE_ARCHIVE_MEMBER {label}:{name}')
        seen.add(name.casefold())
        if not directory:
            yield entry


def validate_payload(plan, raw):
    pins = plan['payload']['members']
    expected = set()
    for name, key in plan['ui'].items():
        path = runtime_member(name, 'payload.zip')
        require(key == 'ui/' + name and (name == 'index.html' or
                (name.startswith('assets/') and path.suffix.lower() in STATIC_SUFFIXES)),
                f'RELEASE_STATIC_MEMBER {name}')
        expected.add(key)
    for patches in plan['patches'].values():
        for patch in patches:
            for field in ('source', 'member'):
                require(runtime_member(patch[field], 'payload.zip').suffix == '.py',
                        f'RELEASE_PYTHON_MEMBER {patch[field]}')
            body = patch['body']
            require(body == 'patch/' + patch['new']['sha256'] and pins.get(body) == patch['new'],
                    'RELEASE_PATCH_BINDING')
            expected.add(body)
    require(expected == set(pins), 'RELEASE_PAYLOAD_SCOPE')
    try:
        with ZipFile(io.BytesIO(raw)) as archive:
            members = list(archive_members(archive, 'payload.zip'))
            require({entry.filename for entry in members} == expected, 'RELEASE_PAYLOAD_MEMBERS')
            for entry in members:
                pin = pins[entry.filename]
                require(entry.file_size == pin['size'] <= 16 * 1024**2, 'RELEASE_PAYLOAD_SIZE')
                data = archive.read(entry)
                require(fingerprint(data) == pin, 'RELEASE_PAYLOAD_FILE_SEAL')
                runtime_header(data, entry.filename)
                if entry.filename.startswith('patch/'):
                    require(entry.filename == 'patch/' + digest(data), 'RELEASE_PATCH_BINDING')
    except BadZipFile as error:
        raise ValueError('RELEASE_INVALID_ZIP payload.zip') from error


def validate_wheel(name, raw, remaining_size):
    project = name.split('-', 1)[0]
    require(re.fullmatch(r'[A-Za-z0-9_.+]+(?:-[A-Za-z0-9_.+]+){4,5}\.whl', name)
            and not DEV_WHEELS.fullmatch(project), f'RELEASE_RUNTIME_WHEEL {name}')
    try:
        with ZipFile(io.BytesIO(raw)) as archive:
            members = list(archive_members(archive, name, wheel=True))
            size = sum(entry.file_size for entry in members)
            require(0 < size <= remaining_size, f'RELEASE_WHEEL_SIZE {name}')
            for entry in members:
                with archive.open(entry) as stream:
                    runtime_header(stream.read(512), f'{name}:{entry.filename}')
                    while stream.read(1024 * 1024):
                        pass
            return size
    except BadZipFile as error:
        raise ValueError(f'RELEASE_INVALID_ZIP {name}') from error
