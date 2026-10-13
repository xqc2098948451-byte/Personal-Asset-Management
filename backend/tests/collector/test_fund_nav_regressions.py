"""Independent boundary counterexamples; synthetic scratch database only."""
from copy import deepcopy
from datetime import date,timedelta
from decimal import Decimal
import hashlib,json
from uuid import uuid4
import pytest
from django.core.exceptions import ValidationError
from django.db import connection
from tests.collector.test_fund_nav import env,market_template,api,contract,adapter,Client,html,NOW

def retire_validation(env,nav):
    nav.validation_active=False
    for group in set(env['m'].RetentionPin.objects.filter(pin_class='SOURCE_VALIDATION').values_list('group',flat=True)):
        env['r'].release_pin_group(group,'wu013-fund-nav','Independent scratch validation retired',env['owners'])

def test_superseded_nav_must_be_releasable_after_validation_retirement(env):
    nav=adapter(env,Client(body=html(day='2020-01-02')))
    old=nav.refresh('000307',now=NOW).rows[0]
    nav.client=Client(body=html(day='2026-10-12'))
    new=nav.refresh('000307',now=NOW).rows[0]
    assert new.pk!=old.pk and nav.current('000307',now=NOW).rows[0].pk==new.pk
    retire_validation(env,nav)
    env['r'].configure_policy(env['r'].Policy('independent-old-nav',observation_days=1,raw_body_days=1))
    decision=env['service'].candidate(old.pk,NOW)
    print('SUPERSEDED_DECISION',decision.reason,decision.eligible)
    assert decision.eligible,'Superseded old NAV has no surviving validation/current dependency and should be GC eligible.'

def test_repeated_current_reads_do_not_accumulate_permanent_pins(env):
    nav=adapter(env);nav.refresh('000307',now=NOW)
    before=env['m'].RetentionPin.objects.count()
    for _ in range(5):nav.current('000307',now=NOW)
    after=env['m'].RetentionPin.objects.count()
    print('READ_PIN_COUNTS',before,after)
    assert after==before,'Repeatedly reading the same current identity should reuse its durable dependency.'

@pytest.mark.parametrize('name,kind',[('摩根纳斯达克100美元A','QDII'),('摩根纳斯达克100人民币C','QDII'),('摩根纳斯达克100人民币A','货币型')])
def test_explicit_morgan_share_currency_or_type_contradiction_rejected(name,kind):
    body=(f'<Root><Fund FundCode="019172" FundDate="2026-10-12" FundName="{name}" '
          f'FundType="{kind}" NetValue="1.1" TotalNetValue="2.2"/></Root>').encode()
    with pytest.raises(ValueError):api().parse_nav(contract('019172'),body,observed_on=NOW.date())

