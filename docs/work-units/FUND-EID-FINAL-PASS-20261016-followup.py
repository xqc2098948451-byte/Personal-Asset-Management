"""Research-only serial low-cost detail / necessary legal-body phase."""
from pathlib import Path
from urllib.parse import urljoin,urlsplit
from datetime import datetime,timezone
import argparse,hashlib,json,os,time,types
import collect

ROOT=Path(__file__).parent
SPEC=collect.WORK/'docs/work-units/FUND-EID-FINAL-PASS-20261016-eid-final-pass.py'
logic=None
LOADED_DRIVER_SHA256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

def get_report(dataset,code,meta):
    assert sum(r['event']=='REQUEST_STARTED' and r['query_kind'] in ('view','body') for r in collect.read(collect.LOG))<3508,'BODY_SCOPE_REASSESSMENT_REQUIRED'
    view=collect.obtain(code,'view',meta['instance_view_reference'],{'uploadInfoId':str(meta['uploadInfoId']),'fundId':str(meta['fundId']),'report_period':'2026-06-30'})
    r=view['receipt']
    if view['outcome']=='REDIRECT_OBSERVED':
        url=urljoin(r['source_url'],r['location']);p=urlsplit(url)
        assert p.hostname=='eid.csrc.gov.cn' and p.scheme in ('http','https') and not p.username and not p.password
        assert p.path.startswith('/xbrl/REPORT/HTML/'),'UNEXPECTED_BODY_ROUTE_REASSESSMENT_REQUIRED'
        collect.obtain(code,'body',url,{'uploadInfoId':str(meta['uploadInfoId']),'fundId':str(meta['fundId']),'observed_redirect_attempt_id':r['attempt_id'],'report_period':'2026-06-30'})
    elif view['outcome']=='SUCCESS' and r['HTTP_status']==200 and b'tabItem1_fundIntro' in Path(r['raw_path']).read_bytes():
        collect.append(collect.STATE,dict(view,query_kind='body',alias_of_view=True))
    dataset.refresh()

def resolve(dataset,code,depth=0):
    assert depth<=2,'RECURSION_SCOPE_REASSESSMENT_REQUIRED'
    if (code,'fund') not in dataset.queries:
        collect.obtain(code,'fund');dataset.refresh()
    answer=dataset.decision(code)
    if answer['final_eid_status']!=logic.INSUFF or answer['decision_reason']=='LEGAL_NAME_CONFLICT' or answer['decision_reason']=='CUTOFF_CONFLICT' and answer.get('cutoff_conflict_reviewed'):return answer
    fund=dataset.queries[(code,'fund')]
    metas=dataset.metadata.get(code,[])
    if not fund['rows'] and not metas:
        collect.obtain(code,'reports');dataset.refresh()
        return dataset.decision(code)
    if len(fund['rows'])==1 and (code,'detail') not in dataset.queries:
        collect.obtain(code,'detail');dataset.refresh();answer=dataset.decision(code)
        if answer['final_eid_status']!=logic.INSUFF or answer['decision_reason']=='LEGAL_NAME_CONFLICT' or answer['decision_reason']=='CUTOFF_CONFLICT' and answer.get('cutoff_conflict_reviewed'):return answer
    if not metas:
        interim=collect.obtain(code,'interim');dataset.refresh()
        if interim['outcome']=='SUCCESS' and interim['rows']:
            metas=[]
            for r in interim['rows']:
                m={k:str(v) for k,v in r.items()}
                m['instance_view_reference']='http://eid.csrc.gov.cn/fund/disclose/instance_html_view.do?instanceid='+m['uploadInfoId'];metas.append(m)
            collect.append(ROOT/'additional-metadata.jsonl',{'primary_code':code,'metadata':metas,'receipt_attempt_ids':interim['attempt_ids']})
            dataset.metadata[code]=metas
        else:
            collect.obtain(code,'reports');dataset.refresh()
            return dataset.decision(code)
    if (code,'body') not in dataset.queries and code not in dataset.inherited:
        get_report(dataset,code,metas[0])
    answer=dataset.decision(code)
    if answer['final_eid_status']==logic.INSUFF:
        legal,_,_=dataset.legal(code)
        target=legal.get('target_etf_code','') if legal else ''
        if target.isascii() and target.isdigit() and len(target)==6 and target!=code:
            collect.append(ROOT/'control-events.jsonl',dict(event='EXACT_TARGET_ETF_RECURSION',primary_code=code,target_etf_code=target,relationship='OWN_LABELLED_TARGET_FUND_IDENTITY_BLOCK',relationship_sha256=legal['sha256'],depth=depth+1,recorded_at=collect.now()))
            target_answer=resolve(dataset,target,depth+1)
            collect.append(ROOT/'recursive-results.jsonl',dict(primary_code=code,target_etf_code=target,target_decision=target_answer,relationship_evidence_hash=legal['sha256'],relationship='OWN_LABELLED_TARGET_FUND_BLOCK_NOT_HOLDING',checkpoint_at=collect.now()))
            answer=dataset.decision(code)
    return answer

