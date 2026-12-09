"""SOURCE05 diagnostic protocol: pure tests, no source or production writes."""
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
from uuid import uuid4
import json,sqlite3
import pytest

NOW=datetime(2026,11,10,3,30,tzinfo=timezone.utc)

def recorder(tmp_path):
 from pam.market.quote_diagnostics import QuoteDiagnostics
 run=str(uuid4());return QuoteDiagnostics(tmp_path,run,1,NOW,clock=lambda:NOW),run

def test_query_timeout_is_unknown_not_no_records(tmp_path):
 from pam.market.quote_diagnostics import classify_failure,read_diagnostic
 r,run=recorder(tmp_path);r.stage('WAIT_RESPONSE',request_sent=True)
 r.fail(ValueError('QUOTE_WIRE_TIMEOUT'))
 row=read_diagnostic(tmp_path,run,1)
 assert row['update_state']=='UNKNOWN' and row['outcome']=='FAILED'
 assert row['reason']=='SOURCE05_QUOTE_WIRE_TIMEOUT' and row['phase']=='WAIT_RESPONSE'
 assert row['request_sent'] and not row['response_received']
 assert classify_failure(ValueError('not a safe error token'))['reason']=='SOURCE05_UNCLASSIFIED'

def test_empty_result_requires_completed_query_proof(tmp_path):
 r,_=recorder(tmp_path)
 with pytest.raises(ValueError,match='DIAGNOSTIC_NO_RECORDS_PROOF'):
  r.finish('NO_RECORDS','SUCCEEDED','SOURCE05_NO_RECORDS')

def test_no_records_does_not_clear_last_quote_or_claim_updated(tmp_path):
 from pam.market.quote_diagnostics import read_diagnostic
 r,run=recorder(tmp_path);r.stage('UI_BINDING',request_sent=True,response_received=True,http_status=200,row_count=0,query_verified=True)
 r.finish('NO_RECORDS','SUCCEEDED','SOURCE05_NO_RECORDS')
 row=read_diagnostic(tmp_path,run,1)
 assert row['update_state']=='NO_RECORDS' and row['outcome']=='SUCCEEDED'
 assert row['query_date']=='2026-11-10' and row['trader_code']=='0002'
 assert row['diagnostic_id']==run+'-1' and len(json.dumps(row).encode())<16384

def test_database_failure_after_change_keeps_both_facts(tmp_path):
 from pam.market.quote_diagnostics import read_diagnostic
 r,run=recorder(tmp_path);r.stage('PUBLISH',update_state='CHANGED',query_verified=True)
 r.fail(sqlite3.OperationalError('database is locked'))
 row=read_diagnostic(tmp_path,run,1)
 assert row['update_state']=='CHANGED' and row['outcome']=='FAILED'
 assert row['reason']=='SOURCE05_DB_LOCKED' and row['phase']=='PUBLISH' and row['failure_domain']=='LOCAL'

def test_progress_survives_without_terminal_receipt_and_different_run_cannot_reuse(tmp_path):
 from pam.market.quote_diagnostics import read_diagnostic
 r,run=recorder(tmp_path);r.stage('BANK_SELECT')
 assert read_diagnostic(tmp_path,run,1)['outcome']=='RUNNING'
 assert read_diagnostic(tmp_path,str(uuid4()),1) is None

def test_terminal_log_is_immutable_and_arbitrary_payload_is_rejected(tmp_path):
 r,_=recorder(tmp_path)
 with pytest.raises(ValueError,match='DIAGNOSTIC_FIELD'):
  r.stage('WAIT_RESPONSE',cookie='secret')
 r.fail(ValueError('CDP_TIMEOUT'))
 with pytest.raises(ValueError,match='DIAGNOSTIC_TERMINAL'):
  r.stage('DONE')

def test_http_failure_is_not_source_absence(tmp_path):
 from pam.market.quote_diagnostics import classify_failure
 for status,category in((403,'ACCESS'),(429,'POLICY'),(503,'SOURCE')):
  failure=SimpleNamespace(response=SimpleNamespace(status=status))
  exc=ValueError('QUOTE_HTTP_STATUS');exc.http_failure=failure
  row=classify_failure(exc)
  assert row['reason']=='SOURCE05_HTTP_'+str(status) and row['failure_category']==category

def test_corrupt_and_wrong_slot_are_not_reused(tmp_path):
 from pam.market.quote_diagnostics import read_diagnostic
 r,run=recorder(tmp_path);path=r.directory/(r.identity+'.progress.json')
 value=json.loads(path.read_bytes());value['outcome']='SUCCEEDED';path.write_text(json.dumps(value))
 with pytest.raises(ValueError,match='DIAGNOSTIC_BINDING'):read_diagnostic(tmp_path,run,1)

def test_observed_response_cannot_be_erased_by_later_failure(tmp_path):
 r,_=recorder(tmp_path);r.stage('RESPONSE_BODY',request_sent=True,response_received=True,http_status=200)
 r.stage('RESPONSE_BODY',request_sent=False,response_received=False)
 assert r.value['request_sent'] and r.value['response_received']

