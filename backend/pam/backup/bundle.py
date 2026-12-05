"""File and manifest primitives shared by the backup formats."""

from hashlib import sha256
import json
import stat

from pam.market.evidence import BodyStore


class RestoreInvalid(RuntimeError):
    pass


def regular(path):
    BodyStore._check_components(path)
    try:
        info = path.lstat()
    except (FileNotFoundError, PermissionError) as exc:
        raise RestoreInvalid("Package file is missing or inaccessible.") from exc
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise RestoreInvalid("Package contains an unsafe file identity.")


def bounded_bytes(path, bound, size_error):
    regular(path)
    if path.stat().st_size > bound:
        raise RestoreInvalid(size_error)
    return path.read_bytes()


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def digest(value):
    return sha256(canonical(value)).hexdigest()


def read_json(path, bound):
    raw = bounded_bytes(path, bound, 'PERSONAL file byte bound exceeded.')
    try:
        value = json.loads(raw)
        if canonical(value) != raw:
            raise RestoreInvalid('PERSONAL JSON is not canonical.')
    except (ValueError, RecursionError) as exc:
        raise RestoreInvalid('PERSONAL JSON is invalid or exceeds nesting bounds.') from exc
    return raw, value


def row_counts(tables):
    return {table: len(entry['rows']) for table, entry in tables.items()}


def iter_records(entry, columns=None):
    if columns is None:
        columns = entry['columns']
    return (dict(zip(columns, row, strict=True)) for row in entry['rows'])


def table_hashes(tables):
    return {table: digest(entry) for table, entry in tables.items()}


def verify_table_bindings(manifest, tables, message):
    if (manifest['row_counts'] != row_counts(tables)
            or any(type(value) is not int for value in manifest['row_counts'].values())
            or manifest['table_hashes'] != table_hashes(tables)):
        raise RestoreInvalid(message)


def payload(tables, *, format, component, snapshot_id):
    return dict(format=format, component=component, snapshot_id=snapshot_id, tables=tables)


def verify_payload(value, *, format, component, snapshot_id):
    return (type(value) is dict and value.keys() == {'format', 'component', 'snapshot_id', 'tables'}
            and value['format'] == format and value['component'] == component
            and value['snapshot_id'] == snapshot_id)


def file_receipt(raw):
    return dict(sha256=sha256(raw).hexdigest(), size=len(raw))


def split_restore_marker(market_state):
    return dict(scheduler=False, collectors=False, external_requests=False,
                backup_publication=False, market_state=market_state)
