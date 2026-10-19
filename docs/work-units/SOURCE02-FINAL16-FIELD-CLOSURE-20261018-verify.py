"""Independent offline regression and evidence checks for the final16 delta."""
import csv
import hashlib
import io
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import parse_qs,urlsplit

D=Path(__file__).resolve().parent
ROOT=D.parent.parent
P='SOURCE02-FINAL16-FIELD-CLOSURE-20261018'
BASE='c13ccd3089ca6f7f126cbddc62466f69c47489ed'
REG='SOURCE02-FORMAL-FIELD-SOURCE-REGISTRY-20261018'
ROLE='SOURCE02-FORMAL-PRODUCTION-ROLE-MAP-20261018.csv'


def load(n):
    return json.loads((D/n).read_text(encoding='utf-8-sig'))


def prior(n):
    return subprocess.check_output(['git','show',BASE+':docs/work-units/'+n],cwd=ROOT)


def rows(data):
    return list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))


def main():
    baseline=json.loads(prior(REG+'.json'));current=load(REG+'.json');idx={e['source_entry_id']:e for e in current}
    old={(c,e['field_group']) for e in baseline for c in e['formal_exact_codes']}
    new={(c,e['field_group']) for e in current for c in e['formal_exact_codes']}
    assert len(old)==695 and len(idx)==len(current)
    protected=[e for e in baseline if e['formal_status']=='FORMAL_V1'];assert len(protected)==313
    for e in protected:assert idx[e['source_entry_id']]==e,'BASELINE_FORMAL_ENTRY_CHANGED'
    assert old <= new
    targets={(r['share_code'],r['field_group']) for r in rows(prior('SOURCE02-FORMAL-FIELD-ADMISSION-20261018-blockers.csv'))}
    assert len(targets)==16 and new-old <= targets
    before_roles=rows(prior(ROLE));after_roles=rows((D/ROLE).read_bytes());assert len(after_roles)==711
    for a,b in zip(before_roles,after_roles):
        assert (a['share_code'],a['field_group'])==(b['share_code'],b['field_group'])
        if (a['share_code'],a['field_group']) in old:assert a==b,'BASELINE_695_ROLE_CHANGED'
        if b['PRIMARY_FORMAL_SOURCE']:
            e=idx[b['PRIMARY_FORMAL_SOURCE']];assert b['share_code'] in e['formal_exact_codes'] and b['field_group']==e['field_group']
    final_name='FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv'
    assert (D/final_name).read_bytes()==prior(final_name)
    final=rows(prior(final_name));members={r['share_code']:r for r in final}
    proof=load(P+'-evidence.json');assert len(proof)==len(new-old)==11
    assert {(e['share_code'],e['field_group']) for e in proof}==new-old
    browser=load('evidence/'+P+'/browser-observations.json');br={r['request_id']:r for r in browser}
    gf_codes=set()
    for e in proof:
        code=e['share_code'];r=br[e['request_id']];raw=(D/e['raw_path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==e['captured_source_sha256']==r['artifact_sha256']
        assert e['body_sha256'] is None and 'NOT_HTTP_WIRE_BODY' in e['hash_scope']
        assert e['retrieved_at']==r['retrieved_at'] and e['business_effective_date'] is None
        assert not e['financial_login'] and not e['security_guard_bypass']
        assert e['formal_status']=='FORMAL_V1' and (code,e['field_group']) in targets
        ax=raw.decode('utf-8')
        if 'gffunds' in e['official_url']:
            gf_codes.add(code);j=json.loads(re.search(r'^\s*\d+ text (\{"data":.*\})\s*$',ax,re.M)[1]);v=j['data'][0]
            assert j['errorno']=='20000' and j['totalrows']==len(j['data'])==1
            assert parse_qs(urlsplit(e['official_url']).query)['fundcode']==[code]==[v['FUNDCODE']]
            assert v['FUNDSTATUS']=='暂停申购' and v['BUYOPEN']=='N'
            assert e['raw_source_field']['FUNDSTATUS']==v['FUNDSTATUS']
            assert v['MONEYTYPE']==('USD' if members[code]['currency']=='USD' else 'RMB')
            if e['field_group']=='PURCHASE_LIMIT':
                n=e['normalized_value'];assert n['purchase_limit_status']=='NOT_APPLICABLE_WHILE_FULLY_SUSPENDED'
                assert n['purchase_limit_amount']=='' and n['purchase_limit_currency']==members[code]['currency']
                assert 'NO_NUMERIC_ZERO' in e['semantic_validation']
            else:assert e['normalized_value']['purchase_status']==members[code]['purchase_status']=='TEMPORARILY_SUSPENDED'
        else:
            assert code=='017030' and e['field_group']=='DIRECT_SALES_ELIGIBILITY'
            assert re.search(r'heading 国泰标普500.*C人民币\(017030\)',ax)
            table=ax.split('heading 直销机构',1)[1].split('heading 代销机构',1)[0]
            assert all(t in table for t in ('国泰基金管理有限公司','电子交易平台','直销柜台'))
            assert e['normalized_value']['direct_sales_provenance']==members[code]['direct_sales_provenance']=='OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE'
            assert e['normalized_value']['direct_sales_decision_authority']=='OWNER_EVIDENCE_ADMISSION'
    assert gf_codes=={'000055','006479','006480','021778','270042'}
    missing={(r['share_code'],f) for r in final for f in {x[1] for x in old}}-new
    results=rows((D/(P+'-results.csv')).read_bytes());assert len(results)==16
    assert {(r['share_code'],r['field_group']) for r in results if r['formal_status']!='FORMAL_V1'}==missing
    assert missing=={(c,'PURCHASE_LIMIT') for c in ('019524','019525','022664','019736','019737')}
    coverage=load(P+'-coverage.json');assert coverage['field_cells_covered']==len(new)==706
    complete=sum(all((c,f) in new for f in {x[1] for x in old}) for c in members)
    assert coverage['complete_exact_shares']==complete==74
    assert coverage['formal_v1_source_entries']==sum(e['formal_status']=='FORMAL_V1' for e in current)==324
    manifest=[json.loads(l) for l in (D/(P+'-request-manifest.jsonl')).read_text(encoding='utf-8').splitlines()]
    http=[r for r in manifest if r['origin']=='CURRENT_NORMAL_HTTP_SINGLE_ATTEMPT'];assert len(http)==6
    assert len({r['url'] for r in http})==6
    for r in http:
        assert r['retries']==0 and r['redirects_followed']==0 and r['tls_verification']
        assert not r['financial_login'] and not r['cookies_reused'] and not r['security_guard_bypass']
        if r.get('raw_path'):assert hashlib.sha256((D/r['raw_path']).read_bytes()).hexdigest()==r['body_sha256']
    assert sum(r['origin']=='CURRENT_NORMAL_BROWSER_SINGLE_NAVIGATION' for r in manifest)==9
    assert sum(r['origin']=='CURRENT_NORMAL_WEB_OPEN_TOOL_SINGLE_ATTEMPT' for r in manifest)==2
    for r in browser:
        if r.get('raw_path'):assert hashlib.sha256((D/r['raw_path']).read_bytes()).hexdigest()==r['artifact_sha256']
    summary=load(P+'.json');assert summary['SOURCE02_STATUS']=='NOT_PASS' and summary['WU014']['IMPLEMENTED']=='NO'
    assert summary['WU014']['FRESH_FULL_BACKEND']==summary['WU014']['FRESH_CODE_REVIEW']=='NOT_RUN'
    assert summary['NAV_OWNER_SCOPE']==dict(TOTAL_AVAILABLE=29,NAV_REQUIRED_CNY=23,NAV_NOT_REQUIRED_USD=6,NAV_REQUIRED_GAPS=0)
    changed=subprocess.check_output(['git','diff',BASE,'--name-only'],cwd=ROOT,text=True).splitlines()
    assert not any(x.startswith(('backend/','.gpt-codex/','docs/architecture/','docs/implementation/','docs/changes/')) for x in changed)
    for a in load(P+'-baseline-bindings.json')['artifacts']:
        assert hashlib.sha256(prior(a['path'])).hexdigest()==a['sha256']
    result=dict(result='PASS',field_cells=706,required_cells=711,complete_exact_shares=74,required_exact_shares=79,
        target_formalized=11,target_remaining=5,baseline_formal_entries_preserved=313,baseline_cells_preserved=695,
        new_normal_browser_evidence_not_owner_images=True,hash_scope_not_fabricated_http_body=True,
        frozen_business_hash=coverage['business_input_sha256'],runtime_not_run=True,http_attempts=6,browser_navigations=9,web_open_attempts=2)
    (D/(P+'-verification.json')).write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(result))


if __name__=='__main__':main()
