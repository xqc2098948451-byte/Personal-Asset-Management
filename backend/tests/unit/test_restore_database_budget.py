import sqlite3
import pytest

def test_trial_restore_caps_new_database_growth_and_resets_context(tmp_path):
    from pam.backup.split_restore import bounded_restore_databases,limit_restore_database
    db=sqlite3.connect(tmp_path/'target.sqlite3')
    db.execute('PRAGMA page_size=4096')
    db.execute('CREATE TABLE bounded(value BLOB)')
    with bounded_restore_databases(4*4096):
        limit_restore_database(db)
        assert db.execute('PRAGMA max_page_count').fetchone()==(4,)
        db.execute('INSERT INTO bounded VALUES(?)',(b'allowed',));db.commit()
        with pytest.raises(sqlite3.DatabaseError,match='full'):
            db.execute('INSERT INTO bounded VALUES(?)',(b'x'*100000,))
    # The context does not install any cap on unrelated restore connections.
    other=sqlite3.connect(':memory:');limit_restore_database(other)
    assert other.execute('PRAGMA max_page_count').fetchone()[0]>4

@pytest.mark.parametrize('size',[True,0,-1,1.5])
def test_restore_context_refuses_invalid_caps(size):
    from pam.backup.split_restore import bounded_restore_databases
    from pam.backup.restore import RestoreInvalid
    with pytest.raises(RestoreInvalid):
        with bounded_restore_databases(size):pass

def test_cap_refuses_an_already_larger_or_non_delete_database(tmp_path):
    from pam.backup.split_restore import bounded_restore_databases,limit_restore_database
    from pam.backup.restore import RestoreInvalid
    db=sqlite3.connect(tmp_path/'large.sqlite3');db.execute('CREATE TABLE rows(value BLOB)');db.commit()
    with bounded_restore_databases(4096),pytest.raises(RestoreInvalid):limit_restore_database(db)
    db.execute('PRAGMA journal_mode=WAL')
    with bounded_restore_databases(4*4096),pytest.raises(RestoreInvalid):limit_restore_database(db)

@pytest.mark.parametrize('diagnostic',['disk_only','unknown','unavailable'])
def test_cap_refuses_unprovable_temp_storage(tmp_path,diagnostic):
    from pam.backup.split_restore import bounded_restore_databases,limit_restore_database
    from pam.backup.restore import RestoreInvalid
    db=sqlite3.connect(tmp_path/'compile.sqlite3')
    def option(name):
        if diagnostic=='unavailable':raise RuntimeError('unavailable')
        return int(diagnostic=='disk_only' and name=='TEMP_STORE=0')
    db.create_function('sqlite_compileoption_used',1,option)
    with bounded_restore_databases(4*4096),pytest.raises(RestoreInvalid):limit_restore_database(db)
