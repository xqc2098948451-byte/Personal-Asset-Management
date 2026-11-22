"""Preview or apply a sealed dividend archive batch under the active trial runtime."""

import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import stat
import sys
from zipfile import ZipFile

from gold_report_repair_runtime import (
    CONFIG, ROOT, bootstrap, check_trial, packed, require, scheduler_binding,
)


def load_bundle(path, seal):
    require(path.parent == CONFIG and path.name == f'dividend-replay-{seal}.zip', 'DIVIDEND_REPLAY_BUNDLE_PATH')
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as file:
        info = os.fstat(file.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1
                and info.st_mode & 0o077 == 0 and 0 < info.st_size <= 48 << 20, 'DIVIDEND_REPLAY_BUNDLE_TYPE')
        raw = file.read(info.st_size + 1)
    require(len(raw) == info.st_size and sha256(raw).hexdigest() == seal, 'DIVIDEND_REPLAY_BUNDLE_SEAL')
    with ZipFile(BytesIO(raw)) as archive:
        members = archive.infolist()
        require(0 < len(members) <= 80 and sum(m.file_size for m in members) <= 48 << 20
                and len({m.filename for m in members}) == len(members), 'DIVIDEND_REPLAY_MEMBERS')
        manifest = json.loads(archive.read('manifest.json'))
        entries = [*manifest['reports'], *manifest['benchmarks']]
        expected = {e['sha256'] for e in entries}
        require(manifest['schema'] == 1 and re.fullmatch(r'20[0-9]{2}(?:Q[1-4]|Y)', manifest['report_period'])
                and entries
                and len({e['url'] for e in entries}) == len(entries)
                and all(re.fullmatch(r'[a-f0-9]{64}', name) for name in expected)
                and set(archive.namelist()) == expected | {'manifest.json'}, 'DIVIDEND_REPLAY_MANIFEST')
        bodies = {key: archive.read(key) for key in expected}
    for entry in entries:
        body = bodies[entry['sha256']]
        require(len(body) == entry['bytes'] and sha256(body).hexdigest() == entry['sha256'], 'DIVIDEND_REPLAY_BODY')
    return manifest, bodies


def selected_reports(manifest, bodies):
    from pam.market.dividend_live_nav import catalog
    from pam.market.dividend_return_store import make_payload
    from pam.market.fund_return_parsers import extract_report_pdf, parse_domestic_report

    scope = catalog()
    require(manifest['scope_sha256'] == scope['scope_sha256'], 'DIVIDEND_REPLAY_SCOPE')
    identities = {code: dict(parent_code=row['parent_code'], share_class=row['share_class'],
                             target_index=row['index_code']) for code, row in scope['shares'].items()}
    period = manifest['report_period']
    sources, outputs = {}, {}
    for entry in manifest['reports']:
        parent = entry['parent']
        require(parent in scope['parents'] and parent not in sources, 'DIVIDEND_REPLAY_PARENT')
        body = bodies[entry['sha256']]
        parsed = parse_domestic_report(parent, period, extract_report_pdf(body), shares=identities,
                                       include_benchmark=True, verify_annual_coverage=True)
        rows = [row for row in parsed if row['status'] == 'AVAILABLE']
        require(rows == entry['rows'], 'DIVIDEND_REPLAY_REPORT')
        sources[parent] = entry
        for row in rows:
            code = row['share_code']
            require(code not in outputs, 'DIVIDEND_REPLAY_DUPLICATE_SHARE')
            outputs[code] = make_payload(row, entry['publication_date'])
    accepted = manifest.get('share_codes', sorted(set(scope['shares']) - set(manifest['excluded'])))
    require(len(accepted) == len(set(accepted)) and set(outputs) == set(accepted)
            and not set(outputs).intersection(manifest['excluded']), 'DIVIDEND_REPLAY_SHARE_SCOPE')
    return sources, outputs


