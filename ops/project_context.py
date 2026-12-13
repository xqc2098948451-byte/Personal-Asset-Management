"""Offline project-context generation and validation; Python stdlib only.

Files use the JSON subset of YAML 1.2, like the existing machine architecture.
No product imports, database access, network requests or runtime operations.
"""
from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tomllib

MAX_BYTES = 24 * 1024
INDEX = 'PROJECT_CONTEXT.yaml'
STATES = {'NOT_IMPLEMENTED', 'DESIGNED', 'IMPLEMENTED', 'DEPLOYED', 'VERIFIED', 'PARTIAL', 'PENDING', 'UNKNOWN', 'FAILED', 'BLOCKED'}
REQUIRED = {'schema_version', 'project', 'authority', 'reading_order', 'modules', 'decisions', 'delivery', 'open_work', 'maintenance', 'generated'}


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f'DUPLICATE_KEY:{key}')
        result[key] = value
    return result


def _decode(raw: bytes) -> dict:
    if len(raw) > MAX_BYTES:
        raise ValueError('SIZE_BUDGET:24KiB')
    value = json.loads(raw.decode('utf-8'), object_pairs_hook=_pairs,
                       parse_constant=lambda value: (_ for _ in ()).throw(ValueError('NON_FINITE_NUMBER')))
    if not isinstance(value, dict):
        raise ValueError('SCHEMA:document must be an object')
    return value


def load_document(path: Path) -> dict:
    if path.stat().st_size > MAX_BYTES:
        raise ValueError('SIZE_BUDGET:24KiB')
    return _decode(path.read_bytes())


def _git(root: Path, *args: str) -> bytes:
    result = subprocess.run(['git', '-C', str(root), *args], capture_output=True, check=False)
    if result.returncode:
        raise ValueError('GIT_UNAVAILABLE')
    return result.stdout


def _reference(root: Path, value: str) -> Path:
    if not isinstance(value, str) or not value or '\\' in value or ':' in value:
        raise ValueError(f'REFERENCE_UNSAFE:{value}')
    relative = PurePosixPath(value)
    if relative.is_absolute() or '..' in relative.parts or value.startswith('-'):
        raise ValueError(f'REFERENCE_UNSAFE:{value}')
    target = root / relative
    if not target.resolve().is_relative_to(root.resolve()):
        raise ValueError(f'REFERENCE_UNSAFE:{value}')
    cursor = target
    while cursor != root:
        if cursor.is_symlink():
            raise ValueError(f'REFERENCE_UNSAFE:{value}')
        cursor = cursor.parent
    if not target.exists():
        raise ValueError(f'REFERENCE_MISSING:{value}')
    return target


