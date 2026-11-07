import ast
from datetime import datetime,timedelta,timezone
from pathlib import Path
import sqlite3
import unittest
import deploy_contract as D

NOW=datetime(2026,11,7,12,tzinfo=timezone.utc)

class ContractTests(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(':memory:')
  self.db.executescript('CREATE TABLE jobs_systemsetting(key TEXT PRIMARY KEY,version INTEGER,value TEXT,updated_at TEXT); CREATE TABLE jobs_jobdefinition(id TEXT PRIMARY KEY,job_key TEXT UNIQUE,enabled INTEGER,config_version INTEGER,next_slot TEXT,start_at TEXT); CREATE TABLE jobs_jobrun(id TEXT PRIMARY KEY,definition_id TEXT,scheduled_slot TEXT);')
  self.db.execute("INSERT INTO jobs_systemsetting VALUES('old',3,'secret-preserved','old-time')")
  for n,(key,lane) in enumerate(D.CURSOR_JOBS.items()):self.db.execute('INSERT INTO jobs_jobdefinition VALUES(?,?,1,1,?,?)',(str(n),key,'2026-11-01 00:00:00','2026-11-01 00:00:00'))
  self.db.commit()
 def tearDown(self):self.db.close()
 def test_insert_only_and_exact_three_cursor_updates(self):
  before=list(self.db.execute('SELECT * FROM jobs_systemsetting'))
  result=D.insert_policy_and_cursors(self.db,{'effective_from_utc':(NOW+timedelta(minutes=5)).isoformat()},lambda lane,after:after+timedelta(minutes=1),now=lambda:NOW)
  self.assertEqual(list(self.db.execute("SELECT * FROM jobs_systemsetting WHERE key='old'")),before)
  self.assertEqual(len(result),3)
  self.assertEqual(self.db.execute('SELECT count(*) FROM jobs_jobrun').fetchone()[0],0)
  self.assertTrue(all(D.aware(row['after'])>NOW for row in result))
 def test_existing_policy_is_never_overwritten(self):
  self.db.execute('INSERT INTO jobs_systemsetting VALUES(?,1,?,?)',(D.KEY,'bad','old')); self.db.commit()
  with self.assertRaisesRegex(RuntimeError,'POLICY_ALREADY_PRESENT'):D.insert_policy_and_cursors(self.db,{'effective_from_utc':(NOW+timedelta(minutes=5)).isoformat()},lambda l,a:a,now=lambda:NOW)
  self.assertEqual(self.db.execute('SELECT value FROM jobs_systemsetting WHERE key=?',(D.KEY,)).fetchone(),('bad',))
 def test_cursor_after_latest_run_and_activation(self):
  self.db.execute("INSERT INTO jobs_jobrun VALUES('run','0','2026-11-08 00:00:00')");self.db.commit()
  result=D.insert_policy_and_cursors(self.db,{'effective_from_utc':(NOW+timedelta(minutes=5)).isoformat()},lambda l,a:a,now=lambda:NOW)
  row=next(r for r in result if r['job_key']==next(iter(D.CURSOR_JOBS)))
  self.assertGreater(D.aware(row['after']),datetime(2026,11,8,tzinfo=timezone.utc))
 def test_expired_activation_and_backfill_roll_back(self):
  for effective,nextfn in ((NOW,lambda l,a:a),(NOW+timedelta(minutes=5),lambda l,a:NOW-timedelta(days=1))):
   with self.assertRaises(RuntimeError):D.insert_policy_and_cursors(self.db,{'effective_from_utc':effective.isoformat()},nextfn,now=lambda:NOW)
   self.assertIsNone(self.db.execute('SELECT 1 FROM jobs_systemsetting WHERE key=?',(D.KEY,)).fetchone())
 def test_sql_authorizer_closed_write_set(self):
  self.db.set_authorizer(D.write_authorizer)
  with self.assertRaises(sqlite3.DatabaseError):self.db.execute("UPDATE jobs_systemsetting SET value='oops' WHERE key='old'")
  with self.assertRaises(sqlite3.DatabaseError):self.db.execute("UPDATE jobs_jobdefinition SET enabled=0")
  with self.assertRaises(sqlite3.DatabaseError):self.db.execute("INSERT INTO jobs_jobrun VALUES('x','0','x')")
 def test_unit_delta_only_pins_and_guard_cpu(self):
  old=b'[Service]\nExecStart=/releases/calendar-auto-'+D.FROM.encode()+b'/runtime.py '+D.FROM_MANIFEST.encode()+b'\nCPUQuota=5%\nTimeoutStartSec=180s\n'
  new=D.render_unit('pam-storage-guard.service',old,'a'*40,'b'*64)
  self.assertIn(b'calendar-schedule-'+b'a'*40,new);self.assertIn(b'CPUQuota=20%',new);self.assertIn(b'TimeoutStartSec=180s',new)
  with self.assertRaises(RuntimeError):D.render_unit('pam-storage-guard.service',old.replace(b'CPUQuota=5%',b'CPUQuota=10%'),'a'*40,'b'*64)
 def test_bounded_original_window(self):
  p={'created_at':NOW.isoformat(),'deadline':(NOW+timedelta(hours=1,seconds=1)).isoformat(),'original_E':(NOW+timedelta(days=1)).isoformat(),'policy':{'effective_from_utc':(NOW+timedelta(minutes=5)).isoformat()}}
  with self.assertRaises(RuntimeError):D.validate_window(p,NOW)
 def test_rendered_templates_parse_without_host_execution(self):
  home=Path(__file__).parent
  for path in home.glob('*.py'):ast.parse(path.read_bytes().replace(b'@@SOURCE@@',b'a'*40).replace(b'@@MANIFEST@@',b'b'*64),filename=path.name)

 def test_full_policy_contract_rejects_ordinary_extension(self):
  policy=D.expected_policy((NOW+timedelta(minutes=5)).isoformat())
  self.assertEqual(policy['ordinary_seconds'],900)
  self.assertEqual(policy['heavy_seconds'],3000)
  self.assertEqual(len(policy['heavy_lanes']),4)
  with self.assertRaises(RuntimeError):D.expected_policy('2027-01-01T00:00:00+00:00')
 def test_before_metadata_is_fresh_and_static_only(self):
  import copy,json,prepare
  old=json.loads((Path('D:/Asset Manage/pam-calendar-auto-20261107/deploy/hotfix-r4/plan.json')).read_bytes())
  before=json.loads((Path('D:/Asset Manage/pam-calendar-schedule-capacity-20261107/deploy/before-20261107T1020Z.json')).read_bytes())
  at=D.strict_aware(before['at']);prepare.validate_before(before,old,at)
  for mutate in (lambda b:b.update(active_runs=[['RUNNING',1]]),lambda b:b['schedule_extension'].update(policy_setting_absent=False),lambda b:b['units']['pam-storage-guard.service']['state'].update(CPUQuotaPerSecUSec='200ms')):
   bad=copy.deepcopy(before);mutate(bad)
   with self.assertRaises(RuntimeError):prepare.validate_before(bad,old,at)
  with self.assertRaises(RuntimeError):prepare.validate_before(before,old,at+timedelta(minutes=6))
 def test_stage_rejects_escape_extra_and_review_mismatch(self):
  import base64,copy,json
  scope={'__name__':'_local_test_stage'}
  raw=(Path(__file__).parent/'stage.py').read_bytes().replace(b'@@SOURCE@@',b'a'*40).replace(b'@@MANIFEST@@',b'b'*64)
  exec(compile(raw,'<local-stage-test>','exec'),scope)
  source='a'*40;native={'kind':D.KIND,'source_commit':source,'calendar_collection_policy':D.expected_policy((NOW+timedelta(minutes=5)).isoformat()),'files':{'runtime.py':{'sha256':D.seal(b'pass\n'),'size':5}}}
  mraw=D.canonical(native);scope['MANIFEST']=D.seal(mraw)
  controls={n:b'pass\n'for n in ('controller.py','control_common.py','deploy_contract.py','role_preflight.py','probe_api.py','p2_probe.py','pdf_probe.py','policy_install.py',*('new-'+r for r in D.ROLES))}
  plan=dict(operation=D.OPERATION,operation_revision=4,control_root=str(scope['CONTROL']),release_root=str(scope['RELEASE']),source_commit=source,manifest_sha256=D.seal(mraw),predecessor_source_commit=D.FROM,predecessor_manifest_sha256=D.FROM_MANIFEST,created_at=NOW.isoformat(),deadline=(NOW+timedelta(minutes=30)).isoformat(),policy=native['calendar_collection_policy'],after_units={r:D.seal(b'pass\n')for r in D.ROLES},controls={n:D.seal(v)for n,v in controls.items()},new_migrations=[],caddy_before=D.CADDY,caddy_after=D.CADDY,candidate_manifest_json=mraw.decode())
  praw=D.canonical(plan);review=dict(decision=D.DECISION,plan_sha256=D.seal(praw),controls=plan['controls'])
  files={str(scope['CONTROL']/n):v for n,v in controls.items()};files.update({str(scope['CONTROL']/'plan.json'):praw,str(scope['CONTROL']/'review.json'):D.canonical(review),str(scope['RELEASE']/'manifest.json'):mraw,str(scope['RELEASE']/'runtime.py'):b'pass\n'})
  def encoded(mapping):return D.canonical({'files':{n:dict(size=len(v),sha256=D.seal(v),body=base64.b64encode(v).decode())for n,v in mapping.items()}})
  good=encoded(files);scope['validate'](good,D.seal(good),now=NOW)
  for name in ('/tmp/escape',str(scope['CONTROL']/'extra.txt'),str(scope['CONTROL'])+'/../escape'):
   bad=encoded(dict(files,**{name:b'bad'}))
   with self.assertRaises(ValueError):scope['validate'](bad,D.seal(bad),now=NOW)
  changed=copy.deepcopy(review);changed['controls']={};bad=encoded(dict(files,**{str(scope['CONTROL']/'review.json'):D.canonical(changed)}))
  with self.assertRaises(ValueError):scope['validate'](bad,D.seal(bad),now=NOW)

 def test_prospective_shim_only_accepts_absent_new_row(self):
  import importlib.util,json,sys,types
  from contextlib import closing
  from tempfile import TemporaryDirectory
  from unittest.mock import patch
  spec=importlib.util.spec_from_file_location('_test_common',Path(__file__).parent/'control_common.py');common=importlib.util.module_from_spec(spec);spec.loader.exec_module(common)
  value=D.expected_policy((datetime.now(timezone.utc)+timedelta(minutes=10)).isoformat())
  policy=types.SimpleNamespace(_value=value,expected_manifest=lambda effective:value)
  pam=types.ModuleType('pam');jobs=types.ModuleType('pam.jobs');jobs.calendar_collection_policy=policy;pam.jobs=jobs
  with TemporaryDirectory()as temp,patch.dict(sys.modules,{'pam':pam,'pam.jobs':jobs}):
   root=Path(temp);(root/'config').mkdir();dbpath=root/'fake.sqlite3'
   with closing(sqlite3.connect(dbpath))as db,db:db.execute('CREATE TABLE jobs_systemsetting(key TEXT PRIMARY KEY,version INTEGER,value TEXT)');db.execute("INSERT INTO jobs_systemsetting VALUES('old',7,'preserved')")
   common.ROOT=root;common.URI='file:'+dbpath.as_posix()+'?mode=ro'
   common.policy_binding({'policy':value},{'calendar_collection_policy':value})
   policy.load_from_config(root/'config');policy.require_live_setting()
   with closing(sqlite3.connect(dbpath))as db,db:db.execute('INSERT INTO jobs_systemsetting VALUES(?,1,?)',(D.KEY,json.dumps(value)))
   with self.assertRaisesRegex(RuntimeError,'PROSPECTIVE_POLICY_ROW_EXISTS'):policy.require_live_setting()
   with closing(sqlite3.connect(dbpath))as db,db:self.assertEqual(db.execute("SELECT version,value FROM jobs_systemsetting WHERE key='old'").fetchone(),(7,'preserved'))
 def test_activation_expiry_inside_transaction_rolls_back_every_write(self):
  effective=NOW+timedelta(minutes=5);calls=0
  def now():
   nonlocal calls
   calls+=1
   return NOW if calls<=7 else effective
  before=list(self.db.execute('SELECT * FROM jobs_jobdefinition ORDER BY id'))
  with self.assertRaisesRegex(RuntimeError,'FIXED_ACTIVATION_PASSED'):
   D.insert_policy_and_cursors(self.db,{'effective_from_utc':effective.isoformat()},lambda l,a:a,now=now)
  self.assertEqual(list(self.db.execute('SELECT * FROM jobs_jobdefinition ORDER BY id')),before)
  self.assertIsNone(self.db.execute('SELECT 1 FROM jobs_systemsetting WHERE key=?',(D.KEY,)).fetchone())

 def test_policy_child_sqlite_utc_boundary_keeps_strict_plan_parser(self):
  import importlib.util,types,sys,json
  from unittest.mock import patch
  path=Path(__file__).parent/'control_common.py'
  spec=importlib.util.spec_from_file_location('_strict_common_time',path);common=importlib.util.module_from_spec(spec);spec.loader.exec_module(common)
  with self.assertRaisesRegex(RuntimeError,'UTC_TIMESTAMP_REQUIRED'):common.aware('2026-11-07 11:00:00')
  tree=ast.parse((Path(__file__).parent/'policy_install.py').read_text())
  main=next(node for node in tree.body if isinstance(node,ast.FunctionDef)and node.name=='main')
  for stamp,allowed in (('2000-01-01 00:00:00',True),('2000-01-01T08:00:00+08:00',True),('2099-01-01 00:00:00',False)):
   calls=[]
   C=types.SimpleNamespace(aware=common.aware,contract=D,CORE=('core',),PAUSE=('timer',),
    read=lambda sql:[(stamp,)]if 'expires_at' in sql else [],
    ctl=lambda *args:'ActiveState=inactive\nMainPID=0\nControlPID=0',
    install_policy_and_cursors=lambda plan:(calls.append('install')or []))
   plan={'source_commit':'x','manifest_sha256':'y','policy':{}}
   scope={'bootstrap':lambda:(C,plan),'sys':types.SimpleNamespace(argv=['child','plan','review']),
    'require':common.require,'datetime':datetime,'timezone':timezone,'json':json,'print':lambda *a,**k:None}
   exec(compile(ast.Module(body=[main],type_ignores=[]),'<policy-main>','exec'),scope)
   with self.subTest(stamp=stamp):
    if allowed:scope['main']();self.assertEqual(calls,['install'])
    else:
     with self.assertRaisesRegex(RuntimeError,'POLICY_CHILD_LEASE_MUST_EXPIRE'):scope['main']()
     self.assertEqual(calls,[])

 def test_controller_never_loads_native_models_for_policy_write(self):
  controller=(Path(__file__).parent/'controller.py').read_text()
  self.assertNotIn('C.install_policy_and_cursors(plan)',controller)
  self.assertIn("child('policy_install.py')",controller)
  self.assertIn("'384M'",controller)

 def test_predecessor_receipt_binds_exact_controller_newline_bytes(self):
  import json,prepare
  old=Path('D:/Asset Manage/pam-calendar-auto-20261107/deploy/hotfix-r4')
  wrapper=json.loads((old/'controller-result.json').read_bytes())
  exact=D.canonical(wrapper['receipt'])+b'\n'
  self.assertEqual(prepare.predecessor_result_sha(wrapper),D.seal(exact))
  self.assertNotEqual(prepare.predecessor_result_sha(wrapper),D.digest(wrapper['receipt']))
  stage=(Path(__file__).parent/'stage.py').read_text(encoding='utf-8')
  preparation=(Path(__file__).parent/'prepare.py').read_text(encoding='utf-8')
  self.assertIn("+SOURCE[:12]+'-v4'",stage)
  self.assertIn("+source[:12]+'-v4'",preparation)
  self.assertIn("plan.get('operation_revision')==4",stage)
  self.assertEqual(D.seal(exact),'d555778851720fcd0e9a59b20f77cde1c45ece9b286f82d1aaa80bbe6532aa39')

 def test_v4_stage_reuses_exact_release_and_writes_only_new_controls(self):
  scope={'__name__':'_local_v4_stage'}
  raw=(Path(__file__).parent/'stage.py').read_bytes().replace(b'@@SOURCE@@',b'a'*40).replace(b'@@MANIFEST@@',b'b'*64)
  exec(compile(raw,'<v4-stage>','exec'),scope)
  native=scope['RELEASE']/'runtime.py';control=scope['CONTROL']/'controller.py'
  files=[(native,b'actual-native'),(control,b'new-control')]
  self.assertEqual(scope['verify_reused_release'](files,reader=lambda p:b'actual-native',inventory=lambda:{native}),1)
  with self.assertRaisesRegex(ValueError,'HOTFIX_REUSED_NATIVE_BYTES'):
   scope['verify_reused_release'](files,reader=lambda p:b'changed',inventory=lambda:{native})
  with self.assertRaisesRegex(ValueError,'HOTFIX_REUSED_NATIVE_FILE_SET'):
   scope['verify_reused_release'](files,reader=lambda p:b'actual-native',inventory=lambda:{native,scope['RELEASE']/'extra.py'})
  self.assertEqual(scope['control_members'](files),[(control,b'new-control')])

 def test_intraday_graph_starts_cold_and_installs_once_in_fresh_process(self):
  import subprocess,sys,textwrap
  code=r"""
import importlib.util,sys,types
from pathlib import Path
p=Path(sys.argv[1]);spec=importlib.util.spec_from_file_location('role',p/'role_preflight.py');R=importlib.util.module_from_spec(spec);spec.loader.exec_module(R)
assert not any(n=='pam.risk'or n.startswith('pam.risk.')for n in sys.modules)
policy=types.SimpleNamespace(install_policy=lambda value:None)
pam=types.ModuleType('pam');jobs=types.ModuleType('pam.jobs');jobs.calendar_collection_policy=policy;pam.jobs=jobs
sys.modules.update({'pam':pam,'pam.jobs':jobs})
for name in('pam.config','pam.market'):
 m=types.ModuleType(name);m.__path__=[];sys.modules[name]=m
jobs.__path__=[]
manifest={'calendar_collection_policy':{'exact':'policy'}}
calls=[]
runtime=types.SimpleNamespace(BASE=Path('/fake/base'),verify=lambda seal:manifest)
R.load=lambda name,path:runtime
R.C=types.SimpleNamespace(policy_binding=lambda plan,m:calls.append('policy_binding'))
def prefix(path,anchor,argv):
 assert not any(n=='pam.risk'or n.startswith('pam.risk.')for n in sys.modules)
 calls.append('native_install');sys.modules['pam.risk']=types.ModuleType('pam.risk')
R.prefix_main=prefix
R.cold_intraday_prefix({'manifest_sha256':'sealed'},Path('/fake/release'))
assert calls==['policy_binding','native_install'],calls
try:R.cold_intraday_prefix({'manifest_sha256':'sealed'},Path('/fake/release'))
except RuntimeError as e:assert str(e)=='INTRADAY_GRAPH_MUST_START_COLD'
else:raise AssertionError('risk identity protection bypassed')
"""
  value=subprocess.run([sys.executable,'-I','-B','-c',textwrap.dedent(code),str(Path(__file__).parent)],capture_output=True,text=True,timeout=10)
  self.assertEqual(value.returncode,0,value.stderr)

 def test_cursor_floor_preserves_actual_existing_definition_start(self):
  import json
  before=json.loads(Path('D:/Asset Manage/pam-calendar-schedule-capacity-20261107/deploy/before-20261107T1020Z.json').read_bytes())
  original={row[0]:row[6]for row in before['definitions']if row[0]in D.CURSOR_JOBS}
  self.assertEqual(set(original),set(D.CURSOR_JOBS))
  for key,start in original.items():self.db.execute('UPDATE jobs_jobdefinition SET start_at=? WHERE job_key=?',(start,key))
  self.db.commit()
  rows=D.insert_policy_and_cursors(self.db,{'effective_from_utc':(NOW+timedelta(minutes=5)).isoformat()},lambda lane,floor:floor,now=lambda:NOW)
  for row in rows:self.assertGreaterEqual(D.aware(row['after']),D.aware(original[row['job_key']]))
  self.assertEqual({row[0]:row[1]for row in self.db.execute('SELECT job_key,start_at FROM jobs_jobdefinition')},original)
 def test_cursor_floor_maximum_of_activation_latest_run_start_and_now(self):
  from contextlib import closing
  cases=((NOW+timedelta(minutes=5),NOW-timedelta(days=1),NOW+timedelta(days=2)),(NOW+timedelta(minutes=5),NOW+timedelta(days=3),NOW+timedelta(days=2)),(NOW+timedelta(days=4),NOW+timedelta(days=3),NOW+timedelta(days=2)),(NOW+timedelta(microseconds=1),NOW-timedelta(days=1),NOW-timedelta(days=2)))
  for effective,latest,start in cases:
   with self.subTest(effective=effective,latest=latest,start=start),closing(sqlite3.connect(':memory:'))as db:
    self.db.backup(db)
    db.execute('UPDATE jobs_jobdefinition SET start_at=?',(start.isoformat(),))
    for ident, in db.execute('SELECT id FROM jobs_jobdefinition').fetchall():db.execute('INSERT INTO jobs_jobrun VALUES(?,?,?)',('run-'+ident,ident,latest.isoformat()))
    db.commit()
    expected=max(NOW+timedelta(microseconds=1),effective,latest+timedelta(microseconds=1),start)
    rows=D.insert_policy_and_cursors(db,{'effective_from_utc':effective.isoformat()},lambda lane,floor:floor,now=lambda:NOW)
    self.assertTrue(all(D.aware(row['after'])==expected for row in rows))

if __name__=='__main__':unittest.main()
