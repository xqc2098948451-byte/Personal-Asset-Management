from graphlib import CycleError
import sqlite3

import pytest

from pam.backup.bundle import DependencyGraph, RestoreInvalid, import_rows, sqlite_dependencies


def test_dependency_graph_orders_declared_tables_and_requires_complete_prefix():
    graph = DependencyGraph({
        ('detail', 'evidence'): (('source',),),
        ('source',): (),
    })

    assert tuple(graph.order()) == (('source',), ('detail', 'evidence'))
    graph.require_closed({'source', 'detail', 'evidence'})
    with pytest.raises(RestoreInvalid):
        graph.require_closed({'source', 'detail'})
    with pytest.raises(RestoreInvalid):
        graph.require_closed({'detail', 'evidence'})


def test_dependency_graph_detects_cycles():
    with pytest.raises(CycleError):
        tuple(DependencyGraph({'a': ('b',), 'b': ('a',)}).order())


def test_row_import_resolves_self_references_with_foreign_keys_enabled():
    with sqlite3.connect(':memory:') as database:
        database.execute('PRAGMA foreign_keys=ON')
        database.execute('CREATE TABLE fact (id INTEGER PRIMARY KEY, parent INTEGER REFERENCES fact(id))')
        rows = [('fact', {'id': 2, 'parent': 1}), ('fact', {'id': 1, 'parent': None})]
        import_rows(database, rows, sqlite_dependencies(database, ('fact',)), 'Missing fact dependency.')
        assert database.execute('SELECT * FROM fact ORDER BY id').fetchall() == [(1, None), (2, 1)]
        with pytest.raises(RestoreInvalid, match='Missing fact dependency'):
            import_rows(database, [('fact', {'id': 3, 'parent': 4})],
                        sqlite_dependencies(database, ('fact',)), 'Missing fact dependency.')
