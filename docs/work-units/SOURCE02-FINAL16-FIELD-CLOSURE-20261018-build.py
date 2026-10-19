"""Offline final16 delta only. Prior 313 formal entries / 695 cells are immutable."""
import csv
import hashlib
import io
import json
import re
import subprocess
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

D = Path(__file__).resolve().parent
ROOT = D.parent.parent
P = 'SOURCE02-FINAL16-FIELD-CLOSURE-20261018'
BASE = 'c13ccd3089ca6f7f126cbddc62466f69c47489ed'
REG = 'SOURCE02-FORMAL-FIELD-SOURCE-REGISTRY-20261018'
ROLE = 'SOURCE02-FORMAL-PRODUCTION-ROLE-MAP-20261018.csv'
FINAL = 'FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv'
E = D / 'evidence' / P
GF = ('000055','006479','006480','021778','270042')
HT = ('019524','019525','022664')
BY = ('019736','019737')
FIELDS = ('LEGAL_IDENTITY','TARGET_INDEX','TARGET_ETF_RELATION','SHARE_CLASS','CURRENCY',
          'MANAGER_IDENTITY','DIRECT_SALES_ELIGIBILITY','PURCHASE_STATUS','PURCHASE_LIMIT')
TARGETS = {(c,f) for c in GF for f in ('PURCHASE_STATUS','PURCHASE_LIMIT')} | {
    ('017030','DIRECT_SALES_ELIGIBILITY')} | {(c,'PURCHASE_LIMIT') for c in HT+BY}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(name):
    return subprocess.check_output(['git','show',BASE+':docs/work-units/'+name],cwd=ROOT)


def read(name):
    return json.loads((D/name).read_text(encoding='utf-8-sig'))