def prepare(manifest, bodies, store, now):
    from django.db import connection
    from pam.core.transactions import read_transaction
    from pam.jobs.report_collection_schedule import SHANGHAI
    from pam.market.dividend_benchmarks import HUAZHENG_CODE, huazheng_official_urls, parse_history
    from pam.market.dividend_live_nav import DividendEIDRequest, catalog
    from pam.market.fund_return_models import FundReturnEvidence
    from pam.market.fund_return_parsers import parse_report_catalogue

    reports, rows = selected_reports(manifest, bodies)
    parents = tuple(sorted(catalog()['parents']))
    period = manifest['report_period']
    benchmarks, catalogues = {}, {}
    with read_transaction():
        with connection.cursor() as cursor:
            cursor.execute('SHOW transaction_read_only')
            require(cursor.fetchone() == ('on',), 'DIVIDEND_REPLAY_READ_ONLY')
        source_state = database_state(period, rows, manifest['benchmarks'])
        require(not source_state['active'], 'DIVIDEND_REPLAY_BUSY')
        for parent, entry in reports.items():
            url = DividendEIDRequest('detail', parent).url.replace('https://','http://',1)
            evidence = FundReturnEvidence.objects.filter(request_url=url, body__availability='PRESENT').select_related(
                'body').order_by('-captured_at', '-id').first()
            require(evidence is not None, 'DIVIDEND_REPLAY_MISSING_CATALOGUE')
            catalogues[url] = str(evidence.pk)
            evidence.clean()
            catalogue = parse_report_catalogue(parent, store.read(evidence.body_id),
                evidence.captured_at.astimezone(SHANGHAI).date(), allowed_parents=parents)
            latest = max((r for r in catalogue if r['period'] == period),
                         key=lambda r: (r['publication_date'], int(r['instance_id'])), default=None)
            captured = datetime.fromisoformat(entry['captured_at'])
            require(latest and latest['source_url'] == entry['url'] and latest['publication_date'] == entry['publication_date']
                    and date.fromisoformat(entry['publication_date']) <= captured.date() <= now.date()
                    and captured <= now, 'DIVIDEND_REPLAY_REPORT_CATALOGUE')
        for entry in manifest['benchmarks']:
            key = entry['code'] + ':' + entry['period']
            captured = datetime.fromisoformat(entry['captured_at'])
            require(key not in benchmarks and captured <= now, 'DIVIDEND_REPLAY_BENCHMARK')
            if entry['code'] == HUAZHENG_CODE:
                require(entry['url'] in huazheng_official_urls(entry['period']), 'DIVIDEND_BENCHMARK_ORIGINAL_BASE')
            benchmarks[key] = parse_history(bodies[entry['sha256']], code=entry['code'], period=entry['period'],
                observed_on=captured.astimezone(SHANGHAI).date(), request_url=entry['url'])
        for entry in [*reports.values(), *manifest['benchmarks']]:
            require(not FundReturnEvidence.objects.filter(request_url=entry['url']).exclude(body_id=entry['sha256']).exists(),
                    'DIVIDEND_REPLAY_SOURCE_CONFLICT')
    return dict(rows=rows, benchmarks=benchmarks, source_state=source_state, catalogues=catalogues)


def database_state(period, shares, benchmarks):
    from pam.backup.models import BackupLease, RestoreTestRecord
    from pam.jobs.models import JobRun
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.dividend_return_models import DividendReturnObservation
    from pam.market.dividend_return_scope import JOB_KEY, recheck_config, require_live_setting

    recheck_config()
    require_live_setting()
    keys = [e['code'] + ':' + e['period'] for e in benchmarks]
    return dict(active=BackupLease.objects.filter(active=True).exists()
                or RestoreTestRecord.objects.filter(status='RUNNING').exists()
                or JobRun.objects.filter(definition__job_key=JOB_KEY, status='RUNNING').exists(),
                reports=list(DividendReturnObservation.objects.filter(period=period, share_code__in=shares).order_by(
                    'payload_hash').values_list('payload_hash', flat=True)),
                benchmarks=list(DividendDataRevision.objects.filter(kind='BENCHMARK', key__in=keys).order_by('payload_hash').values_list('payload_hash', flat=True)))


