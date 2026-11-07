"""Inert contract shared by local preparation and future reviewed host tools."""
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import json
from pathlib import PurePosixPath
import re
import sqlite3

FROM='ec5171e7586b1a3e4c58c7bf9592cbd8b63bfc99'
FROM_MANIFEST='2b40c437dfc23c60fc94cf94b9bf82f327e2770b1e763be0c0f6555efb0fc46a'
PREDECESSOR_PLAN='678bc304012d6d29d8d6251acbf526e184e2943c5b0227028bb1731ad11c394c'
PREDECESSOR_WRAPPER='4c41e66c9bfdef4d2afd9c4d2a7d25d4d768c5edb793b063d50072e74c389dec'
KEY='calendar-bound-collection-v2'
POLICY_FILE=KEY+'.json'
KIND='PAMCalendarBoundScheduleV16'
OPERATION='CALENDAR_BOUND_SCHEDULE_CAPACITY_V1'
DECISION='APPROVED_EXACT_CALENDAR_SCHEDULE'
CADDY='e3e3f0a9e5c4c74f6d103d069eac8421aca853f883bebf5f44355f75e9b9fb0c'
UI='8011fbae8f98f68d4f1277cd34f398b4c57990ee'
CURSOR_JOBS={'dividend-nav-refresh':'dividend-nav','dividend-fee-refresh':'dividend-fees','dividend-return-refresh':'dividend-returns'}
FEE_KEYS=('fee-monthly-v2/fund-fees','fee-monthly-v2/dividend-fees')
ROLES=frozenset(('pam-web.service','pam-scheduler.service','pam-storage-guard.service','pam-trial-monitor.service','pam-trial-backup-check.service','pam-trial-restore-check.service','pam-intraday-reference.service'))

def require(value,code):
 if not value:raise RuntimeError(code)
def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def seal(raw):return sha256(raw).hexdigest()
def digest(value):return seal(canonical(value))
def aware(value):
 at=datetime.fromisoformat(value.replace('Z','+00:00'))
 # SQLite Django UTC timestamps are naive by storage contract.
 return at.replace(tzinfo=timezone.utc) if at.tzinfo is None else at.astimezone(timezone.utc)
def strict_aware(value):
 at=datetime.fromisoformat(value.replace('Z','+00:00'));require(at.tzinfo is not None and at.utcoffset()==timedelta(0),'UTC_REQUIRED');return at

def validate_window(plan,now):
 created=strict_aware(plan['created_at']);deadline=strict_aware(plan['deadline']);effective=strict_aware(plan['policy']['effective_from_utc'])
 require(created<=now<deadline<strict_aware(plan['original_E']) and 0<(deadline-created).total_seconds()<=3600,'ONE_HOUR_ORIGINAL_WINDOW')
 require(now<effective<strict_aware(plan['original_E']),'FIXED_ACTIVATION_PASSED')

def relative(name):
 p=PurePosixPath(name)
 require(type(name)is str and p.as_posix()==name and name and not p.is_absolute() and '..'not in p.parts and ':'not in name and '\\'not in name,'PACKAGE_PATH')
 return p

def render_unit(name,raw,source,manifest):
 require(name in ROLES and re.fullmatch('[a-f0-9]{40}',source) and re.fullmatch('[a-f0-9]{64}',manifest),'PIN_IDENTITY')
 oldroot=('calendar-auto-'+FROM).encode();newroot=('calendar-schedule-'+source).encode()
 require(oldroot in raw and FROM_MANIFEST.encode()in raw,'UNIT_PIN_ANCHORS')
 body=raw.replace(oldroot,newroot).replace(FROM_MANIFEST.encode(),manifest.encode())
 reverse=body.replace(newroot,oldroot).replace(manifest.encode(),FROM_MANIFEST.encode())
 require(reverse==raw,'UNIT_ONLY_PIN_DELTA')
 if name=='pam-storage-guard.service':
  require(body.count(b'\nCPUQuota=5%\n')==1 and b'\nTimeoutStartSec=180s\n'in body,'GUARD_EXACT_5_TO_20_TIMEOUT180')
  body=body.replace(b'\nCPUQuota=5%\n',b'\nCPUQuota=20%\n')
 return body

def write_authorizer(action,first,second,*rest):
 if action in (sqlite3.SQLITE_SELECT,sqlite3.SQLITE_READ,sqlite3.SQLITE_FUNCTION,sqlite3.SQLITE_TRANSACTION):return sqlite3.SQLITE_OK
 if action==sqlite3.SQLITE_INSERT and first=='jobs_systemsetting':return sqlite3.SQLITE_OK
 if action==sqlite3.SQLITE_UPDATE and first=='jobs_jobdefinition' and second=='next_slot':return sqlite3.SQLITE_OK
 return sqlite3.SQLITE_DENY

