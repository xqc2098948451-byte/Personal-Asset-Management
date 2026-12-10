"""Bounded ChinaBond quote diagnostics; never source or retry authority."""
from datetime import datetime,timezone
from pathlib import Path
from hashlib import sha256
from uuid import UUID,uuid4
import json,os,re,sqlite3
from .official_profiles import quote_profile

LIMIT=16384
PHASES=frozenset('ADMISSION BROWSER_START DNS CDP_SETUP NAVIGATE BANK_SELECT DATE_SELECT DATE_PICK WAIT_RESPONSE RESPONSE_BODY SCHEMA UI_BINDING RAW_ARCHIVE CANDIDATE_VALIDATION COMPARE PUBLISH REFERENCE CLOSE DONE'.split())
UPDATES=frozenset(('UNKNOWN','NO_RECORDS','UNCHANGED','CHANGED'))
OUTCOMES=frozenset(('RUNNING','SUCCEEDED','FAILED','DEFERRED','PARTIAL'))
SAFE_CODES=frozenset('BROWSER_UNAVAILABLE BROWSER_LINUX_REQUIRED BROWSER_LAUNCH_FAILED BROWSER_AGENT_UNAVAILABLE BROWSER_RESPONSE_FAILED BROWSER_REDIRECT_DENIED CDP_TIMEOUT CDP_CLOSED CDP_SIZE CDP_EVENT_LIMIT CDP_COMMAND_REJECTED UI_CAPTURE_TIMEOUT UI_CONTROL_UNAVAILABLE UI_OBSERVATION_FAILED UI_XHR_BINDING UI_XHR_IDENTITY QUOTE_WIRE_TIMEOUT QUOTE_STREAM_EMPTY QUOTE_STREAM_SIZE QUOTE_SIZE QUOTE_TRUNCATED QUOTE_RESPONSE_HEADERS QUOTE_ENCODING QUOTE_MIME QUOTE_FRAMING QUOTE_SCHEMA_SECURITY QUOTE_REQUEST_SCOPE QUOTE_HTTP_STATUS XHR_IDENTITY_UNAVAILABLE ANONYMOUS_AUTH_REQUIRED PAGE_REQUEST_BUDGET PAGE_BYTE_BUDGET CAPTURE_BINDING PROFILE_REQUEST NETWORK DNS DNS_TIMEOUT DNS_REJECTED CONNECT CONNECT_TIMEOUT TLS TLS_TIMEOUT TLS_VERIFY TIME COMPLETION CLOSE_UNKNOWN VALIDATION SOURCE05_CANDIDATE_BINDING_FAILED DATE_BINDING_NOT_ACCEPTED FUTURE_QUOTE_DATE QUOTE_DAY_SCOPE TYPED_CAPTURE_REQUIRED QUOTE_CURRENT_CANNOT_REWIND'.split())
SAFE_CODES=SAFE_CODES|frozenset('DNS_TIME DNS_BUSY DNS_PEER TLS_TRUST TLS_POLICY EMPTY_QUERY_BINDING SOURCE05_ADAPTER_FAILED SETUP_UNKNOWN BLOCKED'.split())

