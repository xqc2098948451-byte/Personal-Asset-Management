"""Linux-only bounded proof of candidate PDF flock/pass_fds; no live DB or HTTP.

The exact candidate admission functions run with inert context dependencies and
one 1-byte fake database in a new private control child. Parent is SIGKILLed;
the child's inherited descriptor must retain the lock until child exit.
"""
import ast
from contextlib import contextmanager
from datetime import datetime,timezone
import errno
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import time
from types import SimpleNamespace

HOME=Path(__file__).resolve().parent

def require(v,code):
 if not v:raise RuntimeError(code)
def load_admission(path,expected,db):
 raw=path.read_bytes();require(sha256(raw).hexdigest()==expected,'PDF_CANDIDATE_SHA')
 tree=ast.parse(raw);names={'_regular','_lock_path','_process_lock','pdf_admission'}
 functions=[n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name in names]
 require({n.name for n in functions}==names,'PDF_EXACT_FUNCTIONS')
 admission=next(n for n in functions if n.name=='pdf_admission')
 imports=[n for n in admission.body if isinstance(n,ast.ImportFrom)]
 require([(n.module,[a.name for a in n.names])for n in imports]==[('calendar_collection_policy',['active_at']),('django.db',['connection'])],'PDF_EXACT_DEPENDENCY_BOUNDARIES')
 admission.body=[n for n in admission.body if not isinstance(n,ast.ImportFrom)]
 namespace=dict(contextmanager=contextmanager,errno=errno,os=os,Path=Path,stat=stat,time=time,
  check=lambda:None,current=lambda:('probe',datetime.now(timezone.utc)),remaining_seconds=lambda **k:10,
  active_at=lambda at:True,connection=SimpleNamespace(in_atomic_block=False,settings_dict={'NAME':str(db)}))
 exec(compile(ast.fix_missing_locations(ast.Module(body=functions,type_ignores=[])),str(path),'exec'),namespace)
 return namespace

def bootstrap():
 require(os.name=='posix'and os.getuid()==1006 and len(sys.argv)in(3,4),'PDF_LINUX_UID_ARGS')
 def checked(path):
  require(not any(p.is_symlink()for p in(path,*path.parents)),'PDF_LINK')
  s=path.stat();require(stat.S_ISREG(s.st_mode)and s.st_uid==1006 and s.st_nlink==1 and not s.st_mode&0o077,'PDF_PRIVATE');return path.read_bytes()
 raw=checked(HOME/'plan.json');require(sha256(raw).hexdigest()==sys.argv[1],'PDF_PLAN_SHA');plan=json.loads(raw)
 rr=checked(HOME/'review.json');require(sha256(rr).hexdigest()==sys.argv[2],'PDF_REVIEW_SHA');review=json.loads(rr)
 require(review['decision']=='APPROVED_EXACT_CALENDAR_SCHEDULE'and review['plan_sha256']==sys.argv[1]and review['controls']==plan['controls'],'PDF_REVIEW_BINDING')
 require(sha256(checked(HOME/'control_common.py')).hexdigest()==plan['controls']['control_common.py'],'PDF_COMMON_SHA')
 spec=importlib.util.spec_from_file_location('_pdf_common',HOME/'control_common.py');C=importlib.util.module_from_spec(spec);spec.loader.exec_module(C);C.window(plan,HOME)
 return plan

def parent(source,expected,root):
 n=load_admission(source,expected,root/'fake.sqlite3')
 with n['pdf_admission'](10)as limits:
  require(len(limits['pass_fds'])==1 and limits['timeout']<=10,'PDF_ACTUAL_PASS_FDS')
  child=subprocess.Popen([sys.executable,'-I','-B','-c','import time;time.sleep(8)'],pass_fds=limits['pass_fds'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  print(json.dumps(dict(child_pid=child.pid)),flush=True)
  time.sleep(15)

def main():
 plan=bootstrap()
 if len(sys.argv)==4:
  require(sys.argv[3]=='--parent','PDF_PARENT_ARGS')
  source=Path(plan['release_root'])/'jobs/collection_pdf_admission.py';entry=json.loads(plan['candidate_manifest_json'])['files']['jobs/collection_pdf_admission.py']
  return parent(source,entry['sha256'],HOME/'pdf-lock-probe')
 root=HOME/'pdf-lock-probe';root.mkdir(mode=0o700)
 db=root/'fake.sqlite3';fd=os.open(db,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.write(fd,b'0');os.close(fd)
 source=Path(plan['release_root'])/'jobs/collection_pdf_admission.py';entry=json.loads(plan['candidate_manifest_json'])['files']['jobs/collection_pdf_admission.py']
 n=load_admission(source,entry['sha256'],db);parent_process=None;child_pid=None;released=False
 try:
  parent_process=subprocess.Popen([sys.executable,'-I','-B',str(HOME/'pdf_probe.py'),sys.argv[1],sys.argv[2],'--parent'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
  # Parent prints only one bounded JSON line after its parser child holds fd.
  line=parent_process.stdout.readline(1024);require(line,'PDF_PARENT_RECEIPT');child_pid=json.loads(line)['child_pid']
  os.kill(parent_process.pid,signal.SIGKILL);parent_process.wait(timeout=3)
  os.kill(child_pid,0)
  with n['_process_lock'](n['_lock_path'](db))as held:require(held is None,'PDF_CHILD_MUST_RETAIN_FLOCK')
  end=time.monotonic()+12
  while True:
   with n['_process_lock'](n['_lock_path'](db))as held:
    if held is not None:break
   require(time.monotonic()<end,'PDF_CHILD_EXIT_MUST_RELEASE_FLOCK');time.sleep(.05)
  released=True
  require(sum(p.stat().st_size for p in root.iterdir())<=1024**2,'PDF_TEMP_BOUND')
  print(json.dumps(dict(passed=True,linux=True,os_held_flock=True,actual_pass_fds=True,parent_killed_child_lock_retained=True,child_exit_released=True,live_db_writes=0,source_http=0,crypto=False,limit='EXACT_FUNCTION_AST_WITH_INERT_CONTEXT_NO_PDF_PARSE')))
 finally:
  if parent_process is not None:
   if parent_process.poll()is None:parent_process.kill()
   parent_process.communicate(timeout=3)
  if child_pid is not None and not released:
   try:os.kill(child_pid,signal.SIGTERM)
   except ProcessLookupError:pass

if __name__=='__main__':main()