def test_raw_archive_database_lock_retains_safe_typed_reason(monkeypatch):
 from pam.market.adapters.chinabond_abc import ChinaBondABCAdapter
 from pam.market import source05_evidence
 from pam.market.official_profiles import CHINABOND_ABC_0002
 from pam.market.quote_diagnostics import classify_failure
 def locked(*args,**kwargs):raise sqlite3.OperationalError('database is locked')
 monkeypatch.setattr(source05_evidence,'store_source05',locked)
 adapter=ChinaBondABCAdapter.__new__(ChinaBondABCAdapter);adapter._store=None
 adapter.profile=CHINABOND_ABC_0002
 with pytest.raises(ValueError)as error:adapter.accept_captured(None,quotation_date='2026-11-10')
 assert classify_failure(error.value)['reason']=='SOURCE05_DB_LOCKED'

@pytest.mark.parametrize('cause,code',[
 ('BODY_ROOT_INTEGRITY_STOP','BODY_ROOT_INTEGRITY_STOP'),
 ('BODY_COORDINATION_BUSY','BODY_COORDINATION_BUSY'),
 ('PERSISTENCE_BUSY','DB_LOCKED'),
])
def test_raw_archive_closed_storage_failures_are_distinct(monkeypatch,cause,code):
 from pam.market.adapters.chinabond_abc import ChinaBondABCAdapter
 from pam.market import source05_evidence
 from pam.market.official_profiles import CHINABOND_ABC_0002
 from pam.market.quote_diagnostics import classify_failure
 from pam.core.errors import PersistenceBusy
 def rejected(*args,**kwargs):
  if cause=='PERSISTENCE_BUSY':raise PersistenceBusy()
  raise ValueError(cause)
 monkeypatch.setattr(source05_evidence,'store_source05',rejected)
 adapter=ChinaBondABCAdapter.__new__(ChinaBondABCAdapter);adapter._store=None
 adapter.profile=CHINABOND_ABC_0002
 with pytest.raises(ValueError)as error:adapter.accept_captured(None,quotation_date='2026-11-10')
 result=classify_failure(error.value)
 assert result==dict(reason='SOURCE05_'+code,failure_category='STORAGE',failure_domain='LOCAL')

def test_raw_archive_unknown_exception_text_stays_private(monkeypatch):
 from pam.market.adapters.chinabond_abc import ChinaBondABCAdapter
 from pam.market import source05_evidence
 from pam.market.official_profiles import CHINABOND_ABC_0002
 from pam.market.quote_diagnostics import classify_failure
 def rejected(*args,**kwargs):raise ValueError('untrusted private detail')
 monkeypatch.setattr(source05_evidence,'store_source05',rejected)
 adapter=ChinaBondABCAdapter.__new__(ChinaBondABCAdapter);adapter._store=None
 adapter.profile=CHINABOND_ABC_0002
 with pytest.raises(ValueError)as error:adapter.accept_captured(None,quotation_date='2026-11-10')
 assert str(error.value)=='SOURCE05_ADAPTER_FAILED'
 assert classify_failure(error.value)['reason']=='SOURCE05_ADAPTER_FAILED'

def test_capture_failure_preserves_specific_cause_and_last_stage(tmp_path):
 from pam.market.confirmed_bonds import ConfirmedBondCollectors
 from pam.jobs.market_refresh import MarketJobFailure
 r,run=recorder(tmp_path)
 class Capture:
  attempted=True;received=False;last_failure={'reason':'CDP_TIMEOUT','last_cdp_method':'Runtime.evaluate'}
  def capture(self,**kwargs):
   self.last_failure={'reason':'CDP_TIMEOUT','last_cdp_method':'Runtime.evaluate'}
   self.diagnostic_hook('DATE_PICK');raise ValueError('transport collapsed')
 c=ConfirmedBondCollectors.__new__(ConfirmedBondCollectors)
 c.clock=lambda:NOW;c._start=lambda _:None;c._done=lambda *a:False;c._scope=lambda *a:None
 c._diagnostic=lambda _:r;c.quote_capture=Capture();c.reporter=lambda *a:None
 c.quote_store=SimpleNamespace(failed_refresh=lambda **k:None)
 with pytest.raises(MarketJobFailure):c.quotes(SimpleNamespace(ref=SimpleNamespace(run_id=run,attempt=1)))
 from pam.market.quote_diagnostics import read_diagnostic
 row=read_diagnostic(tmp_path,run,1)
 assert row['reason']=='SOURCE05_CDP_TIMEOUT' and row['phase']=='DATE_PICK'
 assert row['update_state']=='UNKNOWN' and row['request_sent']

def test_interrupted_progress_is_failed_unknown_and_stale_slot_rejected(tmp_path):
 from pam.api.quote_diagnostic import for_run
 r,run=recorder(tmp_path);r.stage('DATE_PICK')
 job=SimpleNamespace(pk=run,attempt=1,scheduled_slot=NOW,status='FAILED',finished_at=NOW,error_category='TIMEOUT')
 row=for_run(tmp_path,job)
 assert row['outcome']=='FAILED' and row['update_state']=='UNKNOWN' and row['reason']=='SOURCE05_INTERRUPTED'
 job.scheduled_slot=NOW+timedelta(hours=1)
 assert for_run(tmp_path,job)['reason']=='SOURCE05_DIAGNOSTIC_INVALID'