def test_current_revalidates_metadata_before_returning_it(env):
    nav=adapter(env);nav.refresh('000307',now=NOW)
    from pam.market.models import FundMetadataRevision
    from pam.market.contracts import canonical
    original=FundMetadataRevision.objects.get();payload=deepcopy(original.payload)
    payload['benchmark']='INCONSISTENT_UNREVIEWED_BENCHMARK'
    digest=hashlib.sha256(canonical(payload).encode()).hexdigest()
    with connection.cursor() as cursor:
        cursor.execute('''INSERT INTO market_fundmetadatarevision
          (id,source_id,admission_id,evidence_id,code,share_class,currency,retention_class,payload,payload_hash,created_at)
          VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',[
            uuid4().hex,original.source_id.hex,original.admission_id.hex,original.evidence_id.hex,
            original.code,original.share_class,original.currency,'C',json.dumps(payload),digest,
            (original.created_at+timedelta(seconds=1)).replace(tzinfo=None)])
    forged=FundMetadataRevision.objects.order_by('-created_at').first()
    with pytest.raises(ValidationError):forged.clean()
    with pytest.raises(ValidationError):nav.current('000307',now=NOW)

def test_valid_correction_can_return_to_an_earlier_official_value(env):
    nav=adapter(env);first=nav.refresh('000307',now=NOW).rows[0]
    nav.client=Client(body=html(unit='1.3'));second=nav.refresh('000307',now=NOW,correction_of=first.pk).rows[0]
    nav.client=Client(body=html(unit='1.2'))
    result=nav.refresh('000307',now=NOW,correction_of=second.pk)
    assert result.nav.unit_nav==Decimal('1.2')


@pytest.mark.parametrize('newline', [b'\n',b'\r\n'])
def test_admitted_resource_is_portable_between_git_and_windows(tmp_path,monkeypatch,newline):
    import importlib.resources,sys,types
    from pathlib import Path
    import pam.market.funds as funds
    resource=(Path(funds.__file__).parent/'data/source01-v1.json').read_bytes().replace(b'\r\n',b'\n')
    resource=resource.replace(b'\n',newline)
    directory=tmp_path/'exported-market';(directory/'data').mkdir(parents=True)
    (directory/'data/source01-v1.json').write_bytes(resource)
    monkeypatch.setattr(importlib.resources,'files',lambda package:directory)
    name='pam.market._portable_resource_funds'
    module=types.ModuleType(name);module.__package__='pam.market'
    monkeypatch.setitem(sys.modules,name,module)
    exec(compile(Path(funds.__file__).read_bytes(),'portable:funds.py','exec'),module.__dict__)
    assert set(module.NAV_CONTRACTS)==set(funds.NAV_CONTRACTS)
    assert [c.digest for c in module.NAV_CONTRACTS.values()]==[c.digest for c in funds.NAV_CONTRACTS.values()]

@pytest.mark.parametrize('missing',['FundName','FundType'])
def test_morgan_missing_identity_is_rejected(missing):
    import xml.etree.ElementTree as ET
    fields=dict(FundCode='019172',FundDate='2026-10-12',FundName='摩根纳斯达克100人民币A',FundType='QDII',NetValue='1.1',TotalNetValue='2.2')
    fields.pop(missing)
    with pytest.raises(ValueError):
        api().parse_nav(contract('019172'),ET.tostring(ET.Element('Fund',fields)),observed_on=NOW.date())

def test_superseded_nav_keeps_another_owners_history_dependency(env):
    nav=adapter(env,Client(body=html(day='2020-01-02')))
    old=nav.refresh('000307',now=NOW).rows[0]
    env['owners'].register('history-owner',lambda reference:True)
    group=env['r'].pin_inputs('history-owner','immutable-artifact',[old.pk],pin_class='EXPLICIT_HISTORICAL_EVIDENCE',reason='Required history replay',durable=True)
    nav.client=Client(body=html());nav.refresh('000307',now=NOW)
    retire_validation(env,nav)
    assert not env['m'].PinRelease.objects.filter(group=group).exists()
    assert not env['service'].candidate(old.pk,NOW).eligible

def test_old_date_unresolved_conflict_survives_newer_date(env):
    nav=adapter(env,Client(body=html(day='2020-01-02')))
    first=nav.refresh('000307',now=NOW).rows[0]
    nav.client=Client(body=html(day='2020-01-02',unit='1.3'))
    conflict=nav.refresh('000307',now=NOW)
    nav.client=Client(body=html());nav.refresh('000307',now=NOW)
    retire_validation(env,nav)
    assert len(conflict.rows)==2
    assert all(not env['service'].candidate(row.pk,NOW).eligible for row in conflict.rows)
    assert nav._resolve(f'NAV_CURRENT:{first.pk}') is True

def test_nav_constraint_upgrade_preserves_old_observation_and_exact_guards(tmp_path,django_db_blocker):
    from django.core.management import call_command
    from django.db import connections
    from django.db.migrations.executor import MigrationExecutor
    from pam.market import registry,evidence,contracts
    from pam.core.transactions import run_short_write
    from pam.market.models import Observation
    from pam.core.values import utc_now
    original=connection.settings_dict['NAME'];connection.close()
    connection.settings_dict['NAME']=str(tmp_path/'upgrade.scratch.sqlite3')
    with django_db_blocker.unblock():
        try:
            call_command('migrate','market','0005',verbosity=0,interactive=False)
            state=MigrationExecutor(connection).loader.project_state([('market','0005_fund_nav_guards')]).apps
            spec=registry.SourceSpec('upgrade-fixture','v1','www.ecb.europa.eu',('/fixture',),('text/xml',),4096,'FIXTURE_ONLY',1,'cal','UTC')
            source=registry.register_source(spec)
            ev=evidence.archive(source,evidence.BodyStore(tmp_path/'upgrade-bodies'),b'upgrade-fixture',fetched_at=NOW,mime_type='text/xml',request_path='/fixture',parser_version='fixture',as_of_date=NOW.date())
            typed=contracts.NAV('X','A','CNY',NOW.date(),Decimal('1'))
            payload=typed.payload();digest=hashlib.sha256(contracts.canonical(payload).encode()).hexdigest()
            old=run_short_write(lambda:state.get_model('market','Observation').objects.create(source_id=source.pk,evidence_id=ev.pk,kind='nav',retention_class='B',semantic_key=typed.semantic_key().serialize(),as_of_date=NOW.date(),calendar_id='cal',source_timezone='UTC',payload=payload,payload_hash=digest,created_at=utc_now()))
            with connection.cursor() as cursor:
                cursor.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' ORDER BY name")
                before=dict(cursor.fetchall())
            # Bind this exact trigger-preservation proof to NAV migration0006.
            # Later WU migrations legitimately introduce additional guards.
            call_command('migrate','market','0006',verbosity=0,interactive=False)
            with connection.cursor() as cursor:
                cursor.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' ORDER BY name")
                assert dict(cursor.fetchall())==before
                cursor.execute('PRAGMA foreign_key_check');assert cursor.fetchall()==[]
                cursor.execute("SELECT name FROM sqlite_master WHERE name='market_nav_migration_guards'");assert not cursor.fetchall()
            current=Observation.objects.get(pk=old.pk)
            assert current.payload==payload and current.payload_hash==digest and current.nav_revision==0
            current.clean()
            from django.db import IntegrityError
            for sql in ['UPDATE market_observation SET nav_revision=1','DELETE FROM market_observation']:
                with pytest.raises(IntegrityError):
                    with connection.cursor() as cursor:cursor.execute(sql)
        finally:
            connections.close_all();connection.settings_dict['NAME']=original

def test_correction_converging_conflict_to_same_value_resolves_semantic_conflict(env):
    nav=adapter(env);first=nav.refresh('000307',now=NOW).rows[0]
    nav.client=Client(body=html(unit='1.3'))
    conflict=nav.refresh('000307',now=NOW)
    second=next(r for r in conflict.rows if r.pk!=first.pk)
    nav.client=Client(body=html(unit='1.2'))
    corrected=nav.refresh('000307',now=NOW,correction_of=second.pk)
    print('CONVERGED_CONFLICT',corrected.status,[(r.payload['unit_nav'],str(r.previous_identity)) for r in corrected.rows])
    assert corrected.status=='STALE' and corrected.nav.unit_nav==Decimal('1.2'), 'All surviving official branches now agree; there is no remaining value contradiction.'

def test_gc_middle_correction_cannot_resurrect_superseded_retained_original(env):
    nav=adapter(env,Client(body=html(day='2020-01-02')))
    first=nav.refresh('000307',now=NOW).rows[0]
    env['owners'].register('independent-history-owner',lambda reference:True)
    env['r'].pin_inputs('independent-history-owner','saved-report-original',[first.pk],pin_class='EXPLICIT_HISTORICAL_EVIDENCE',reason='Retained original history row',durable=True)
    nav.client=Client(body=html(day='2020-01-02',unit='1.3'))
    second=nav.refresh('000307',now=NOW,correction_of=first.pk).rows[0]
    nav.client=Client(body=html(day='2020-01-02',unit='1.4'))
    third=nav.refresh('000307',now=NOW,correction_of=second.pk).rows[0]
    retire_validation(env,nav)
    assert nav.current('000307',now=NOW).rows==(third,)
    decision=env['service'].candidate(second.pk,NOW)
    print('MIDDLE_CORRECTION_GC',decision.reason,decision.eligible)
    if decision.eligible:
        assert env['service'].delete_observation(decision)
    current=nav.current('000307',now=NOW)
    print('POST_GC_SELECTION',current.status,[r.payload['unit_nav'] for r in current.rows])
    assert current.status=='STALE' and current.nav.unit_nav==Decimal('1.4'), 'GC must not erase the supersedence edge that keeps an otherwise retained old revision inactive.'

def test_failed_forward_migration_restores_exact_schema_triggers_and_old_data(tmp_path,django_db_blocker,monkeypatch):
    from django.core.management import call_command
    from django.db import connections
    from django.db.migrations.executor import MigrationExecutor
    import importlib
    migration=importlib.import_module('pam.market.migrations.0006_remove_observation_market_observation_identity_and_more')
    original=connection.settings_dict['NAME'];connection.close()
    connection.settings_dict['NAME']=str(tmp_path/'failed-upgrade.scratch.sqlite3')
    with django_db_blocker.unblock():
        try:
            call_command('migrate','market','0005',verbosity=0,interactive=False)
            with connection.cursor() as cursor:
                cursor.execute("SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name")
                before=cursor.fetchall()
            executor=MigrationExecutor(connection)
            target=('market','0006_remove_observation_market_observation_identity_and_more')
            exact=executor.loader.disk_migrations[target]
            operation=exact.operations[-1]
            def fail_after_constraint_rebuild(apps,editor):
                with editor.connection.cursor() as cursor:
                    cursor.execute("SELECT count(*) FROM market_nav_migration_guards")
                    assert cursor.fetchone()[0]>0
                raise RuntimeError('INDEPENDENT_FAILURE_BEFORE_TRIGGER_RESTORE')
            monkeypatch.setattr(operation,'code',fail_after_constraint_rebuild)
            with pytest.raises(RuntimeError,match='INDEPENDENT_FAILURE'):
                executor.migrate([target])
            with connection.cursor() as cursor:
                cursor.execute("SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name")
                assert cursor.fetchall()==before
                cursor.execute('PRAGMA foreign_key_check');assert cursor.fetchall()==[]
                cursor.execute('SELECT count(*) FROM django_migrations WHERE app=%s AND name=%s',target)
                assert cursor.fetchone()[0]==0
        finally:
            connections.close_all();connection.settings_dict['NAME']=original


def test_converged_old_date_is_gc_eligible_after_new_date(env):
    nav=adapter(env,Client(body=html(day='2020-01-02')))
    first=nav.refresh('000307',now=NOW).rows[0]
    nav.client=Client(body=html(day='2020-01-02',unit='1.3'))
    conflict=nav.refresh('000307',now=NOW)
    second=next(row for row in conflict.rows if row.pk!=first.pk)
    nav.client=Client(body=html(day='2020-01-02',unit='1.2'))
    corrected=nav.refresh('000307',now=NOW,correction_of=second.pk)
    assert corrected.status=='STALE' and len(corrected.rows)==2
    nav.client=Client(body=html());nav.refresh('000307',now=NOW)
    retire_validation(env,nav)
    for row in corrected.rows:
        assert nav._resolve(f'NAV_CURRENT:{row.pk}') is False
        assert env['service'].candidate(row.pk,NOW).eligible
