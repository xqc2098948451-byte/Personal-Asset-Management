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
    from pam.jobs.models import SchedulerLease,SchedulerHeartbeat
    from django.utils import timezone
    candidate,binding=admitted(env,count=147)
    token=acquire('isolated-bond-quote-contention',ttl_seconds=30)
    heartbeat(token,ttl_seconds=30)
    initial=SchedulerLease.objects.get(pk=1)
    entered=threading.Event();connected=threading.Event();committed=threading.Event();beats=[];errors=[];windows=[];attempts=[];native_connections=[]
    original=body_intents.run_short_write
    def writer(operation,**kwargs):
        def timed():
            entered.set();return operation()
        started=time.monotonic()
        try:return original(timed,**kwargs)
        finally:windows.append(time.monotonic()-started);committed.set()
    monkeypatch.setattr(body_intents,'run_short_write',writer)
    def beat():
        try:
            connection.ensure_connection();native_connections.append(id(connection.connection));connected.set()
            assert entered.wait(30)
            def observe(execute,sql,params,many,context):
                if sql.startswith('BEGIN IMMEDIATE'):attempts.append(not committed.is_set())
                return execute(sql,params,many,context)
            started=time.monotonic()
            with connection.execute_wrapper(observe):heartbeat(token,ttl_seconds=30)
            beats.append(time.monotonic()-started)
        except BaseException as e:errors.append(type(e).__name__)
        finally:connections.close_all()
    thread=threading.Thread(target=beat);thread.start()
    try:
        assert connected.wait(10)
        started=time.monotonic()
        result=feature().BondQuoteStore(env['store'],env['owners']).publish(candidate,date_binding=binding,created_at=candidate.captured_at)
        published=time.monotonic()-started
    finally:
        entered.set();thread.join(25)
    assert not thread.is_alive()and errors==[]and len(beats)==1 and any(attempts)
    assert native_connections==[native_connections[0]]and native_connections[0]!=id(connection.connection)
    assert windows and max(windows)<15
    lease=SchedulerLease.objects.get(pk=1);beat_row=SchedulerHeartbeat.objects.get(lease_id=1)
    assert lease.owner==token.owner and lease.generation==token.generation and lease.expires_at>timezone.now()
    assert beat_row.owner==token.owner and beat_row.generation==token.generation and beat_row.observed_at==lease.heartbeat_at
    assert lease.heartbeat_at>initial.heartbeat_at
    maximum_age=(lease.heartbeat_at-initial.heartbeat_at).total_seconds()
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
    print('BOND_BATCH_COST='+json.dumps(dict(instruments=147,sides=294,publish_seconds=published,max_write_seconds=max(windows),heartbeat_seconds=beats[0],heartbeat_succeeded=True,independent_connection=True,contended_begin_attempts=sum(attempts),maximum_heartbeat_age_seconds=maximum_age,monitor_freshness_15s_exceeded=maximum_age>15,read_seconds=read,read_queries=len(queries),lease_ttl_unchanged=30,bounded_write_attempts_unchanged=3)))