def encoded(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def require(v,code):
 if not v:raise ValueError(code)
def stamp(v):
 require(type(v)is datetime and v.tzinfo is not None and v.utcoffset().total_seconds()==0,'DIAGNOSTIC_TIME');return v.isoformat()
def safe_path(path):
 require(not any(p.is_symlink()for p in(path,*path.parents)),'DIAGNOSTIC_PATH');return path
def location(root,run,attempt,*,source_id='SOURCE05'):
 require(str(UUID(str(run)))==str(run)and type(attempt)is int and 1<=attempt<=3,'DIAGNOSTIC_IDENTITY')
 profile=quote_profile(source_id=source_id)
 root=Path(root).absolute();safe_path(root)
 return safe_path(root/'source-collection'/profile.source_id/'diagnostics'),str(run)+'-'+str(attempt)

def validate(value):
 require(type(value)is dict and set(value)==set('schema_version source_id diagnostic_id run_id attempt scheduled_slot query_date trader_code started_at updated_at finished_at phase update_state outcome reason failure_category failure_domain request_sent response_received http_status row_count query_verified raw_sha256 evidence_id events'.split()),'DIAGNOSTIC_FIELDS')
 profile=quote_profile(source_id=value['source_id'])
 require((value['source_id'],value['trader_code'])==(profile.source_id,profile.trader_code),'DIAGNOSTIC_BINDING')
 for key in('request_sent','response_received','query_verified'):require(type(value[key])is bool,'DIAGNOSTIC_STATE')
 require(value['phase']in PHASES and value['update_state']in UPDATES and value['outcome']in OUTCOMES,'DIAGNOSTIC_STATE')
 for key in('started_at','updated_at','scheduled_slot'):
  parsed=datetime.fromisoformat(value[key]);stamp(parsed)
 require(value['finished_at']is None or stamp(datetime.fromisoformat(value['finished_at']))==value['finished_at'],'DIAGNOSTIC_TIME')
 require(value['query_date']==datetime.fromisoformat(value['scheduled_slot']).astimezone(__import__('zoneinfo').ZoneInfo('Asia/Shanghai')).date().isoformat(),'DIAGNOSTIC_DAY')
 require(value['reason']is None or type(value['reason'])is str and re.fullmatch('SOURCE05_[A-Z0-9_]{1,80}',value['reason']),'DIAGNOSTIC_REASON')
 require(value['failure_category']in(None,'NETWORK','BROWSER','UI','VALIDATION','RESPONSE','POLICY','UNKNOWN','STORAGE','ACCESS','SOURCE')and value['failure_domain']in(None,'LOCAL','SOURCE','UNKNOWN'),'DIAGNOSTIC_STATE')
 require(value['http_status']is None or type(value['http_status'])is int and 100<=value['http_status']<=599,'DIAGNOSTIC_STATE')
 require(value['row_count']is None or type(value['row_count'])is int and 0<=value['row_count']<=10000,'DIAGNOSTIC_STATE')
 require(value['raw_sha256']is None or type(value['raw_sha256'])is str and re.fullmatch('[0-9a-f]{64}',value['raw_sha256']),'DIAGNOSTIC_STATE')
 require(value['evidence_id']is None or str(UUID(value['evidence_id']))==value['evidence_id'],'DIAGNOSTIC_STATE')
 require(type(value['events'])is list and 1<=len(value['events'])<=32,'DIAGNOSTIC_STATE')
 previous=-1
 for event in value['events']:
  require(type(event)is dict and set(event)=={'phase','at','elapsed_ms'}and event['phase']in PHASES and type(event['elapsed_ms'])is int and previous<=event['elapsed_ms']<=3600000,'DIAGNOSTIC_EVENT')
  stamp(datetime.fromisoformat(event['at']));previous=event['elapsed_ms']
 if value['update_state']=='NO_RECORDS':require(value['query_verified']and value['request_sent']and value['response_received']and value['row_count']==0 and value['http_status']==200,'DIAGNOSTIC_NO_RECORDS_PROOF')
 return value

def classify_failure(exc):
 typed=getattr(exc,'diagnostic_code',None)
 if typed in('DB_LOCKED','DATABASE_ERROR','STORAGE_FULL','FILE_IO','BODY_ROOT_INTEGRITY_STOP','BODY_COORDINATION_BUSY'):
  return dict(reason='SOURCE05_'+typed,failure_category='STORAGE',failure_domain='LOCAL')
 status=getattr(getattr(exc,'http_failure',None),'response',None);status=getattr(status,'status',None)
 if type(status)is int and 400<=status<600:
  category='POLICY'if status==429 else'ACCESS'if status in(401,403,405,412)else'SOURCE'if status>=500 else'RESPONSE'
  return dict(reason='SOURCE05_HTTP_'+str(status),failure_category=category,failure_domain='SOURCE',http_status=status)
 if isinstance(exc,sqlite3.Error)or type(exc).__module__.startswith('django.db'):
  code='DB_LOCKED'if str(exc).lower()in('database is locked','database table is locked')else'DATABASE_ERROR'
  return dict(reason='SOURCE05_'+code,failure_category='STORAGE',failure_domain='LOCAL')
 code=str(exc)if str(exc)in SAFE_CODES else'UNCLASSIFIED'
 category='NETWORK'if code.startswith(('DNS','TLS','CONNECT'))or code in('NETWORK','QUOTE_WIRE_TIMEOUT')else'BROWSER'if code.startswith(('BROWSER','CDP'))or code=='CLOSE_UNKNOWN'else'UI'if code.startswith('UI_')else'VALIDATION'if code in('VALIDATION','CAPTURE_BINDING','DATE_BINDING_NOT_ACCEPTED','TYPED_CAPTURE_REQUIRED','QUOTE_DAY_SCOPE','SOURCE05_CANDIDATE_BINDING_FAILED','EMPTY_QUERY_BINDING','SOURCE05_ADAPTER_FAILED')else'RESPONSE'if code.startswith(('QUOTE_','XHR_'))else'POLICY'if code.startswith('PAGE_')else'UNKNOWN'
 return dict(reason=code if code.startswith('SOURCE05_')else'SOURCE05_'+code,failure_category=category,failure_domain='LOCAL'if code in('BROWSER_UNAVAILABLE','BROWSER_LINUX_REQUIRED','BROWSER_LAUNCH_FAILED')else'UNKNOWN')

class QuoteDiagnostics:
 def __init__(self,root,run_id,attempt,slot,*,source_id='SOURCE05',trader_code=None,clock=lambda:datetime.now(timezone.utc)):
  profile=quote_profile(source_id=source_id)
  require(trader_code is None or trader_code==profile.trader_code,'DIAGNOSTIC_BINDING')
  self.directory,self.identity=location(root,str(run_id),attempt,source_id=profile.source_id);self.clock=clock;self.terminal=False
  for path in reversed((self.directory,*self.directory.parents)):
   if not path.exists():path.mkdir(mode=0o700)
  safe_path(self.directory)
  self.value=dict(schema_version=1,source_id=profile.source_id,diagnostic_id=self.identity,run_id=str(run_id),attempt=attempt,scheduled_slot=stamp(slot),query_date=slot.astimezone(__import__('zoneinfo').ZoneInfo('Asia/Shanghai')).date().isoformat(),trader_code=profile.trader_code,started_at=stamp(clock()),updated_at=stamp(clock()),finished_at=None,phase='ADMISSION',update_state='UNKNOWN',outcome='RUNNING',reason=None,failure_category=None,failure_domain=None,request_sent=False,response_received=False,http_status=None,row_count=None,query_verified=False,raw_sha256=None,evidence_id=None,events=[])
  require(not(self.directory/(self.identity+'.json')).exists()and not(self.directory/(self.identity+'.progress.json')).exists(),'DIAGNOSTIC_EXISTS');self.stage('ADMISSION')

 def _write(self,terminal=False):
  validate(self.value)
  value=dict(self.value);value['sha256']=sha256(encoded(value)).hexdigest();raw=encoded(value);require(len(raw)<=LIMIT,'DIAGNOSTIC_LIMIT')
  path=safe_path(self.directory/(self.identity+('.json'if terminal else'.progress.json')))
  temporary=path if terminal else self.directory/('.diag-'+uuid4().hex)
  fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600)
  with os.fdopen(fd,'wb')as f:f.write(raw);f.flush();os.fsync(f.fileno())
  if not terminal:os.replace(temporary,path)
  if os.name=='posix':
   fd=os.open(self.directory,os.O_RDONLY)
   try:os.fsync(fd)
   finally:os.close(fd)

 def stage(self,phase,**values):
  require(not self.terminal,'DIAGNOSTIC_TERMINAL');require(phase in PHASES,'DIAGNOSTIC_PHASE')
  for key,value in values.items():
   require(key in('request_sent','response_received','http_status','row_count','query_verified','raw_sha256','evidence_id','update_state'),'DIAGNOSTIC_FIELD')
   if key in('request_sent','response_received','query_verified'):require(type(value)is bool,'DIAGNOSTIC_FIELD')
   elif key=='http_status':require(type(value)is int and 100<=value<=599,'DIAGNOSTIC_FIELD')
   elif key=='row_count':require(type(value)is int and 0<=value<=10000,'DIAGNOSTIC_FIELD')
   elif key=='raw_sha256':require(type(value)is str and re.fullmatch('[0-9a-f]{64}',value),'DIAGNOSTIC_FIELD')
   elif key=='evidence_id':require(str(UUID(str(value)))==str(value),'DIAGNOSTIC_FIELD');value=str(value)
   elif key=='update_state':require(value in UPDATES,'DIAGNOSTIC_FIELD')
   self.value[key]=(value or self.value[key])if key in('request_sent','response_received','query_verified')else value
  now=self.clock();self.value.update(phase=phase,updated_at=stamp(now))
  if not self.value['events']or self.value['events'][-1]['phase']!=phase:
   require(len(self.value['events'])<32,'DIAGNOSTIC_EVENT_LIMIT')
   elapsed=max(0,int((now-datetime.fromisoformat(self.value['started_at'])).total_seconds()*1000))
   self.value['events'].append(dict(phase=phase,at=stamp(now),elapsed_ms=elapsed))
  self._write()

 def finish(self,update_state,outcome,reason,**fields):
  require(not self.terminal,'DIAGNOSTIC_TERMINAL');require(update_state in UPDATES and outcome in OUTCOMES-{'RUNNING'},'DIAGNOSTIC_OUTCOME')
  require(type(reason)is str and re.fullmatch('SOURCE05_[A-Z0-9_]{1,80}',reason),'DIAGNOSTIC_REASON')
  require(set(fields)<={'failure_category','failure_domain','http_status'},'DIAGNOSTIC_FIELD')
  if update_state=='NO_RECORDS':require(self.value['query_verified']and self.value['request_sent']and self.value['response_received']and self.value['row_count']==0 and self.value['http_status']==200,'DIAGNOSTIC_NO_RECORDS_PROOF')
  self.value.update(update_state=update_state,outcome=outcome,reason=reason,updated_at=stamp(self.clock()),finished_at=stamp(self.clock()),**fields)
  self._write(terminal=True);self.terminal=True

 def fail(self,exc,*,partial=False):
  detail=classify_failure(exc);reason=detail.pop('reason')
  status=self.value['http_status']
  if type(status)is int and status>=400:
   reason='SOURCE05_HTTP_'+str(status)
   detail=dict(http_status=status,failure_category='POLICY'if status==429 else'ACCESS'if status in(401,403,405,412)else'SOURCE'if status>=500 else'RESPONSE',failure_domain='SOURCE')
  self.finish(self.value['update_state'],'PARTIAL'if partial else'FAILED',reason,**detail)

def read_diagnostic(root,run_id,attempt,*,source_id='SOURCE05'):
 directory,identity=location(root,str(run_id),attempt,source_id=source_id)
 for suffix in('.json','.progress.json'):
  path=safe_path(directory/(identity+suffix))
  if not path.exists():continue
  require(path.is_file()and path.stat().st_size<=LIMIT,'DIAGNOSTIC_FILE')
  value=json.loads(path.read_bytes());digest=value.pop('sha256',None)
  require(digest==sha256(encoded(value)).hexdigest()and value['schema_version']==1 and value['source_id']==source_id and value['diagnostic_id']==identity and value['run_id']==str(run_id)and value['attempt']==attempt,'DIAGNOSTIC_BINDING')
  return validate(value)
 return None