def apply(manifest, bodies, result, store, binding, month_seal, profile):
    from pam.backup.dividend_returns import validate_originals as validate_reports
    from pam.config.storage_guard import budget_allowed, measure_capacity
    from pam.config.trial_backup_outcome import execution_lock
    from pam.config.trial_profile import assert_trial_operation_allowed
    from pam.config.trial_resource_policy import install_postgresql_storage_policy
    from pam.core.transactions import run_short_write
    from pam.jobs.report_collection_schedule import SHANGHAI
    from pam.market.dividend_benchmarks import reparse
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.dividend_data_store import revision_hash
    from pam.market.dividend_return_models import DividendReturnObservation
    from pam.market.dividend_return_store import observation_hash
    from pam.market.fund_return_models import FundReturnEvidence
    from pam.market.fund_return_store import archive_evidence

    period = manifest['report_period']
    def guard():
        check_trial(month_seal)
        require(database_state(period, result['rows'], manifest['benchmarks']) == result['source_state'],
                'DIVIDEND_REPLAY_STATE_CHANGED')

    with execution_lock(CONFIG / 'ui-static-release.lock'), execution_lock(profile.db_path.with_name(profile.db_path.name + '.trial-backup.lock')):
        require(scheduler_binding() == binding, 'DIVIDEND_REPLAY_BINDING_DRIFT')
        assert_trial_operation_allowed(profile, operation='publication')
        install_postgresql_storage_policy(profile.config_root)
        capacity = measure_capacity(profile.test_root)
        growth = sum(len(body) for digest, body in bodies.items() if store.inspect(digest) is None) + (8 << 20)
        capacity['private_bytes'] += growth
        capacity['free_bytes'] -= growth
        require(budget_allowed(**capacity, profile=profile), 'DIVIDEND_REPLAY_STORAGE')
        guard()
        evidence = {}
        entries = [*manifest['reports'], *manifest['benchmarks']]
        for entry in entries:
            def guard_source():
                guard()
                require(not FundReturnEvidence.objects.filter(request_url=entry['url']).exclude(body_id=entry['sha256']).exists(),
                        'DIVIDEND_REPLAY_SOURCE_CONFLICT')

            ev = archive_evidence(body=bodies[entry['sha256']], url=entry['url'],
                captured_at=datetime.fromisoformat(entry['captured_at']).astimezone(timezone.utc),
                store=store, write_guard=guard_source)
            evidence[entry.get('parent') or entry['code'] + ':' + entry['period']] = ev
        now = datetime.now(timezone.utc)
        reports, benchmarks = {}, {}
        for code, payload in result['rows'].items():
            ev = evidence[payload['parent_code']]
            seal = observation_hash(payload, ev)
            reports[seal] = DividendReturnObservation(share_code=code, index_code=payload['index_code'],
                period=period, payload=payload, payload_hash=seal, evidence=ev, observed_at=now)
        for key, payload in result['benchmarks'].items():
            ev = evidence[key]
            seal = revision_hash('BENCHMARK', key, payload, ev)
            benchmarks[seal] = DividendDataRevision(kind='BENCHMARK', key=key, payload=payload, payload_hash=seal,
                evidence=ev, observed_at=now)
        prior_reports = set(result['source_state']['reports'])
        prior_benchmarks = set(result['source_state']['benchmarks'])
        require(prior_reports <= set(reports) and prior_benchmarks <= set(benchmarks), 'DIVIDEND_REPLAY_NEWER_VALUE')
        validate_reports({'market_dividendreturnobservation': reports}, store.read)
        for row in benchmarks.values():
            ev = row.evidence
            reparse(row.payload, store.read(ev.body_id), ev.captured_at.astimezone(SHANGHAI).date(),
                    request_url=ev.request_url)

        def save():
            guard()
            latest = FundReturnEvidence.objects.filter(request_url__in=result['catalogues'],
                body__availability='PRESENT').order_by('request_url', '-captured_at', '-id').distinct('request_url')
            require({url: str(pk) for url, pk in latest.values_list('request_url', 'id')} == result['catalogues'],
                    'DIVIDEND_REPLAY_CATALOGUE_CHANGED')
            source = {entry['url']: entry['sha256'] for entry in entries}
            archived = FundReturnEvidence.objects.filter(request_url__in=source).values_list('request_url', 'body_id')
            require(set(archived) == set(source.items()), 'DIVIDEND_REPLAY_SOURCE_CONFLICT')
            for models, prior in ((reports, prior_reports), (benchmarks, prior_benchmarks)):
                for digest, row in models.items():
                    if digest not in prior:
                        row.save()
            return dict(reports=len(reports) - len(prior_reports), benchmarks=len(benchmarks) - len(prior_benchmarks))

        return run_short_write(save, operation='dividend_archive_replay')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle', type=Path)
    parser.add_argument('seal')
    parser.add_argument('--apply-proof')
    args = parser.parse_args()
    require(os.getuid() == 1006 and 'PAM_COLLECTION_RUN' not in os.environ
            and re.fullmatch(r'[a-f0-9]{64}', args.seal), 'DIVIDEND_REPLAY_OPERATOR')
    manifest, bodies = load_bundle(args.bundle, args.seal)
    binding = scheduler_binding()
    month_seal = bootstrap(binding)
    check_trial(month_seal)
    from django.db import connection
    from pam.config.postgresql_preflight import verify_limited_database
    from pam.config.trial_profile import load_trial_profile
    from pam.market.evidence import BodyStore

    require(connection.vendor == 'postgresql' and verify_limited_database(component='web') > 0, 'DIVIDEND_REPLAY_DATABASE')
    profile = load_trial_profile(CONFIG, ROOT)
    store = BodyStore(profile.data_root / 'raw-bodies')
    store.require_private_root()
    result = prepare(manifest, bodies, store, datetime.now(timezone.utc))
    proof = sha256(packed(dict(result=result, bundle=args.seal, runtime=binding))).hexdigest()
    output = dict(proof=proof, result=result, report_files=len(manifest['reports']), excluded=manifest['excluded'])
    if args.apply_proof is not None:
        require(args.apply_proof == proof, 'DIVIDEND_REPLAY_PREVIEW_CHANGED')
        output['written'] = apply(manifest, bodies, result, store, binding, month_seal, profile)
    sys.stdout.buffer.write(packed(output))


if __name__ == '__main__':
    main()
