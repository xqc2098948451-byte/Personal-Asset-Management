"""Build immutable pre-manager lineage and re-run existing raw legal controls, offline."""
from pathlib import Path
import collections, csv, hashlib, importlib.util, io, json, subprocess

ROOT=Path(__file__).resolve().parents[2]
DOCS=ROOT/'docs/work-units'
PREFIX='FUND-MANAGER-SITE-CLOSURE-20261017'
EID_SHA='28e6e40d740eb5aade77d880af5e51a7ab3533b4'
MAIN_SHA='a949d88ca81d8994a033aa795a80c85876ac7181'

def read(name):
    raw=subprocess.check_output(['git','show',EID_SHA+':docs/work-units/'+name],cwd=ROOT)
    return list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))) if name.endswith('.csv') else json.loads(raw)

def main():
    spec=importlib.util.spec_from_file_location('frozen_eid',DOCS/'FUND-EID-FINAL-PASS-20261016-eid-final-pass.py')
    eid=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(eid)
    dataset=eid.Dataset()
    control_rows,control_evidence,control_stats=eid.controls(dataset)
    assert control_stats['known39']['false_non_target']==control_stats['known159']['false_targets']==0
    fixed=read('FUND-TARGET-CLOSURE-20261016-fixed-coverage.csv')
    assert len(fixed)==len({r['primary_code'] for r in fixed})==14170
    master={r['primary_code']:r for r in read('FUND-FINAL-RECONCILIATION-20261016-master.csv')}
    master_hash=hashlib.sha256(subprocess.check_output(['git','show',EID_SHA+':docs/work-units/FUND-FINAL-RECONCILIATION-20261016-master.csv'],cwd=ROOT)).hexdigest()
    eid_rows={r['primary_code']:r for r in read('FUND-EID-FINAL-PASS-20261016-results.csv')}
    legal={r['primary_code']:r for r in read('FUND-TARGET-CLOSURE-20261016-legal-classifications.json')['rows']}
    cases={r['primary_code']:r for r in read('FUND-CANDIDATE264-20261016-cases.json')['rows'] if r['decision']=='NON_TARGET_PROVEN'}
    controls={r['primary_code']:r for r in control_rows}
    rows=[]
    for f in fixed:
        code=f['primary_code']
        r=dict(primary_code=code,legal_name_at_cutoff=f['snapshot_name'],final_index_identity='',final_business_status='',
            is_sp500=False,is_nasdaq100=False,channel_status='NOT_REQUIRED_FOR_NON_TARGET',is_otc_target=False,
            target_etf_code='',decision_source_stage='',evidence_source='',evidence_url='',evidence_effective_date='',
            evidence_hash='',evidence_hash_role='',final_unresolved_reason='',evidence_artifact_ref='',
            name_evidence_scope='INHERITED_OFFICIAL_NAME_SPELLING_INCLUDING_OFFICIAL_SHORT_NAMES')
        if code in dataset.known39:
            expected=dataset.known39[code]
            parsed,url,receipt=dataset.legal(code)
            assert parsed['identity_valid'] and parsed['period_valid']
            channel=parsed['channel']
            assert channel in ('PROVEN_EXCHANGE_ONLY','PROVEN_DUAL_CHANNEL','PROVEN_OTC_ACCESSIBLE')
            index=expected['index']
            otc=channel!='PROVEN_EXCHANGE_ONLY'
            r.update(legal_name_at_cutoff=parsed['name'],final_index_identity=index,
                final_business_status=('TARGET_SP500_OTC' if index=='SP500' else 'TARGET_NASDAQ100_OTC') if otc else 'TARGET_INDEX_BUT_NOT_OTC',
                is_sp500=index=='SP500',is_nasdaq100=index=='NASDAQ100',channel_status=channel,is_otc_target=otc,
                target_etf_code=parsed['target_etf_code'],decision_source_stage='KNOWN39_REVALIDATED_EID_LEGAL',
                evidence_source='EXACT_CODE_2026_INTERIM_LEGAL_BODY_AND_ACCEPTED_TARGET_RELATION_GRAPH',
                evidence_url=url,evidence_effective_date=parsed['contract_date'],evidence_hash=receipt['sha256'],
                evidence_hash_role='RAW_OFFICIAL_DOCUMENT',name_evidence_scope='EXACT_CODE_CUTOFF_REPORT_FULL_LEGAL_NAME',
                evidence_artifact_ref=EID_SHA+':docs/work-units/FUND-EID-FINAL-PASS-20261016-controls.csv#code='+code)
        elif code in cases or (code in legal and legal[code]['classification']=='NON_TARGET_PROVEN'):
            item=cases.get(code,legal.get(code))
            name=item.get('legal_name_at_cutoff') or item.get('observed_report_legal_name') or f['snapshot_name']
            r.update(legal_name_at_cutoff=name,final_business_status='NON_TARGET_PROVEN',decision_source_stage='KNOWN159_ACCEPTED_OFFICIAL_LEGAL',
                evidence_source='INHERITED_REVIEWED_OWN_OFFICIAL_LEGAL_EVIDENCE',evidence_url=item['source_url'],
                evidence_hash=item['raw']['sha256'],evidence_hash_role='RAW_OFFICIAL_DOCUMENT',
                evidence_effective_date='2026-06-30',evidence_artifact_ref=EID_SHA+':docs/work-units/'+('FUND-CANDIDATE264-20261016-cases.json' if code in cases else 'FUND-TARGET-CLOSURE-20261016-legal-classifications.json')+'#code='+code)
        elif code in eid_rows:
            item=eid_rows[code]
            if item['final_eid_status']=='EID_NON_TARGET_PROVEN':
                r.update(legal_name_at_cutoff=item['official_name'],final_index_identity=item['resolved_index_identity'],
                    final_business_status='NON_TARGET_PROVEN',channel_status=item['channel_status'],
                    target_etf_code=item['target_etf_code'],decision_source_stage='EID_FINAL_PASS',
                    evidence_source=item['evidence_type'],evidence_url=item['evidence_url'],
                    evidence_effective_date=item['evidence_period'],evidence_hash=item['evidence_hash'],evidence_hash_role='RAW_OFFICIAL_DOCUMENT',
                    evidence_artifact_ref=EID_SHA+':docs/work-units/FUND-EID-FINAL-PASS-20261016-results.csv#code='+code,
                    name_evidence_scope='INHERITED_EID_FINAL_PASS_EFFECTIVE_IDENTITY')
            else:
                r.update(final_business_status='PENDING_MANAGER_REVIEW',decision_source_stage='MANAGER_SITE_HANDOFF')
        else:
            m=master[code]
            assert m['terminal_exclusion']=='TRUE'
            r.update(legal_name_at_cutoff=m['official_name_at_cutoff'],final_business_status='NON_TARGET_PROVEN',
                decision_source_stage='ACCEPTED_RECONCILIATION_'+m['terminal_exclusion_stage'],
                evidence_source='IMMUTABLE_ACCEPTED_POSITIVE_EXCLUSION_LINEAGE: '+m['terminal_exclusion_reason'],
                evidence_hash=master_hash,
                evidence_hash_role='ACCEPTED_RECONCILIATION_ARTIFACT_NOT_RAW_DOCUMENT',
                evidence_artifact_ref=EID_SHA+':docs/work-units/FUND-FINAL-RECONCILIATION-20261016-master.csv#code='+code)
        rows.append(r)
    count=collections.Counter(r['final_business_status'] for r in rows)
    assert count['PENDING_MANAGER_REVIEW']==283 and count['NON_TARGET_PROVEN']==13848
    assert sum(r['is_sp500'] for r in rows)==10 and sum(r['is_nasdaq100'] for r in rows)==29
    result=dict(role='INTERNAL_PRE_MANAGER_BASELINE_NOT_FINAL_UNIVERSE',source_main_sha=MAIN_SHA,eid_pass_sha=EID_SHA,
        counts=dict(count),all_channel_index_counts=dict(SP500=10,NASDAQ100=29),
        otc_index_counts={index:sum(r['is_otc_target'] and r['final_index_identity']==index for r in rows) for index in ('SP500','NASDAQ100')},
        control_stats=control_stats,control_rows=control_rows,rows=rows)
    out=Path(r'D:\Asset Manage\fund-manager-site-closure-evidence-20261017')/'baseline.json'
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    summary={k:v for k,v in result.items() if k!='rows'}
    summary['baseline_binding']=dict(path=str(out),sha256=hashlib.sha256(out.read_bytes()).hexdigest())
    (DOCS/(PREFIX+'-baseline-summary.json')).write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','control_rows')},ensure_ascii=False))

if __name__=='__main__':main()
