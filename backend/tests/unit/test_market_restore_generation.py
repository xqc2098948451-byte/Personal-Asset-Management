"""Restore-only generation suppression with native SQLite guards intact."""
import sqlite3
import pytest


def database(authorizer):
    db=sqlite3.connect(':memory:')
    db.executescript('''
      PRAGMA foreign_keys=ON;
      PRAGMA recursive_triggers=ON;
      CREATE TABLE jobs_systemsetting(key TEXT PRIMARY KEY,version INTEGER,value TEXT);
      INSERT INTO jobs_systemsetting VALUES('collection-business-generation-v1',7,'{"generation":19}');
      CREATE TABLE market_marketsource(id INTEGER PRIMARY KEY);
      CREATE TRIGGER jobs_setting_version BEFORE UPDATE ON jobs_systemsetting
        WHEN NEW.key!=OLD.key OR NEW.version!=OLD.version+1
        BEGIN SELECT RAISE(ABORT,'setting update must advance its version'); END;
      CREATE TRIGGER collection_business_marketsource_insert AFTER INSERT ON market_marketsource
        BEGIN UPDATE jobs_systemsetting SET version=version+1,
        value=json_set(value,'$.generation',json_extract(value,'$.generation')+1)
        WHERE key='collection-business-generation-v1'; END;
    ''')
    db.set_authorizer(authorizer)
    return db


def test_restore_import_keeps_collection_setting_byte_exact():
    from pam.backup.split_market import _market_import_authorizer
    with database(_market_import_authorizer) as db:
        before=db.execute('SELECT * FROM jobs_systemsetting').fetchall()
        db.execute('INSERT INTO market_marketsource VALUES(1)')
        assert db.execute('SELECT * FROM market_marketsource').fetchall()==[(1,)]
        assert db.execute('SELECT * FROM jobs_systemsetting').fetchall()==before
        # Other direct operational writes keep their native version guard.
        with pytest.raises(sqlite3.IntegrityError,match='advance its version'):
            db.execute('UPDATE jobs_systemsetting SET value=\'{}\'')
        db.execute('UPDATE jobs_systemsetting SET version=version+1')
        assert db.execute('SELECT version FROM jobs_systemsetting').fetchone()==(8,)
        for sql in ('DROP TABLE market_marketsource','PRAGMA foreign_keys=OFF'):
            with pytest.raises(sqlite3.DatabaseError):db.execute(sql)


@pytest.mark.parametrize('change',('table','column','origin','database'))
def test_restore_exception_is_an_exact_closed_boundary(change):
    from pam.backup.split_market import _market_import_authorizer
    fields=dict(table='jobs_systemsetting',column='key',database='main',
        origin='collection_business_marketsource_insert')
    fields[change]='unrelated'
    assert _market_import_authorizer(sqlite3.SQLITE_READ,fields['table'],fields['column'],
        fields['database'],fields['origin'])==sqlite3.SQLITE_OK


def test_regular_restore_authorizer_keeps_live_generation_behavior():
    from pam.backup.split_restore import _import_authorizer
    with database(_import_authorizer) as db:
        db.execute('INSERT INTO market_marketsource VALUES(1)')
        assert db.execute('SELECT version,value FROM jobs_systemsetting').fetchone()==(8,'{"generation":20}')