def main():
    global logic
    cli=argparse.ArgumentParser();cli.add_argument('--wait-for-registry',action='store_true');cli.add_argument('--limit',type=int,default=9999);cli.add_argument('--codes');args=cli.parse_args()
    if args.wait_for_registry:
        while collect.LOCK.exists():time.sleep(5)
    code=SPEC.read_bytes();code_hash=hashlib.sha256(code).hexdigest()
    versions=ROOT/'worker-versions';versions.mkdir(exist_ok=True)
    version_path=versions/('adjudicator-'+code_hash+'.py')
    if not version_path.exists():version_path.write_bytes(code)
    logic=types.ModuleType('offline_eid_adjudicator');logic.__file__=str(SPEC)
    exec(compile(code,str(SPEC),'exec'),logic.__dict__)
    dataset=logic.Dataset()
    if not args.codes:assert all((c,'fund') in dataset.queries for c in dataset.bycode),'REGISTRY_PHASE_NOT_COMPLETE_REASSESS_BEFORE_FOLLOWUP'
    assert not any(r.get('source_stop') for r in collect.read(collect.LOG)),'SOURCE_STOP'
    fd=os.open(collect.LOCK,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    os.write(fd,json.dumps({'pid':os.getpid(),'started_at':collect.now(),'owner':'root','kind':'followup'}).encode());os.close(fd)
    try:
        collect.append(ROOT/'control-events.jsonl',dict(event='PHASE_SCOPE_REASSESSMENT',phase='DETAIL_AND_NECESSARY_BODY',input_count=1715,known39_count=39,
            request_bound=14000,body_request_bound=3508,maximum_legal_reports_per_code=1,throttle='END_TO_START_5.1_SECONDS',single_requester='root',recorded_at=collect.now(),
            loaded_collector_sha256=collect.LOADED_SCRIPT_SHA256,loaded_driver_sha256=LOADED_DRIVER_SHA256,loaded_adjudicator_sha256=code_hash,adjudicator_snapshot=str(version_path)))
        if not args.codes:
            for c in dataset.known39:collect.obtain(c,'fund')
        dataset.refresh()
        order={k:i for i,k in enumerate('BCDFEG')}
        codes=args.codes.split(',') if args.codes else sorted(dataset.bycode,key=lambda c:(order[dataset.bycode[c]['final_route'][0]],c))
        assert set(codes)<=set(dataset.bycode)|set(dataset.known39)
        consecutive_failures=0
        for i,c in enumerate(codes[:args.limit],1):
            if (ROOT/'pause-requested').exists():print('CONTROLLED_PAUSE_BETWEEN_CODES',flush=True);break
            answer=resolve(dataset,c)
            collect.append(ROOT/'decisions-checkpoints.jsonl',answer)
            print(json.dumps({'phase':'FOLLOWUP','processed':i,'primary_code':c,'status':answer['final_eid_status'],'reason':answer['decision_reason']},ensure_ascii=False),flush=True)
            consecutive_failures=consecutive_failures+1 if answer['final_eid_status']==logic.TECH else 0
            if consecutive_failures>=3:raise RuntimeError('THREE_CONSECUTIVE_TECHNICAL_FAILURES_REASSESS_SOURCE')
    finally:collect.LOCK.unlink()

if __name__=='__main__':main()