def write(name,value):
    (D/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')


def csvout(name,rows,keys=None):
    keys=keys or list(dict.fromkeys(k for r in rows for k in r)) or ['source_entry_id']
    with (D/name).open('w',encoding='utf-8',newline='') as stream:
        w=csv.DictWriter(stream,keys,lineterminator='\n');w.writeheader()
        for row in rows:
            w.writerow({k:json.dumps(row.get(k),ensure_ascii=False) if isinstance(row.get(k),(dict,list)) else row.get(k) for k in keys})


def frozen_value(row,field):
    keys = ('purchase_status','purchase_status_scope','eligibility','evidence_basis') if field=='PURCHASE_STATUS' else (
        'purchase_limit_status','purchase_limit_amount','purchase_limit_currency','purchase_limit_scope','limit_scope_status',
        'single_transaction_limit_rule','daily_cumulative_limit_rule') if field=='PURCHASE_LIMIT' else (
        'direct_sales_qualified','mainland_personal_eligible','manager_own_direct_eligible','direct_sales_provenance','direct_sales_decision_authority')
    return {k:row[k] for k in keys}


def main():
    final_bytes=blob(FINAL)
    assert (D/FINAL).read_bytes()==final_bytes
    final=list(csv.DictReader(io.StringIO(final_bytes.decode('utf-8-sig'))))
    members={r['share_code']:r for r in final}
    assert len(members)==79 and len({r['parent_code'] for r in final})==23
    assert Counter(r['eligibility'] for r in final)=={'CURRENTLY_AVAILABLE':29,'TEMPORARY_CURRENT_EXCLUSION':48,'INELIGIBLE':2}
    baseline=json.loads(blob(REG+'.json'))
    old_roles=list(csv.DictReader(io.StringIO(blob(ROLE).decode('utf-8-sig'))))
    old_formal={e['source_entry_id']:e for e in baseline if e['formal_status']=='FORMAL_V1'}
    old_cells={(c,e['field_group']) for e in baseline for c in e['formal_exact_codes']}
    assert len(old_formal)==313 and len(old_cells)==695 and len(TARGETS)==16
    assert {(c,f) for c in members for f in FIELDS}-old_cells==TARGETS
    pinned=[FINAL,REG+'.json',REG+'.csv',ROLE,
        'SOURCE-FIELD-FORMAL-ADMISSION-OWNER-POLICY-20261018.json',
        'SOURCE02-FORMAL-FIELD-ADMISSION-20261018-accuracy-review.json',
        'SOURCE02-CURRENT-USE-ADMISSION-20261018-url-bindings.json']
    joins=[]
    bindings=json.loads(blob('SOURCE02-CURRENT-USE-ADMISSION-20261018-url-bindings.json'))
    for code in ('006479','021778','270042'):
        url='https://www.gffunds.com.cn/funds/?fundcode='+code
        match=next(b for b in bindings if b['share_code']==code and b['url']==url)
        joins.append({k:match[k] for k in ('share_code','url','source_role','scope','evidence_ref')})
    write(P+'-baseline-bindings.json',dict(base_commit=BASE,baseline_formal_entries=313,baseline_cells=695,
        deterministic_product_locator_joins=joins,
        artifacts=[dict(path=n,sha256=sha(blob(n))) for n in pinned]))
    browsers=read('evidence/'+P+'/browser-observations.json')
    web=read('evidence/'+P+'/web-access-observations.json')
    http=[json.loads(l) for l in (D/(P+'-request-manifest.jsonl')).read_text(encoding='utf-8').splitlines()
          if json.loads(l)['request_id'].startswith('F16HTTP')]
    assert len(http)==len({r['url'] for r in http})==6
    assert len(browsers)==9 and len(web)==2
    proof=[]
    for code in GF:
        r=next(x for x in browsers if '/apistore/' in x['url'] and x['exact_codes']==[code])
        raw=(D/r['raw_path']).read_bytes();assert sha(raw)==r['artifact_sha256']
        ax=raw.decode('utf-8')
        matches=re.findall(r'^\s*\d+ text (\{"data":.*\})\s*$',ax,re.M)
        assert len(matches)==1
        payload=json.loads(matches[0]);assert payload['errorno']=='20000' and payload['totalrows']==1
        data=payload['data'];assert len(data)==1;item=data[0]
        assert parse_qs(urlsplit(r['url']).query)['fundcode']==[code]
        assert item['FUNDCODE']==code and item['INTERNALCODE']=='270042'
        assert item['FUNDSTATUS']=='暂停申购' and item['BUYOPEN']=='N'
        assert ('USD' if members[code]['currency']=='USD' else 'RMB')==item['MONEYTYPE']
        assert members[code]['purchase_status']=='TEMPORARILY_SUSPENDED'
        assert members[code]['purchase_limit_status']=='NOT_APPLICABLE_WHILE_FULLY_SUSPENDED'
        assert members[code]['purchase_limit_amount']=='', 'N/A_MUST_NOT_BECOME_ZERO'
        for field in ('PURCHASE_STATUS','PURCHASE_LIMIT'):
            proof.append(dict(share_code=code,field_group=field,official_url=r['url'],fetch_method='PUBLIC_DYNAMIC_RECIPE',
                raw_source_field={k:item[k] for k in ('FUNDCODE','FUNDNAME','MONEYTYPE','INTERNALCODE','FUNDSTATUS','BUYOPEN','FIXOPEN')},
                locator='JSON text node -> data[0]; FUNDCODE exact match; FUNDSTATUS=暂停申购; BUYOPEN=N corroboration; NAVDATE unused',
                normalized_value=frozen_value(members[code],field),business_effective_date=None,
                business_date_semantics='CURRENT_STATUS_AS_OBSERVED; API_DOES_NOT_PUBLISH_SUSPENSION_EFFECTIVE_DATE',
                frozen_business_effective_date=members[code]['effective_from'],source_payload_memtime=payload.get('memtime'),
                memtime_semantics='SOURCE_CACHE_TIMESTAMP_WITHOUT_DECLARED_TIMEZONE; NOT_EFFECTIVE_DATE_OR_RETRIEVED_AT',
                retrieved_at=r['retrieved_at'],body_sha256=None,captured_source_sha256=r['artifact_sha256'],
                hash_scope=r['hash_scope'],raw_path=r['raw_path'],request_id=r['request_id'],
                parser_recipe_id='F16-GF-EXACT-STATUS-AND-NA-1',parser_version='1.0.0',
                semantic_validation='EXPLICIT_ORDINARY_SUBSCRIPTION_SUSPENSION' if field=='PURCHASE_STATUS' else
                    'NOT_APPLICABLE_FROM_EXACT_FULL_SUSPENSION_PER_EXISTING_NORMALIZED_CONTRACT; NO_NUMERIC_ZERO',
                financial_login=False,security_guard_bypass=False,formal_status='FORMAL_V1',
                original_business_provenance='FROZEN_UNCHANGED; NEW_AUTOMATED_SOURCE_IS_ADDITIONAL_PROOF'))
    gt=next(r for r in browsers if 'e.gtfund.com' in r['url'])
    raw=(D/gt['raw_path']).read_bytes();assert sha(raw)==gt['artifact_sha256']
    ax=raw.decode('utf-8');assert re.search(r'heading 国泰标普500.*C人民币\(017030\)',ax)
    direct=ax.split('heading 直销机构',1)[1].split('heading 代销机构',1)[0]
    assert '国泰基金管理有限公司' in direct and '电子交易平台' in direct and '直销柜台' in direct
    proof.append(dict(share_code='017030',field_group='DIRECT_SALES_ELIGIBILITY',official_url=gt['url'],
        fetch_method='PUBLIC_DYNAMIC_RECIPE',raw_source_field=dict(exact_product_heading='国泰标普500ETF发起联接（QDII）C人民币(017030)',
            direct_institutions=['国泰基金管理有限公司电子交易平台','国泰基金管理有限公司直销柜台']),
        locator='Exact product heading017030 -> 销售机构 -> 直销机构 table, before 代销机构',
        normalized_value=frozen_value(members['017030'],'DIRECT_SALES_ELIGIBILITY'),business_effective_date=None,
        business_date_semantics='CURRENT_RENDERED_INSTITUTIONS_AS_OBSERVED; EFFECTIVE_DATE_NOT_PUBLISHED',
        retrieved_at=gt['retrieved_at'],body_sha256=None,captured_source_sha256=gt['artifact_sha256'],hash_scope=gt['hash_scope'],
        raw_path=gt['raw_path'],request_id=gt['request_id'],parser_recipe_id='F16-GT-EXACT-DIRECT-INSTITUTIONS-1',parser_version='1.0.0',
        semantic_validation='ACTUAL_DIRECT_INSTITUTION_NAMES_IN_EXACT_SHARE_PAGE; NO_SIBLING_OR_OWNER_IMAGE_PROMOTION',
        financial_login=False,security_guard_bypass=False,formal_status='FORMAL_V1',
        original_business_provenance='OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE / OWNER_EVIDENCE_ADMISSION PRESERVED'))
    assert {(x['share_code'],x['field_group']) for x in proof} <= TARGETS
    registry=json.loads(json.dumps(baseline));index={e['source_entry_id']:i for i,e in enumerate(registry)}
    delta=[]
    for i,p in enumerate(proof,1):
        oid='F16E'+str(i).zfill(3);p['evidence_id']=oid
        sid='S02F-'+sha(p['official_url'].encode())[:16].upper();eid=sid+'-'+p['field_group']
        host=urlsplit(p['official_url']).hostname
        owner=next(e['official_owner'] for e in baseline if e['host']==host)
        entry=dict(source_id=sid,source_entry_id=eid,official_owner=owner,host=host,field_group=p['field_group'],
            exact_scope_type='EXACT_SHARE_CODES',exact_codes_or_parent_scope=[p['share_code']],formal_exact_codes=[p['share_code']],
            fetch_method=[p['fetch_method']],locator_pattern=p['official_url'],parser_recipe_id=p['parser_recipe_id'],parser_version=p['parser_version'],
            normalized_field_contract=dict(contract='WU014.normalized.'+p['field_group']+'/1',source_independent=True,
                values_by_exact_code={p['share_code']:p['normalized_value']}),business_date_semantics=[p['business_date_semantics']],
            retrieved_at=[p['retrieved_at']],business_effective_date=p['business_effective_date'],
            current_fetch_result='NORMAL_BROWSER_EXACT_TARGET_FIELD_CAPTURED',semantic_validation=p['semantic_validation'],
            provenance_capability='OFFICIAL_URL/EXACT_CODE/RETRIEVED_AT/CAPTURE_HASH/PARSER/FROZEN_BUSINESS_DATE_SEPARATION',
            explicit_current_prohibition='NO',terms_status='INHERITED_POLICY_NO_GENERIC_TERMS_RE_REVIEW',formal_status='FORMAL_V1',
            observation_ids=[P+'-evidence.json#'+oid],receipt_refs=['evidence/'+P+'/browser-observations.json#'+p['request_id']],
            captured_source_sha256=p['captured_source_sha256'],hash_scope=p['hash_scope'])
        if eid in index:
            previous=registry[index[eid]]
            assert eid not in old_formal and not previous['formal_exact_codes']
            assert all((c,p['field_group']) in TARGETS for c in previous['exact_codes_or_parent_scope'])
            action='REVISE_PREVIOUSLY_NONFORMAL_TARGET_ENTRY';registry[index[eid]]=entry
        else:
            action='APPEND_EXACT_TARGET_ENTRY';registry.append(entry);index[eid]=len(registry)-1
        p['source_entry_id']=eid
        delta.append(dict(action=action,source_entry_id=eid,source_id=sid,share_code=p['share_code'],field_group=p['field_group'],
            official_url=p['official_url'],fetch_method=p['fetch_method'],formal_status='FORMAL_V1',
            evidence_ref=P+'-evidence.json#'+oid,normalized_value=p['normalized_value']))
    for eid,e in old_formal.items():assert registry[index[eid]]==e
    cells={(c,e['field_group']) for e in registry for c in e['formal_exact_codes']}
    assert old_cells <= cells and cells-old_cells=={(p['share_code'],p['field_group']) for p in proof}
    missing={(c,f) for c in members for f in FIELDS}-cells
    assert missing <= TARGETS
    roles=[];proof_cells={(x['share_code'],x['field_group']):x for x in proof}
    for old in old_roles:
        cell=(old['share_code'],old['field_group']);r=dict(old)
        if cell in proof_cells:
            p=proof_cells[cell];assert not old['PRIMARY_FORMAL_SOURCE']
            r['PRIMARY_FORMAL_SOURCE']=p['source_entry_id']
            r['historical_sources']=json.dumps([s for s in json.loads(old['historical_sources']) if s!=p['source_entry_id']],ensure_ascii=False)
        if cell in old_cells:assert r==old
        roles.append(r)
    # Keep the existing CSV schema so unrelated formal rows stay byte-stable;
    # extra capture metadata is in JSON and the per-field evidence table.
    columns=next(csv.reader(io.StringIO(blob(REG+'.csv').decode('utf-8-sig'))))
    write(REG+'.json',registry);csvout(REG+'.csv',registry,columns);csvout(ROLE,roles)
    write(P+'-evidence.json',proof);csvout(P+'-evidence.csv',proof);csvout(P+'-registry-delta.csv',delta)
    results=[]
    for code,field in sorted(TARGETS):
        p=proof_cells.get((code,field))
        if p:
            results.append(dict(share_code=code,field_group=field,official_url=p['official_url'],formal_status='FORMAL_V1',
                technical_result='NORMAL_BROWSER_ACTUAL_FIELD_CAPTURE_SUCCESS',exact_missing_reason='',evidence_id=p['evidence_id']))
        else:
            h=next(r for r in http if ('huatai-pb.com' if code in HT else 'byfunds.com') in r['url'])
            results.append(dict(share_code=code,field_group=field,official_url=h['url'],formal_status='TECHNICALLY_NOT_FETCHABLE',
                technical_result=('HTTP_NO_RESPONSE_'+h.get('error_type','UNKNOWN') if h['status'] is None else 'HTTP_'+str(h['status']))+
                    '; NORMAL_BROWSER_PDF_AX_ROOT_ONLY; WEB_TOOL_URL_NOT_ACCESSIBLE',
                exact_missing_reason='NO_AUTOMATIC_OFFICIAL_PDF_BODY_OR_TARGET_CODE_AMOUNT_SCOPE_TEXT; ACCEPTED_OWNER_PDF_NOT_PROMOTED; PARTIAL_SCOPE_IS_NOT_THE_BLOCKER',evidence_id=''))
    csvout(P+'-results.csv',results)
    blockers=[{k:r[k] for k in ('share_code','field_group','official_url','technical_result','exact_missing_reason')} for r in results if r['formal_status']!='FORMAL_V1']
    csvout(P+'-blockers.csv',blockers)
    coverage=dict(required_field_groups=9,field_groups_covered=sum(any(f==x[1] for x in cells) for f in FIELDS),
        field_cells_covered=len(cells),field_cells_required=711,complete_exact_shares=sum(all((c,f) in cells for f in FIELDS) for c in members),
        exact_shares_required=79,target_cells=16,formalized_target_cells=len(proof),remaining_target_cells=len(missing),
        missing_cells=[dict(share_code=c,field_group=f) for c,f in sorted(missing)],
        baseline_695_cells_unchanged=True,baseline_313_formal_entries_unchanged=True,
        formal_v1_source_entries=sum(e['formal_status']=='FORMAL_V1' for e in registry),registry_entries=len(registry),
        no_new_business_adjudication=True,business_input_sha256=sha(final_bytes))
    write(P+'-coverage.json',coverage)
    with (D/(P+'-request-manifest.jsonl')).open('w',encoding='utf-8',newline='\n') as stream:
        for r in [dict(r,origin='CURRENT_NORMAL_HTTP_SINGLE_ATTEMPT') for r in http]+[
            dict(r,origin='CURRENT_NORMAL_BROWSER_SINGLE_NAVIGATION') for r in browsers]+[
            dict(r,origin='CURRENT_NORMAL_WEB_OPEN_TOOL_SINGLE_ATTEMPT') for r in web]:
            stream.write(json.dumps(r,ensure_ascii=False)+'\n')
    counts={name:dict(TARGET_CELLS=len(ts),FORMALIZED=len(ts & set(proof_cells)),REMAINING=len(ts-set(proof_cells)))
        for name,ts in [('GUANGFA',{x for x in TARGETS if x[0] in GF}),('GUOTAI',{('017030','DIRECT_SALES_ELIGIBILITY')}),
                        ('HUATAI_PB',{(c,'PURCHASE_LIMIT') for c in HT}),('BAOYING',{(c,'PURCHASE_LIMIT') for c in BY})]}
    summary=dict(RESULT='WU014_BLOCKED_BY_FINAL16_FIELD_SOURCE_COVERAGE',SOURCE02_FINAL16=dict(TARGET_FIELD_CELLS=16,**counts),
        FORMAL_V1_SOURCE_ENTRIES=coverage['formal_v1_source_entries'],REQUIRED_FIELD_GROUPS='9/9',
        FIELD_CELL_COVERAGE=str(len(cells))+'/711',EXACT_SHARE_FIELD_COVERAGE=str(coverage['complete_exact_shares'])+'/79',
        CURRENT_SOURCE_USE_ADMITTED_FOR_V1='NOT_PASS',SOURCE02_STATUS='NOT_PASS',SOURCE_REVIEW='PENDING',SOURCE_BLOCKERS=blockers,
        WU014=dict(IMPLEMENTED='NO',TARGET_PARENT_COUNT=23,EXACT_SHARE_ROWS=79,AVAILABLE=29,TEMPORARY=48,INELIGIBLE=2,UNRESOLVED=0,
            SNAPSHOT_VERSION=None,MANIFEST_HASH=None,PARTIAL_REPLACEMENT_PROTECTION='NOT_RUN',HISTORY_IMMUTABILITY='NOT_RUN',
            OWNER_ADJUDICATION_PROVENANCE='PRESERVED_IN_FROZEN_INPUT; RUNTIME_TEST_NOT_RUN',TARGETED_TESTS='ASSESSMENT_VERIFIER_PENDING; RUNTIME_NOT_RUN',
            FRESH_CODE_REVIEW='NOT_RUN',FRESH_FULL_BACKEND='NOT_RUN',FULL_BACKEND_TEST_COUNT=None),
        NAV_OWNER_SCOPE=dict(TOTAL_AVAILABLE=29,NAV_REQUIRED_CNY=23,NAV_NOT_REQUIRED_USD=6,NAV_REQUIRED_GAPS=0),
        SOURCE01_MODIFIED='NO',WU016_STARTED='NO',WU020_STARTED='NO',SCHEDULER_ENABLED='NO',CLEANUP_ENABLED='NO',
        THIRD_PARTY_BUSINESS_SOURCES_USED=0,FINANCIAL_LOGIN_USED='NO',SECURITY_GUARD_BYPASS_USED='NO',
        BRANCH='wu014-final16-field-source-closure-20261018',COMMIT='RETURNED_AS_FINAL_GIT_HEAD',PUSH='NOT_PERFORMED',MERGE='NOT_PERFORMED',
        NEXT_ACTION='RETURN_TO_OWNER_WITH_ONLY_THE_REMAINING_EXACT_FIELD_CELLS')
    write(P+'.json',summary)
    print(json.dumps(coverage))


if __name__=='__main__':
    main()
