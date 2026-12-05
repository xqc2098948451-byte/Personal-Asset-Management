"""Dependency scheduling and verification shared by the backup formats."""

from collections.abc import Hashable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from graphlib import TopologicalSorter
from hashlib import file_digest, sha256
from heapq import heappop, heappush
import json
import stat


class RestoreInvalid(RuntimeError):
    pass


@dataclass(frozen=True)
class DependencyGraph[Node: Hashable]:
    parents: Mapping[Node, Iterable[Node]]

    def order(self) -> Iterator[Node]:
        """Yield ready nodes in declaration order, validating the DAG first."""
        sorter = TopologicalSorter(self.parents)
        sorter.prepare()
        priority = {node: index for index, node in enumerate(self.parents)}
        ready = []
        while sorter.is_active():
            for node in sorter.get_ready():
                heappush(ready, (priority[node], node))
            _, node = heappop(ready)
            yield node
            sorter.done(node)

    def require_closed(self, tables, *, partial=(), errors=None):
        for group in self.order():
            present = set(group).intersection(tables)
            if present and ((group not in partial and len(present) != len(group))
                    or any(not set(parent).issubset(tables) for parent in self.parents[group])):
                raise RestoreInvalid(errors[group] if errors else 'Incomplete bundle table dependency.')


def sqlite_dependencies(database, tables):
    """Read native table edges once. Values and existing seed rows resolve them."""
    return {table: tuple((parent, column, target) for _, _, parent, column, target, *_ in
        database.execute(f'PRAGMA foreign_key_list("{table}")')) for table in tables}


def insert_row(database, table, row):
    # The importer supplies table and column names from its validated allowlist.
    columns = ','.join(f'"{column}"' for column in row)
    placeholders = ','.join('?' for _ in row)
    database.execute(f'INSERT INTO "{table}" ({columns}) VALUES ({placeholders})', tuple(row.values()))


MARKET_ROW_PARENTS = {
    'market_sourceadmission': ('market_marketsource',),
    'market_rawmarketevidence': ('market_rawbody', 'market_marketsource'),
    'market_observation': ('market_rawmarketevidence',),
    'market_evidenceparse': ('market_observation',),
    'market_bodyreference': ('market_observation', 'market_rawbody'),
    'market_fundmetadatarevision': ('market_sourceadmission', 'market_rawmarketevidence'),
    'market_sourcevalidationrecord': ('market_rawmarketevidence',),
    'market_activescope': ('market_protectionowner', 'market_marketsource'),
    'market_retentionpin': ('market_protectionowner', 'market_retentionpolicy', 'market_observation'),
}
LEGACY_MARKET_ORDER = (
    'market_marketsource', 'market_retentionpolicy', 'market_protectionowner',
    'market_sourceadmission', 'market_rawbody', 'market_rawmarketevidence',
    'market_observation', 'market_evidenceparse', 'market_bodyreference',
    'market_fundmetadatarevision', 'market_sourcevalidationrecord', 'market_activescope',
    'market_retentionpin',
)


def market_import_rows(tables, records, *, order=LEGACY_MARKET_ORDER, parents=None):
    edges = MARKET_ROW_PARENTS if parents is None else MARKET_ROW_PARENTS | parents
    for table in DependencyGraph({table: edges.get(table, ()) for table in order}).order():
        for row in records(tables, table):
            yield table, row


def import_rows(database, rows, dependencies, message, *, extra_dependencies=None):
    """Resolve row dependencies even when tables contain cycles or self-links.

    Check against the restored database to include seed rows and keep native
    equality and trigger semantics. Keep the established order within a pass.
    """
    pending = list(rows)
    while pending:
        blocked = []
        for table, row in pending:
            refs = ((parent, target, row[column]) for parent, column, target in dependencies[table])
            if extra_dependencies is not None:
                refs = (*refs, *extra_dependencies(table, row))
            if all(value is None or database.execute(
                    f'SELECT 1 FROM "{parent}" WHERE "{target}"=?', (value,)).fetchone() is not None
                    for parent, target, value in refs):
                insert_row(database, table, row)
            else:
                blocked.append((table, row))
        if len(blocked) == len(pending):
            raise RestoreInvalid(message)
        pending = blocked


def check_components(path):
    from pam.market.evidence import BodyStore

    BodyStore._check_components(path)


def regular(path):
    check_components(path)
    try:
        info = path.lstat()
    except (FileNotFoundError, PermissionError) as exc:
        raise RestoreInvalid("Package file is missing or inaccessible.") from exc
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise RestoreInvalid("Package contains an unsafe file identity.")


def bounded_bytes(path, bound, size_error):
    regular(path)
    size = path.stat().st_size
    if size > bound:
        raise RestoreInvalid(size_error)
    with path.open('rb') as stream:
        raw = stream.read(size + 1)
    if len(raw) != size:
        raise RestoreInvalid('Package file size changed during read.')
    return raw


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def digest(value):
    return sha256(canonical(value)).hexdigest()


_UNBOUND = object()


def read_json(path, bound, *, label='PERSONAL', canonical_only=True, expected_sha256=_UNBOUND):
    raw = bounded_bytes(path, bound, f'{label} file byte bound exceeded.')
    if expected_sha256 is not _UNBOUND and sha256(raw).hexdigest() != expected_sha256:
        raise RestoreInvalid(f'{label} hash differs from durable record.')
    try:
        value = json.loads(raw)
        if canonical_only and canonical(value) != raw:
            raise RestoreInvalid(f'{label} JSON is not canonical.')
    except (ValueError, RecursionError) as exc:
        raise RestoreInvalid(f'{label} JSON is invalid or exceeds nesting bounds.') from exc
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


def file_hash(path):
    with open(path, 'rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def fingerprint(path, *, hash_file=file_hash):
    regular(path)
    return dict(size=path.stat().st_size, sha256=hash_file(path))


def verify_file(path, expected_hash, message, *, size=None):
    regular(path)
    if (size is not None and path.stat().st_size != size) or file_hash(path) != expected_hash:
        raise RestoreInvalid(message)


def verified_bytes(path, expected_hash, size, message):
    raw = bounded_bytes(path, size, message)
    if file_receipt(raw) != {'sha256': expected_hash, 'size': size}:
        raise RestoreInvalid(message)
    return raw


def tree_inventory(root, *, max_entries=None, bound_error='Package entry bound exceeded.'):
    """Enumerate a closed file tree, including empty directories."""
    files, directories, pending = set(), set(), [root]
    while pending:
        for child in pending.pop().iterdir():
            check_components(child)
            name = child.relative_to(root).as_posix()
            if child.is_dir():
                directories.add(name)
                pending.append(child)
            else:
                regular(child)
                files.add(name)
            if max_entries is not None and len(files) + len(directories) > max_entries:
                raise RestoreInvalid(bound_error)
    return files, directories


SPLIT_SNAPSHOT_FIELDS = ('snapshot_id', 'snapshot_at', 'schema_hash', 'migrations',
                         'source_snapshot_sha256', 'personal_hash')


def same_fields(left, right, fields):
    return all(left[key] == right[key] for key in fields)


def split_restore_marker(market_state):
    return dict(scheduler=False, collectors=False, external_requests=False,
                backup_publication=False, market_state=market_state)
