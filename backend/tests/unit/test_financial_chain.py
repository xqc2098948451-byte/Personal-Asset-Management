from datetime import date
import json
import pytest

from tests.unit.test_liabilities import state


def test_archive_rejects_two_roots_or_disconnected_branch():
    from pam.backup.financial_state import validate_financial_state
    from pam.backup.restore import RestoreInvalid
    from pam.accounts.financial_state import digest
    columns='id owner_id previous_revision_id as_of_date payload content_hash published_generation created_at'.split()
    payload=state()
    rows=[['a'*32,1,None,payload['as_of'],json.dumps(payload),digest(payload),1,'2026-11-08T01:00:00+00:00'],
        ['b'*32,1,None,payload['as_of'],json.dumps(payload),digest(payload),2,'2026-11-08T02:00:00+00:00']]
    tables=dict(accounts_financialstaterevision=dict(columns=columns,rows=rows),auth_user=dict(columns=['id'],rows=[[1]]),
        core_systemstate=dict(columns=['data_generation'],rows=[[2]]))
    with pytest.raises(RestoreInvalid):validate_financial_state(tables)
    rows[1][2]='a'*32
    validate_financial_state(tables)


def test_native_single_root_cannot_be_bypassed_by_raw_insert(strategy_owner):
    from pam.accounts.financial_state import save_financial_state
    from pam.core.transactions import read_generation
    from django.db import connection,IntegrityError,transaction
    save_financial_state(strategy_owner,state(),None,read_generation(),'chain-root')
    with pytest.raises(IntegrityError),transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("""INSERT INTO accounts_financialstaterevision(id,owner_id,previous_revision_id,as_of_date,
                payload,content_hash,published_generation,idempotency_key,created_at)
                SELECT %s,owner_id,NULL,as_of_date,payload,content_hash,published_generation+1,'second-root',created_at
                FROM accounts_financialstaterevision""",['b'*32])
