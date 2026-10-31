"""One isolated Linux synthetic batch; no live source or runtime database."""
import json
import os
import socket
import time

import pytest
from django.db import connection
from tests.collector.test_retention_foundation import env,market_template
from tests.integration.test_wu017_bond_quotes import admitted,feature


@pytest.mark.skipif(os.name!='posix',reason='Physical body publication requires Linux')
def test_147_instrument_batch_and_complete_quote_read(env,monkeypatch):
    monkeypatch.setattr(socket,'create_connection',lambda *a,**kw:pytest.fail('No external source in synthetic verification'))
    candidate,binding=admitted(env,count=147)
    started=time.monotonic()
    result=feature().BondQuoteStore(env['store'],env['owners']).publish(candidate,date_binding=binding,created_at=candidate.captured_at)
    published=time.monotonic()-started
    from pam.api.bonds import _current_quote_rows
    from pam.market.models import BondQuoteCurrent
    queries=[]
    def count(execute,sql,params,many,context):
        queries.append(sql.split(None,1)[0]);return execute(sql,params,many,context)
    started=time.monotonic()
    with connection.execute_wrapper(count):
        pointers=list(BondQuoteCurrent.objects.select_related('quote').order_by('instrument_code','side'))
        rows=list(_current_quote_rows(pointers))
    elapsed=time.monotonic()-started
    assert len(rows)==294 and len({r.instrument_code for r in rows})==147
    assert {r.snapshot_id for r in rows}=={result.snapshot.pk}
    assert all(r.ytm_value is None for r in rows)
    assert len(queries)<1000
    print('BOND_BATCH_COST='+json.dumps(dict(instruments=147,sides=294,publish_seconds=published,read_seconds=elapsed,read_queries=len(queries))))
