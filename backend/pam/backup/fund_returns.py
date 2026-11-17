"""Report comparison projection closure; references resolve inside the archive."""
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from uuid import UUID
from .restore import RestoreInvalid

TABLES={
 'market_fundreturnevidence':tuple('id request_url body_id captured_at'.split()),
 'market_fundreturninput':tuple('id kind identity period payload payload_hash evidence_id observed_at'.split()),
 'market_fundreturncomparison':tuple('id index period payload payload_hash observed_at'.split()),
 'market_fundreturnattempt':tuple('id request_key slot_at claimed_at'.split()),
 'market_fundreturnresult':tuple('id attempt_id status reason evidence_id completed_at retry_at'.split())}


@contextmanager
def archive_policy_context(personal_tables,cutoff):
    """Resolve policy only from paired PERSONAL SQL values; absence means legacy."""
    from pam.config.trial_profile import strict_json
    from pam.core.values import require_utc
    from pam.jobs.calendar_collection_policy import KEY,validation_policy
    require_utc(cutoff)
    value=None
    gold=None;initial=None
    if personal_tables is not None and 'jobs_systemsetting' in personal_tables:
        table=personal_tables['jobs_systemsetting']
        if (type(table)is not dict or set(table)!={'columns','rows'} or
                table['columns']!=['key','version','value','updated_at'] or type(table['rows'])is not list):
            raise ValueError('ARCHIVE_COLLECTION_POLICY_SETTING')
        found=False
        for row in table['rows']:
            if type(row)is not list or len(row)!=4 or type(row[0])is not str:
                raise ValueError('ARCHIVE_COLLECTION_POLICY_SETTING')
            from pam.market import gold_scope, gold_initial
            if row[0] not in (KEY,gold_scope.KEY,gold_initial.KEY):continue
            if row[0]!=KEY:
                if type(row[1])is not int or row[1]!=1 or type(row[2])is not str:
                    raise ValueError('ARCHIVE_GOLD_POLICY_SETTING')
                updated=datetime.fromisoformat(row[3])
                if updated.tzinfo is None:updated=updated.replace(tzinfo=timezone.utc)
                if updated>cutoff:raise ValueError('ARCHIVE_GOLD_POLICY_AFTER_CUTOFF')
                if row[0]==gold_scope.KEY:
                    if gold is not None:raise ValueError('ARCHIVE_GOLD_SCOPE_DUPLICATE')
                    gold=strict_json(row[2].encode('utf-8'))
                else:
                    if initial is not None:raise ValueError('ARCHIVE_GOLD_INITIAL_DUPLICATE')
                    initial=strict_json(row[2].encode('utf-8'))
                continue
            if found or type(row[1])is not int or row[1]!=1 or type(row[2])is not str or type(row[3])is not str:
                raise ValueError('ARCHIVE_COLLECTION_POLICY_SETTING')
            found=True
            updated=datetime.fromisoformat(row[3])
            # Native SQLite DateTimeField values are naive UTC, as in _objects.
            if updated.tzinfo is None:updated=updated.replace(tzinfo=timezone.utc)
            require_utc(updated)
            if updated>cutoff:raise ValueError('ARCHIVE_COLLECTION_POLICY_AFTER_CUTOFF')
            value=strict_json(row[2].encode('utf-8'))
            if type(value)is not dict:raise ValueError('ARCHIVE_COLLECTION_POLICY_SETTING')
    from pam.market.gold_scope import validation_scope
    from pam.market.gold_initial import validation_activity
    with validation_policy(value), validation_scope(gold), validation_activity(initial):yield


def validate_objects(objects,cutoff):
    fields=('captured_at','observed_at','observed_at','claimed_at','completed_at')
    for table,field in zip(TABLES,fields,strict=True):
        for obj in objects[table].values():
            obj.clean()
            if getattr(obj,field)>cutoff:raise ValueError('Fund return record after archive cutoff')
    inputs=objects['market_fundreturninput']
    for comparison in objects['market_fundreturncomparison'].values():
        for declared in comparison.payload['inputs']:
            row=inputs.get(UUID(declared['id']).hex)
            if row is None or (row.kind,row.identity,row.period,row.payload,row.payload_hash,str(row.evidence_id),row.evidence.body_id,row.evidence.request_url)!=(
                    declared['kind'],declared['identity'],declared['period'],declared['payload'],declared['input_hash'],declared['evidence_id'],declared['body_sha256'],declared['source_url']) or row.observed_at>comparison.observed_at:
                raise ValueError('Fund return input closure differs')


def validate_originals(objects,read_body):
    from pam.market.fund_return_parsers import (
        extract_report_pdf, parse_domestic_report, parse_us_factsheet, parse_fx_endpoint, parse_qqqm_growth,
    )
    from pam.market.fund_return_contracts import share_scope
    from pam.market.fund_return_store import QQQM_GROWTH_URL
    texts={};parsed={}
    for row in objects['market_fundreturninput'].values():
        body=read_body(row.evidence.body_id)
        if sha256(body).hexdigest()!=row.evidence.body_id:raise RestoreInvalid('Fund return raw hash differs')
        if row.kind=='FX':
            if row.payload!=parse_fx_endpoint(body,row.identity):raise RestoreInvalid('Fund return FX original differs')
            continue
        if row.evidence.request_url == QQQM_GROWTH_URL:
            value = parse_qqqm_growth(row.period, json.loads(body, parse_float=Decimal),
                                      observed_on=row.observed_at.date())
        else:
            body_id = row.evidence.body_id
            parent = share_scope()[row.identity]['parent_code'] if row.kind == 'DOMESTIC' else row.identity
            key = (row.kind, body_id, parent, row.period)
            if key not in parsed:
                if body_id not in texts:
                    texts[body_id] = extract_report_pdf(body)
                if row.kind == 'DOMESTIC':
                    parsed[key] = {r['share_code']: r for r in parse_domestic_report(parent, row.period, texts[body_id])}
                else:
                    parsed[key] = parse_us_factsheet(row.identity, row.period, texts[body_id])
            value = parsed[key][row.identity] if row.kind == 'DOMESTIC' else parsed[key]
        original_reason = row.payload.get('reason')
        replay_reason = value['reason']
        # The original parser used one code for both of these missing-return
        # outcomes. Preserve its historical record and still compare the value.
        legacy_missing = (row.kind == 'DOMESTIC' and original_reason == 'FULL_PERIOD_RETURN_MISSING'
                          and replay_reason in {'REPORT_PERIOD_NOT_COVERED', 'REPORT_TABLE_LAYOUT_UNSUPPORTED'}
                          and value['nav_return_pct'] is None)
        if value['nav_return_pct'] != row.payload['nav_return_pct'] or (
                replay_reason != original_reason and not legacy_missing):
            raise RestoreInvalid('Fund return performance original differs')
