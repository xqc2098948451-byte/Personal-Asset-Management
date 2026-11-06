from types import SimpleNamespace
from django.db import connection
from django.test.utils import CaptureQueriesContext
from pam.api.collection_lane_health import read_lanes


def test_pending_lanes_are_read_only_and_do_not_claim_source_success(strategy_disk,tmp_path,monkeypatch):
    from pam.jobs import collection_scope
    monkeypatch.setattr(collection_scope,'enabled',lambda *_:True)
    with CaptureQueriesContext(connection)as queries:
        rows=read_lanes(SimpleNamespace(data_root=tmp_path))
    assert len(rows)==11
    assert all(row['status']=='PENDING'and row['checked_at']is None for row in rows)
    assert not any(q['sql'].lstrip().upper().startswith(('INSERT','UPDATE','DELETE'))for q in queries)
