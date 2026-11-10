"""An empty query is not a made-up quote/title/date binding."""
from datetime import date,datetime,timezone
from uuid import uuid4
from dataclasses import replace
import pytest
from pam.market import quote_capture as C
from pam.market import quote_navigation as N

def test_empty_query_needs_actual_selected_bank_date_and_both_empty_lists():
 state=dict(url=C.OFFICIAL_UI_URL,bank_selected=True,date_value='2026-11-10',rows=[])
 raw=dict(cashBondList=[])
 assert N.empty_query_matches(state,raw,date(2026,11,10))
 for changed in(dict(state,bank_selected=False),dict(state,date_value='2026-11-09'),dict(state,rows=[['old quote']]),dict(state,url='about:blank')):
  assert not N.empty_query_matches(changed,raw,date(2026,11,10))
 assert not N.empty_query_matches(state,{},date(2026,11,10))
 assert not N.empty_query_matches(state,dict(cashBondList=[{}]),date(2026,11,10))

def test_empty_capture_cannot_become_a_normal_accepted_quote():
 from pam.market.adapters.chinabond_abc import ChinaBondQuoteCandidate
 now=datetime(2026,11,10,3,tzinfo=timezone.utc)
 candidate=ChinaBondQuoteCandidate('SOURCE05','CHINABOND_ABC_0002','1','S05-REAL-OBSERVED-STRICT-v2',uuid4(),'a'*64,'2026-11-10',now,())
 ui=C.EmptyQuoteUIEvidence('q1','q1',C.OFFICIAL_UI_URL,'2026-11-10','0002','a'*64,now,0,'net1','fetch1',True)
 matched=C.MatchedEmptyQuoteCapture(candidate,ui)
 assert matched.validate(date(2026,11,10))==date(2026,11,10)
 assert not hasattr(matched,'date_binding') and ui.payload()['kind']=='VERIFIED_EMPTY_QUERY'
 for changed in(replace(ui,bank_selected=False),replace(ui,row_count=1),replace(ui,selected_date='2026-11-09'),replace(ui,raw_sha256='b'*64),replace(ui,response_identity='other')):
  with pytest.raises(ValueError):C.MatchedEmptyQuoteCapture(candidate,changed).validate(date(2026,11,10))

def test_factory_dns_reason_survives_generic_transport_boundary(tmp_path):
 from types import SimpleNamespace
 from pam.market.official_network import TransportRejected
 def factory(*args,**kwargs):raise TransportRejected('DNS_TIME')
 stages=[]
 capture=SimpleNamespace(binary=tmp_path/'browser',_profile_parent=lambda:tmp_path,
     cdp_factory=factory,diagnostic_hook=lambda phase,**v:stages.append(phase),last_failure=None)
 with pytest.raises(TransportRejected):N.capture_browser(capture,date(2026,11,10),lambda:None)
 assert capture.last_failure['reason']=='DNS_TIME' and stages==['DNS']