def insert_policy_and_cursors(db,policy,next_slot,*,now=lambda:datetime.now(timezone.utc)):
 """Caller already proved all roles stopped and lease expired. No retry/overwrite.

 INSERT and three cursor-only CAS updates share one IMMEDIATE transaction. The
 authorizer rejects changes outside those columns; row identities are literal.
 """
 require(not db.in_transaction,'WRITE_TRANSACTION_ALREADY_OPEN')
 effective=strict_aware(policy['effective_from_utc']);require(now()<effective,'FIXED_ACTIVATION_PASSED')
 db.set_authorizer(write_authorizer)
 try:
  db.execute('BEGIN IMMEDIATE')
  require(db.execute('SELECT 1 FROM jobs_systemsetting WHERE key=?',(KEY,)).fetchone()is None,'POLICY_ALREADY_PRESENT')
  settings=list(db.execute('SELECT key,version,value,updated_at FROM jobs_systemsetting ORDER BY key'))
  all_cursors=list(db.execute('SELECT id,job_key,enabled,config_version,next_slot FROM jobs_jobdefinition ORDER BY id'))
  result=[]
  for key,lane in CURSOR_JOBS.items():
   rows=db.execute('SELECT id,enabled,config_version,next_slot,start_at FROM jobs_jobdefinition WHERE job_key=?',(key,)).fetchall()
   require(len(rows)==1 and rows[0][1]==1,'EXACT_EXISTING_CURSOR_DEFINITION')
   ident,enabled,version,previous,start_at=rows[0]
   latest=db.execute('SELECT MAX(scheduled_slot) FROM jobs_jobrun WHERE definition_id=?',(ident,)).fetchone()[0]
   floor=max(now()+timedelta(microseconds=1),effective,aware(start_at),aware(latest)+timedelta(microseconds=1)if latest else effective)
   following=next_slot(lane,floor);require(following.tzinfo is not None and following>=floor and following>now(),'CURSOR_BACKFILL_REJECTED')
   value=following.astimezone(timezone.utc).replace(tzinfo=None).isoformat(sep=' ')
   count=db.execute('UPDATE jobs_jobdefinition SET next_slot=? WHERE id=? AND job_key=? AND enabled=1 AND config_version=? AND next_slot IS ?',(value,ident,key,version,previous)).rowcount
   require(count==1,'CURSOR_CAS_FAILED');result.append(dict(job_key=key,lane=lane,before=previous,after=value,latest_run=latest))
  stamp=now();require(stamp<effective,'FIXED_ACTIVATION_PASSED')
  db.execute('INSERT INTO jobs_systemsetting(key,version,value,updated_at) VALUES(?,1,?,?)',(KEY,canonical(policy).decode(),stamp.replace(tzinfo=None).isoformat(sep=' ')))
  require(list(db.execute('SELECT key,version,value,updated_at FROM jobs_systemsetting WHERE key<>? ORDER BY key',(KEY,)))==settings,'OLD_SETTINGS_CHANGED')
  changed={row['job_key']:row['after']for row in result}
  require(list(db.execute('SELECT id,job_key,enabled,config_version,next_slot FROM jobs_jobdefinition ORDER BY id'))==[(*row[:4],changed.get(row[1],row[4]))for row in all_cursors],'UNREVIEWED_CURSOR_WRITE')
  require(now()<effective,'FIXED_ACTIVATION_PASSED');db.commit();return result
 except BaseException:
  db.rollback();raise
 finally:db.set_authorizer(None)

def expected_policy(effective):
 at=strict_aware(effective)
 require(datetime(2026,11,7,9,39,43,tzinfo=timezone.utc)<=at<datetime(2026,11,29,16,8,51,590327,tzinfo=timezone.utc),'POLICY_EFFECTIVE_RANGE')
 return dict(kind='PAMCalendarBoundCollectionV2',schema_version=2,
  profile_sha256='a50ee89f5a461326778fa06522c69399171c22303d631e3b2f3c3c47150774d6',
  rc_manifest_sha256='9ff5dd5050d557a3d38378f231778ea47120f5e935d1abc02e9fae572fd6d5e3',
  month_sha256='452499bcba447fce4c15df5e8af7583ed5bc6449d8df194174d678627ba19208',
  effective_from_utc=at.isoformat(),heavy_lanes=['dividend-fees','dividend-returns','fund-fees','fund-returns'],
  heavy_seconds=3000,ordinary_seconds=900,reference_seconds=180,valuation_seconds=120,
  host_interval_seconds=5.1,fee_regular_hour=18,fee_frequency='MONTHLY_SUCCESS_MISSING_ONLY',
  nontrading='MONITOR_CHANGED_ONLY',unknown_calendar='MONITOR_EXPLICIT_UNKNOWN',
  parent_memory_mib=2560,parent_cpu_percent=160,collection_memory_mib=1280,
  collection_cpu_percent=120,guard_cpu_percent=20,pdf_parallelism=1,
  legacy_records='ORIGINAL_SLOT_POLICY',original_jobs_budgets_costs_and_month_preserved=True)