def _references(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key in {'refs', 'source_paths', 'reading_order'}:
                if not isinstance(item, list) or any(not isinstance(p, str) for p in item):
                    raise ValueError(f'SCHEMA:{key} must contain paths')
                yield from item
            else:
                yield from _references(item)
    elif isinstance(value, list):
        for item in value:
            yield from _references(item)


def _normalized(path: Path) -> bytes:
    return path.read_bytes().replace(b'\r\n', b'\n')


def _fingerprint(root: Path, paths: list[str]) -> str:
    digest = hashlib.sha256()
    for path in sorted(set(paths)):
        target = _reference(root, path)
        if target.is_file():
            digest.update(path.encode('utf-8') + b'\0' + hashlib.sha256(_normalized(target)).digest())
    return digest.hexdigest()


def generate(root: Path, document: dict) -> dict:
    """Return mechanical facts without mutating the document or any file."""
    paths = sorted(set(_git(root, 'ls-files', '-z', '--cached', '--others', '--exclude-standard').decode('utf-8').split('\0')) - {''})
    paths = [p for p in paths if (root / p).is_file()]
    groups = {
        'backend': [p for p in paths if p.startswith('backend/pam/') or p in {'backend/pyproject.toml', 'backend/requirements.lock', 'backend/requirements-test.lock', 'backend/requirements-postgresql.lock'}],
        'frontend': [p for p in paths if p.startswith('frontend/src/') or p in {'frontend/package.json', 'frontend/package-lock.json'}],
        'tooling': [p for p in paths if p.startswith('ops/server/role_baseline/') or (p.startswith(('ops/', '.github/workflows/')) and p.endswith(('.py', '.md', '.yml', '.yaml', '.sh', '.ps1')))],
        'rules': [p for p in ('AGENTS.md', 'README.md') if (root / p).is_file()],
        'references': [p for p in _references(document) if p != INDEX and (root / p).is_file()],
    }
    project = tomllib.loads((root / 'backend/pyproject.toml').read_text(encoding='utf-8'))['project']
    front = json.loads((root / 'frontend/package.json').read_text(encoding='utf-8'))
    migrations = {}
    for path in paths:
        parts = PurePosixPath(path).parts
        if len(parts) == 5 and parts[:2] == ('backend', 'pam') and parts[3] == 'migrations' and parts[4][:1].isdigit() and parts[4].endswith('.py'):
            migrations[parts[2]] = max(migrations.get(parts[2], ''), PurePosixPath(path).stem)
    return {
        'format': 'JSON_SUBSET_OF_YAML_1_2',
        'python': project['requires-python'], 'backend_dependencies': project.get('dependencies', []),
        'node': front.get('engines', {}).get('node'), 'frontend_dependencies': front.get('dependencies', {}),
        'migrations': dict(sorted(migrations.items())),
        'fingerprints_lf_sha256': {key: _fingerprint(root, value) for key, value in groups.items()},
    }


def _matches(path: str, roots: list[str]) -> bool:
    return any(path == value.rstrip('/') or path.startswith(value.rstrip('/') + '/') for value in roots)


def _incremental(root: Path, document: dict, base: str) -> list[str]:
    try:
        commit = _git(root, 'rev-parse', '--verify', '--end-of-options', base + '^{commit}').decode().strip()
        previous = _decode(_git(root, 'show', commit + ':' + INDEX))
        changed = set(_git(root, 'diff', '--name-only', '-z', commit, '--').decode('utf-8').split('\0'))
        changed.update(_git(root, 'ls-files', '--others', '--exclude-standard', '-z').decode('utf-8').split('\0'))
    except (ValueError, json.JSONDecodeError, UnicodeError):
        return ['BASE_UNAVAILABLE:full history and an existing base index are required']
    old_modules = {item['id']: item for item in previous.get('modules', [])}
    current_ids = {item['id'] for item in document['modules']}
    retired = {item['id'] for item in document.get('retired_modules', [])}
    errors = []
    for identity in old_modules.keys() - current_ids - retired:
        errors.append(f'MODULE_REMOVED:{identity}:explicit retirement record required')
    for module in document['modules']:
        old = old_modules.get(module['id'])
        affected = old and (module['source_paths'] != old['source_paths'] or
            any(_matches(path, [*old['source_paths'], *module['source_paths']]) for path in changed))
        if affected:
            if module['revision'] <= old.get('revision', 0) or module['summary'] == old.get('summary'):
                errors.append(f"MODULE_NOT_REVIEWED:{module['id']}:increment revision and update summary/evidence")
    return errors


def _encode(document):
    return (json.dumps(document, ensure_ascii=False, indent=1) + '\n').encode('utf-8')


def check(root: Path, document: dict, base: str | None = None) -> list[str]:
    """Validate context. No writes, product imports, connections or execution."""
    errors = []
    try:
        if type(document.get('schema_version')) is not int or document['schema_version'] != 1 or not REQUIRED <= document.keys():
            return ['SCHEMA:version/required sections']
        if len(_encode(document)) > MAX_BYTES:
            errors.append('SIZE_BUDGET:24KiB')
        for key in ('project', 'authority', 'delivery', 'maintenance', 'generated'):
            if not isinstance(document[key], dict) or not document[key]:
                errors.append(f'SCHEMA:{key}')
        for key in ('modules', 'decisions', 'open_work', 'reading_order'):
            if not isinstance(document[key], list):
                return [f'SCHEMA:{key} must be a list']
        if not document['reading_order'] or document['reading_order'][0] != INDEX:
            errors.append('SCHEMA:reading_order must start with PROJECT_CONTEXT.yaml')
        if not document['project'].get('name') or not document['project'].get('purpose'):
            errors.append('SCHEMA:project name/purpose')
        for key in ('authority', 'delivery'):
            if not _semantic_record(document[key], identity=False):
                errors.append(f'SCHEMA:{key} summary/refs')
        for key in ('decisions', 'retired_modules'):
            records = document.get(key, [])
            if not isinstance(records, list) or any(not _semantic_record(item) for item in records):
                errors.append(f'SCHEMA:{key} records')
        if not document['maintenance'].get('owner') or not isinstance(document['maintenance'].get('commands'), list) or not document['maintenance']['commands'] or any(not isinstance(item, str) or not item for item in document['maintenance']['commands']):
            errors.append('SCHEMA:maintenance owner/commands')
        date.fromisoformat(document['delivery']['as_of'])
        ids = set()
        for module in document['modules']:
            if not isinstance(module['id'], str) or module['id'] in ids or not module['summary'] or not module['source_paths'] or not module['refs']:
                errors.append('SCHEMA:module identity/summary/paths')
            ids.add(module['id'])
            if type(module['revision']) is not int or module['revision'] < 1:
                errors.append('SCHEMA:module revision')
            if set(module['status']) != {'implementation', 'deployment', 'verification'} or any(value not in STATES for value in module['status'].values()):
                errors.append(f"STATUS_INVALID:{module['id']}")
            if any(module['status'][key] in {'DEPLOYED', 'VERIFIED'} for key in ('deployment', 'verification')):
                if not module.get('evidence', {}).get('refs') or not module.get('evidence', {}).get('as_of'):
                    errors.append(f"EVIDENCE_REQUIRED:{module['id']}")
                else:
                    date.fromisoformat(module['evidence']['as_of'])
        for item in document['open_work']:
            if item['status'] not in STATES or not item['summary'] or not item['refs']:
                errors.append('STATUS_INVALID:open_work')
        for ref in _references(document):
            try:
                _reference(root, ref)
            except ValueError as error:
                errors.append(str(error))
        for ref in sorted(set(_references(document))):
            if ref.startswith('docs/context/') and ref.endswith('.yaml'):
                detail = load_document(_reference(root, ref))
                if detail.get('schema_version') != 1 or detail.get('kind') != 'finance' or not detail.get('rules'):
                    errors.append('SCHEMA:finance detail')
                for item in detail.get('rules', []):
                    if item.get('status') not in STATES or not item.get('summary') or not item.get('refs'):
                        errors.append('SCHEMA:finance rule')
                for path in _references(detail):
                    try:
                        _reference(root, path)
                    except ValueError as error:
                        errors.append(str(error))
        if not errors and generate(root, document) != document['generated']:
            errors.append('GENERATED_STALE:run generate after reviewing semantic changes')
        if base and not errors:
            errors.extend(_incremental(root, document, base))
    except (KeyError, TypeError, ValueError, AttributeError, OSError) as error:
        errors.append(f'SCHEMA:{error}')
    return errors


def _semantic_record(value, *, identity=True):
    return (isinstance(value, dict) and (not identity or isinstance(value.get('id'), str) and bool(value['id']))
            and isinstance(value.get('summary'), str) and bool(value['summary'].strip())
            and isinstance(value.get('refs'), list) and bool(value['refs'])
            and all(isinstance(item, str) and bool(item) for item in value['refs']))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('generate', 'check'))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--base', help='Existing commit containing the prior index; never silently skipped')
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        path = _reference(root, INDEX)
        document = load_document(path)
        if args.command == 'generate':
            document['generated'] = generate(root, document)
            content = _encode(document)
            if len(content) > MAX_BYTES:
                raise ValueError('SIZE_BUDGET:24KiB')
            path.write_bytes(content)
        size = path.stat().st_size
        if size * 10 >= MAX_BYTES * 9:
            print(f'WARNING: {INDEX} uses {size}/{MAX_BYTES} bytes (>=90%)', file=sys.stderr)
        errors = check(root, document, args.base)
    except (ValueError, OSError, json.JSONDecodeError, KeyError) as error:
        errors = [str(error)]
    for error in errors:
        print(error)
    if errors:
        return 1
    print(f'PROJECT_CONTEXT {args.command.upper()} PASS (offline; no runtime claim)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
