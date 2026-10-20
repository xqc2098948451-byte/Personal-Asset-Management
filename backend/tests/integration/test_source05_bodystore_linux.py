"""Real processes, SIGKILL and ext4 operations; no external source IO."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import pytest
from django.db import connections
from tests.collector.test_retention_foundation import env, market_template
from tests.collector.test_body_write_intents import api, prepared, BODY

pytestmark = pytest.mark.skipif(os.name != 'posix', reason='Linux storage qualification')

CHILD = '''
import os,sys,signal,time
os.environ['DJANGO_SETTINGS_MODULE']='pam.config.settings'
import django;django.setup()
from pam.market import body_intents as m
from pam.market.evidence import BodyStore
from pam.market.models import RawBody,RawMarketEvidence,RetentionPin
from tests.collector.test_body_write_intents import wire,context,BODY
from pam.market.source05_evidence import prepare_source05
from pathlib import Path
mode,root,identity,stage=sys.argv[1:]
store=BodyStore(root)
def kill():os.kill(os.getpid(),signal.SIGKILL)
if mode=='reconcile':
    print(m.reconcile_intent(identity,store).state,flush=True);sys.exit(0)
if stage=='during_write':
    original=os.write
    def write(fd,b):original(fd,b[:max(1,len(b)//2)]);kill()
    os.write=write
if stage in ('after_fsync','after_replace'):
    target=store if stage=='after_fsync' else m
    name='_rename_noreplace' if stage=='after_fsync' else '_finalize_locked'
    setattr(target,name,lambda *a,**k:kill())
if stage in ('after_body','after_evidence','after_pin'):
    manager={'after_body':RawBody,'after_evidence':RawMarketEvidence,'after_pin':RetentionPin}[stage].objects
    original=manager.create
    def create(*a,**k):original(*a,**k);kill()
    manager.create=create
if stage in ('after_linkage','before_published'):
    original=m._mark_published
    def mark(*a,**k):
        if stage=='after_linkage':original(*a,**k)
        kill()
    m._mark_published=mark
if stage=='after_commit':
    original=m.run_short_write
    def commit(callback,**kw):
        result=original(callback,**kw)
        if callback.__name__=='_save_publication':kill()
        return result
    m.run_short_write=commit
if stage=='pause_writer':
    original=store.write
    def write(body):
        Path(os.environ['TEST_SIGNAL']).write_text('locked')
        while not Path(os.environ['TEST_RELEASE']).exists():time.sleep(.01)
        return original(body)
    store.write=write
if stage=='delayed_writer':
    m.RawBodyWriteIntent.objects.get(pk=identity)
    Path(os.environ['TEST_SIGNAL']).write_text('loaded')
    while not Path(os.environ['TEST_RELEASE']).exists():time.sleep(.01)
if not identity:
    intent=prepare_source05(wire(),**context());identity=str(intent.pk)
if stage=='after_intent':kill()
m.publish_intent(identity,store,BODY)
'''


def child(env, *, mode='publish', identity='', stage='', extra=None):
    settings=os.environ.copy()
    settings.pop('PAM_AUTH_DB_PATH',None)
    settings.update(PAM_DB_PATH=str(env['db']),PAM_ENVIRONMENT='test',PYTHONDONTWRITEBYTECODE='1')
    settings.update(extra or {})
    return subprocess.Popen([sys.executable,'-c',CHILD,mode,str(env['store'].root),str(identity),stage],
        env=settings,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)


@pytest.fixture(autouse=True)
def reap_children(monkeypatch):
    original=subprocess.Popen
    children=[]
    def tracked(*args,**kwargs):
        process=original(*args,**kwargs);children.append(process);return process
    monkeypatch.setattr(subprocess,'Popen',tracked)
    yield
    for process in children:
        if process.poll() is None:process.kill()
        process.communicate(timeout=10)


def finish(process, expected=0):
    stdout,stderr=process.communicate(timeout=30)
    assert process.returncode==expected,(stdout,stderr,process.returncode)
    return stdout


def wait_file(path):
    deadline=time.monotonic()+10
    while not path.exists() and time.monotonic()<deadline:time.sleep(.01)
    assert path.exists()


@pytest.mark.parametrize('stage',['after_intent','during_write','after_fsync','after_replace',
    'after_body','after_evidence','after_pin','after_linkage','before_published','after_commit'])
def test_sigkill_crash_matrix_and_fresh_process_reconciliation(env,stage):
    mod,_=api()
    p=child(env,stage=stage);finish(p,-signal.SIGKILL)
    from pam.market.models import RawBodyWriteIntent
    intent=RawBodyWriteIntent.objects.get()
    expected='CLOSED_NO_BODY' if stage in ('after_intent','during_write','after_fsync') else 'PUBLISHED'
    assert finish(child(env,mode='reconcile',identity=intent.pk)).strip()==expected
    intent.refresh_from_db();assert intent.state==expected
    assert env['m'].RawMarketEvidence.objects.count()==(expected=='PUBLISHED')
    assert env['m'].RetentionPin.objects.count()==(expected=='PUBLISHED')
    if stage in ('during_write','after_fsync'):
        assert 'TEMP_ARTIFACT_REQUIRES_EXPLICIT_RECONCILIATION' in str(mod.audit_store(env['store']))


def test_real_same_hash_processes_preserve_n_evidence(env):
    mod,_=api();intents=[prepared(env,f'2026-10-{day}') for day in (12,13,14,15)]
    processes=[child(env,identity=intent.pk) for intent in intents]
    for p in processes:finish(p)
    assert env['m'].RawBody.objects.count()==1
    assert env['m'].RawMarketEvidence.objects.count()==env['m'].RetentionPin.objects.count()==4
    assert mod.audit_store(env['store'])['ok']


def test_one_writer_crashes_other_publishes_shared_body(env):
    mod,_=api();a,b=prepared(env),prepared(env,'2026-10-13')
    finish(child(env,identity=a.pk))
    finish(child(env,identity=b.pk,stage='after_replace'),-signal.SIGKILL)
    finish(child(env,identity=b.pk,mode='reconcile'))
    assert env['m'].RawBody.objects.count()==1
    assert env['m'].RawMarketEvidence.objects.count()==env['m'].RetentionPin.objects.count()==2


def test_writer_reconciler_process_lock_prevents_close_then_file(env,tmp_path):
    mod,_=api();intent=prepared(env)
    signal_file,release=tmp_path/'locked',tmp_path/'release'
    p=child(env,identity=intent.pk,stage='pause_writer',extra={'TEST_SIGNAL':str(signal_file),'TEST_RELEASE':str(release)})
    wait_file(signal_file)
    reconciler=child(env,mode='reconcile',identity=intent.pk)
    time.sleep(.2);intent.refresh_from_db();assert intent.state=='PREPARED'
    assert reconciler.poll() is None
    release.write_text('continue');finish(p);finish(reconciler)
    intent.refresh_from_db();assert intent.state=='PUBLISHED'


def test_reconciler_closes_before_stale_process_can_write(env,tmp_path):
    mod,_=api();intent=prepared(env)
    signal_file,release=tmp_path/'loaded',tmp_path/'release'
    p=child(env,identity=intent.pk,stage='delayed_writer',extra={'TEST_SIGNAL':str(signal_file),'TEST_RELEASE':str(release)})
    wait_file(signal_file)
    assert mod.reconcile_intent(intent.pk,env['store']).state=='CLOSED_NO_BODY'
    release.write_text('continue')
    stdout,stderr=p.communicate(timeout=30)
    assert p.returncode!=0 and not list(env['store'].root.iterdir())


def test_directory_fsync_and_target_replacement_fail_closed(env,monkeypatch):
    import stat
    mod,_=api();intent=prepared(env);events=[]
    original_fsync=os.fsync;original_rename=env['store']._rename_noreplace
    def fsync(fd):
        events.append('dir' if stat.S_ISDIR(os.fstat(fd).st_mode) else 'file');return original_fsync(fd)
    def rename(*args):events.append('rename');return original_rename(*args)
    monkeypatch.setattr(os,'fsync',fsync);monkeypatch.setattr(env['store'],'_rename_noreplace',rename)
    mod.publish_intent(intent.pk,env['store'],BODY)
    assert events.index('file')<events.index('rename')
    assert 'dir' in events[events.index('rename')+1:]


def test_target_replacement_race_does_not_overwrite_unknown_file(env,monkeypatch):
    mod,_=api();intent=prepared(env);store=env['store'];original=store._rename_noreplace
    target=store.path(intent.response_sha256)
    def race(*args):target.write_bytes(b'unknown replacement');return original(*args)
    monkeypatch.setattr(store,'_rename_noreplace',race)
    with pytest.raises(ValueError):mod.publish_intent(intent.pk,store,BODY)
    intent.refresh_from_db();assert intent.state=='BLOCKED_INTEGRITY'
    assert target.read_bytes()==b'unknown replacement'


@pytest.mark.parametrize('identity',['../escape','f'*63,'F'*64,'/'+'a'*64])
def test_invalid_hash_and_path_traversal_create_nothing(env,identity):
    with pytest.raises(ValueError):env['store'].path(identity)
    assert not list(env['store'].root.iterdir())


def test_directory_substitution_is_integrity_hold(env,monkeypatch,tmp_path):
    mod,_=api();intent=prepared(env);store=env['store'];original=store._rename_noreplace
    target=store.path(intent.response_sha256);displaced=tmp_path/'displaced-shard'
    def race(*args):
        target.parent.rename(displaced)
        target.parent.mkdir();target.write_bytes(BODY)
        return original(*args)
    monkeypatch.setattr(store,'_rename_noreplace',race)
    with pytest.raises(ValueError):mod.publish_intent(intent.pk,store,BODY)
    intent.refresh_from_db();assert intent.state=='BLOCKED_INTEGRITY'
    assert target.read_bytes()==(displaced/intent.response_sha256).read_bytes()==BODY
    assert env['m'].RawMarketEvidence.objects.count()==0


def test_real_different_hash_writers(env):
    from tests.collector.test_body_write_intents import wire,context
    from pam.market.source05_evidence import prepare_source05
    # Distinct valid raw bytes and the same structural meaning stay distinct.
    bodies=[BODY,BODY+b' ']
    intents=[prepare_source05(wire(body),**context(f'2026-10-{12+i}')) for i,body in enumerate(bodies)]
    code=CHILD.replace('m.publish_intent(identity,store,BODY)',
        "m.publish_intent(identity,store,BODY+(b' ' if os.environ.get('PAD') else b''))")
    processes=[]
    for i,intent in enumerate(intents):
        settings=os.environ.copy();settings.pop('PAM_AUTH_DB_PATH',None)
        settings.update(PAM_DB_PATH=str(env['db']),PAM_ENVIRONMENT='test',PAD='1' if i else '')
        processes.append(subprocess.Popen([sys.executable,'-c',code,'publish',str(env['store'].root),str(intent.pk),''],
            env=settings,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True))
    for process in processes:finish(process)
    assert env['m'].RawBody.objects.count()==env['m'].RawMarketEvidence.objects.count()==2
    assert api()[0].audit_store(env['store'])['ok']


def test_no_follow_open_race_blocks_intent_and_forbids_retry(env,tmp_path,monkeypatch):
    mod,_=api();intent=prepared(env);store=env['store'];target=store.path(intent.response_sha256)
    target.parent.mkdir();outside=tmp_path/'outside';outside.mkdir()
    original_open=os.open;opens=[]
    def raced_open(path,flags,*args,**kwargs):
        if path==intent.response_sha256[:2] and kwargs.get('dir_fd') is not None:
            opens.append(path)
            if len(opens)==2:
                target.parent.rmdir();target.parent.symlink_to(outside,target_is_directory=True)
        return original_open(path,flags,*args,**kwargs)
    monkeypatch.setattr(os,'open',raced_open)
    with pytest.raises((ValueError,OSError)):mod.publish_intent(intent.pk,store,BODY)
    assert len(opens)==2
    intent.refresh_from_db();assert intent.state=='BLOCKED_INTEGRITY'
    target.parent.unlink();target.parent.mkdir()
    with pytest.raises(ValueError):mod.publish_intent(intent.pk,store,BODY)
    assert not target.exists() and env['m'].RawMarketEvidence.objects.count()==0
