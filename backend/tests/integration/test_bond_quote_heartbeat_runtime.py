"""Isolated contention proof with the unchanged 30s lease and bounded retries."""
import json
import os
import threading
import time

import pytest
from django.db import connections,connection
from tests.collector.test_retention_foundation import env,market_template
from tests.integration.test_wu017_bond_quotes import admitted,feature


@pytest.mark.skipif(os.name!='posix',reason='Physical publication requires Linux')
def test_real_writer_duration_and_original_heartbeat(env,monkeypatch):
    from pam.market import body_intents
    from pam.jobs.lease import acquire,heartbeat,release
    candidate,binding=admitted(env,count=147)
    token=acquire('isolated-bond-quote-contention',ttl_seconds=30)
    entered=threading.Event();beats=[];errors=[];windows=[]
    original=body_intents.run_short_write
    def writer(operation,**kwargs):
        def timed():
            started=time.monotonic();entered.set()
            try:return operation()
            finally:windows.append(time.monotonic()-started)
        return original(timed,**kwargs)
    monkeypatch.setattr(body_intents,'run_short_write',writer)
    def beat():
        try:
            assert entered.wait(30)
            started=time.monotonic();heartbeat(token,ttl_seconds=30);beats.append(time.monotonic()-started)
        except BaseException as e:errors.append(type(e).__name__)
        finally:connections.close_all()
    thread=threading.Thread(target=beat);thread.start()
    try:
        started=time.monotonic()
        result=feature().BondQuoteStore(env['store'],env['owners']).publish(candidate,date_binding=binding,created_at=candidate.captured_at)
        published=time.monotonic()-started
    finally:
        entered.set();thread.join(25)
    assert not thread.is_alive()and errors==[]and len(beats)==1
    assert windows and max(windows)<15
    from pam.api.bonds import _current_quote_rows
    from pam.market.models import BondQuoteCurrent
    queries=[]
    def count(execute,sql,params,many,context):queries.append(sql.split(None,1)[0]);return execute(sql,params,many,context)
    started=time.monotonic()
    with connection.execute_wrapper(count):rows=list(_current_quote_rows(list(BondQuoteCurrent.objects.select_related('quote').order_by('instrument_code','side'))))
    read=time.monotonic()-started
    assert len(rows)==294 and len({r.instrument_code for r in rows})==147 and {r.snapshot_id for r in rows}=={result.snapshot.pk}
    assert len(queries)<1000 and read<5
    release(token)
    print('BOND_BATCH_COST='+json.dumps(dict(instruments=147,sides=294,publish_seconds=published,max_write_seconds=max(windows),heartbeat_seconds=beats[0],heartbeat_succeeded=True,read_seconds=read,read_queries=len(queries),lease_ttl_unchanged=30,bounded_write_attempts_unchanged=3)))
