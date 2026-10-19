"""Independent mechanical checks for the field admission artifact set, offline."""
import csv
import hashlib
import importlib.util
import json
import subprocess
import re
import unicodedata
from collections import Counter
from pathlib import Path

D = Path(__file__).resolve().parent
ROOT = D.parent.parent
P = 'SOURCE02-FORMAL-FIELD-ADMISSION-20261018'
BASE = 'fa92fb86ef4f20972637ca8159ab108776232fb0'


def load(name):
    return json.loads((D / name).read_text(encoding='utf-8-sig'))


def rows(name):
    with (D / name).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def main():
    final = rows('FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv')
    frozen = load('FUND-CURRENT-DIRECT-SALES-BUSINESS-FREEZE-20261018.json')
    expected = next(x['sha256'] for x in frozen['bound_artifacts'] if x['path']=='FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv')
    assert hashlib.sha256((D/'FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv').read_bytes()).hexdigest() == expected
    assert len(final)==len({x['share_code'] for x in final})==79
    assert len({x['parent_code'] for x in final})==23
    assert Counter(x['eligibility'] for x in final)=={'CURRENTLY_AVAILABLE':29,'TEMPORARY_CURRENT_EXCLUSION':48,'INELIGIBLE':2}
    registry=load('SOURCE02-FORMAL-FIELD-SOURCE-REGISTRY-20261018.json')
    observations=load(P+'-observations.json'); obs={x['observation_id']:x for x in observations}
    assessment=load(P+'.json'); policy=load('SOURCE-FIELD-FORMAL-ADMISSION-OWNER-POLICY-20261018.json')
    assert policy['EXPLICIT_PERMISSION_REQUIRED']=='NO'
    assert policy['EXPLICIT_CURRENT_PROHIBITION_FAILS_CLOSED']=='YES'
    assert policy['nav_in_source02_gate'] is False
    assert len({x['source_entry_id'] for x in registry})==len(registry)
    fields=set(policy['required_field_groups']); assert len(fields)==9
    formal_cells=set()
    literal_text_cache={}
    for e in registry:
        assert e['field_group'] in fields
        assert e['formal_status'] in {'FORMAL_V1','FORMAL_V1_PARTIAL_SCOPE','TECHNICALLY_NOT_FETCHABLE','FIELD_NOT_PRESENT','EXPLICIT_CURRENT_PROHIBITION','SEMANTICS_NOT_VALIDATED','HISTORICAL_ONLY'}
        formal=set(e['formal_exact_codes']); scope=set(e['exact_codes_or_parent_scope'])
        assert formal <= scope <= {x['share_code'] for x in final}
        if formal:
            assert e['explicit_current_prohibition']!='YES'
            assert e['formal_status'] in {'FORMAL_V1','FORMAL_V1_PARTIAL_SCOPE'}
            proof=set()
            for oid in e['observation_ids']:
                o=obs[oid]
                if o['assessment']!='FORMAL_V1':
                    continue
                assert o['hash_verified'] and o['retrieved_at']
                assert not o.get('supporting_only'), 'AUXILIARY_EVIDENCE_CANNOT_BE_STANDALONE_FIELD_SOURCE'
                assert o['accepted_observation'].get('evidence_kind') not in {'CURRENT_NOTICE_VERSION_CHECK','CURRENT_EXACT_SCOPE_BINDING','PUBLIC_UI_STATUS_SEMANTICS'}
                assert o['accepted_observation'].get('field_group') != 'EVIDENCE_HIERARCHY'
                assert o['recent_automated_receipt'] or o['normal_browser_capture']
                assert 'OWNER_PROVIDED' not in o['source_type'] or o['recent_automated_receipt']['receipt_file']==P+'-current-fetch.jsonl'
                if o['literal_quote_match'] is not None:
                    assert o['literal_quote_match']
                raw=D/o['raw_path']; data=raw.read_bytes()
                if o['artifact_hash_transform']=='CRLF_TO_LF_TEXT_CAPTURE_ONLY':
                    assert raw.name.endswith('.ax.txt');data=data.replace(b'\r\n',b'\n')
                assert hashlib.sha256(data).hexdigest()==o['body_or_rendered_artifact_sha256']
                if o.get('required_literal_clauses'):
                    from pypdf import PdfReader
                    def normalized(value):
                        return re.sub(r'\s+','',unicodedata.normalize('NFKC',re.sub(r'\[PDFPAGE\d+\]','',value)))
                    if o['raw_path'] not in literal_text_cache:
                        literal_text_cache[o['raw_path']]=normalized('\n'.join(p.extract_text() or '' for p in PdfReader(raw).pages))
                    assert all(normalized(q) in literal_text_cache[o['raw_path']] for q in o['required_literal_clauses'])
                for dep in o['parser_recipe']['dependencies']:
                    assert dep['hash_verified'] and dep['automated_provenance']
                    if dep.get('evidence_role')=='SUPPORTING_DEPENDENCY_NOT_STANDALONE_FIELD_SOURCE':
                        assert dep['literal_quote_match'] and dep['retrieved_at']
                        dp=D/dep['raw_path'];db=dp.read_bytes()
                        assert hashlib.sha256(db).hexdigest()==dep['body_sha256']
                        if dep['raw_path'] not in literal_text_cache:
                            dt='\n'.join(p.extract_text() or '' for p in PdfReader(dp).pages) if db.startswith(b'%PDF') else db.decode('utf-8-sig')
                            literal_text_cache[dep['raw_path']]=normalized(dt)
                        assert all(normalized(q) in literal_text_cache[dep['raw_path']] for q in dep['required_literal_clauses'])
                proof.update(o['exact_codes'])
            assert proof==formal
            assert e['normalized_field_contract']['source_independent']
            assert set(e['normalized_field_contract']['values_by_exact_code'])==formal
            formal_cells.update((code,e['field_group']) for code in formal)
    expected_cells={(r['share_code'],f) for r in final for f in fields}
    missing=expected_cells-formal_cells
    # Regression checks for the independently reviewed field-role errors.
    assert all((c,'DIRECT_SALES_ELIGIBILITY') in formal_cells for c in ('016532','016533','016534','016535','021838','000055','006479','006480','021778','270042'))
    assert all((c,'PURCHASE_STATUS') in formal_cells for c in ('017641','017642','017643','019305','019172','019173','019174','019175'))
    assert all((c,f) in missing for c in ('000055','006479','006480','021778','270042') for f in ('PURCHASE_STATUS','PURCHASE_LIMIT'))
    for o in observations:
        if o['semantic_validation']=='ACCEPTED_CURRENT_POSITIVE_CAP_PLUS_EXACT_DIRECT_AND_CURRENT_VERSION_CHECK':
            assert o['assessment']=='FORMAL_V1' and len(o['parser_recipe']['dependencies'])==7
            assert 'NO_NEW_HOLIDAY_CALENDAR_VALIDITY' in o['accepted_observation']['observed_value']['scope']
    blockers=rows(P+'-blockers.csv')
    assert {(r['share_code'],r['field_group']) for r in blockers}==missing
    assert len(blockers)==len(missing)
    complete={r['share_code'] for r in final if all((r['share_code'],f) in formal_cells for f in fields)}
    assert assessment['FORMAL_SOURCE_EXACT_SHARE_COVERAGE']==str(len(complete))+'/79'
    assert assessment['EXACT_FIELD_CELLS_COVERED']==len(formal_cells)
    assert assessment['MISSING_EXACT_FIELD_CELLS']==len(missing)
    roles=rows('SOURCE02-FORMAL-PRODUCTION-ROLE-MAP-20261018.csv')
    assert len(roles)==711
    index={e['source_entry_id']:e for e in registry}
    for r in roles:
        sid=r['PRIMARY_FORMAL_SOURCE']
        if sid:
            assert r['share_code'] in index[sid]['formal_exact_codes'] and r['field_group']==index[sid]['field_group']
        else:
            assert (r['share_code'],r['field_group']) in missing
    if missing:
        assert assessment['CURRENT_SOURCE_USE_ADMITTED_FOR_V1']=='NOT_PASS'
        assert assessment['WU014_IMPLEMENTED']=='NO'
        assert assessment['FRESH_FULL_BACKEND']=='NOT_RUN'
    assert all(assessment[k]=='NO' for k in ('SOURCE01_MODIFIED','WU016_STARTED','WU020_STARTED','SCHEDULER_ENABLED','CLEANUP_ENABLED','FINANCIAL_LOGIN_USED','SECURITY_GUARD_BYPASS_USED'))
    changed=subprocess.check_output(['git','diff',BASE,'--name-only'],cwd=ROOT,text=True).splitlines()
    assert not any(p.startswith(('backend/','.gpt-codex/','docs/architecture/','docs/implementation/','docs/changes/')) for p in changed)
    manifest=[json.loads(l) for l in (D/(P+'-request-manifest.jsonl')).read_text(encoding='utf-8').splitlines()]
    current=[r for r in manifest if r.get('network_request') is True]
    requests=[r for r in current if r['origin']=='CURRENT_NORMAL_HTTP_SINGLE_ATTEMPT']
    assert len({r['url'] for r in requests})==len(requests)==5
    assert all(r['retries']==0 and not r['financial_login'] and not r['security_guard_bypass'] and r['tls_verification'] for r in requests)
    # There is no global terms pass/fail inference: actual formal rows retain uncertainty.
    assert any(e['formal_exact_codes'] and e['terms_status']=='UNRESOLVED_GENERAL_TERMS' for e in registry)
    result=dict(result='PASS', frozen_business='23/79/29/48/2/0 UNCHANGED', exact_cells=len(formal_cells),
        exact_cells_required=711, exact_missing=len(missing), complete_exact_shares=len(complete),
        registry_entries=len(registry), field_groups=9, new_http_attempts=len(requests),
        current_browser_navigations=sum(r['origin']=='CURRENT_NORMAL_BROWSER_SINGLE_NAVIGATION' for r in current),
        runtime_changed=False, nav_in_source02_gate=False, general_terms_not_hard_block=True)
    (D/(P+'-verification.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(result))


if __name__=='__main__':
    main()
