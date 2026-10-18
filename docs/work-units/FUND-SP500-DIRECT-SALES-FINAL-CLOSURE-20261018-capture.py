"""Research wrapper reusing the reviewed normal-stack collector without production edits."""
import collections,csv,importlib.util,json,pathlib,sys
D=pathlib.Path(__file__).resolve().parent
A='FUND-SP500-DIRECT-SALES-FINAL-CLOSURE-20261018'
B='FUND-NASDAQ100-RESIDUAL-REVIEW-20261018'
OLD='FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018'
SOURCE='0d0f0c7a8a05c87adf388e3a8152510115df6dbf'
BASE='FUND-CURRENT-DIRECT-SALES-ACCESS-RECOVERY-20261018-results.csv'
def rows(n):return list(csv.DictReader((D/n).open(encoding='utf-8-sig',newline='')))
def write(n,x):(D/n).write_bytes((json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
def collector(stage):
    s=importlib.util.spec_from_file_location('reviewed_collector',D/(OLD+'-capture.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m.P=A if stage=='A' else B;return m
def init_a():
    r=rows(BASE);assert len(r)==len({x['share_code'] for x in r})==79
    codes={x['share_code'] for x in r if x['target_index']=='SP500' and x['eligibility']=='UNRESOLVED'};assert codes=={'007721','007722','022523'}
    prior=rows(OLD+'-hosts.csv');hosts=['cdn-thweb.tianhongjijin.com.cn','www.thfund.com.cn']
    mappings=[dict(host=h,manager_names=['天弘基金管理有限公司'],share_codes=sorted(codes),historical_resolution=json.loads(next(x for x in prior if x['host']==h)['resolved_ipv4']),historical_artifact=OLD+'-hosts.csv',scope='SP500_PHASE_A_ONLY') for h in hosts]
    write(A+'-baseline.json',dict(source_sha=SOURCE,source_results=BASE,source_counts=dict(collections.Counter(x['eligibility'] for x in r)),source_sp500_counts=dict(collections.Counter(x['eligibility'] for x in r if x['target_index']=='SP500')),source_nasdaq100_counts=dict(collections.Counter(x['eligibility'] for x in r if x['target_index']=='NASDAQ100')),target_codes=sorted(codes),target_official_hosts=hosts,host_mappings=mappings,count_reconciliation='16 is total UNRESOLVED across both indices: SP500=3 plus NASDAQ100=13. It is not 16 NASDAQ100 exact shares.'))
    urls=['https://cdn-thweb.tianhongjijin.com.cn/fundnotice/03dce16e9e068e8edd1a5aa6a127b3de.pdf','https://cdn-thweb.tianhongjijin.com.cn/fundnotice/dfca051dd3c690d265ddd3380bc5be5b.pdf']
    write(A+'-queue-owner-notices.json',[dict(manager='天弘基金管理有限公司',share_codes=sorted(codes),url=u,purpose='OWNER_SUPPLIED_OFFICIAL_ORIGINAL_NOTICE_EXACT_CLASS_AND_CURRENT_LIMIT',slot='OWNER_NOTICE_ORIGINAL') for u in urls])
    print(json.dumps(json.loads((D/(A+'-baseline.json')).read_text('utf-8')),ensure_ascii=False,indent=2))
def run():
    operation=sys.argv[1];stage=sys.argv[2]
    assert stage in ['A','B']
    if stage=='B':assert json.loads((D/(A+'-accuracy-review.json')).read_text('utf-8'))['verdict']=='PASS','PHASE_A_REVIEW_GATE_NOT_PASSED'
    m=collector(stage)
    if operation=='dns':m.phase_a()
    elif operation=='fetch':
        queue=pathlib.Path(sys.argv[3]);q=json.loads(queue.read_text('utf-8-sig'))
        allowed=set(json.loads((D/((A if stage=='A' else B)+'-baseline.json')).read_text('utf-8'))['target_codes'])
        assert all(set(x['share_codes'])<=allowed for x in q),'NON_TARGET_SHARE_REQUEST'
        sys.argv=['collector','fetch',str(queue)];m.fetch()
    else:raise ValueError(operation)
if __name__=='__main__':
    if sys.argv[1]=='init_a':init_a()
    else:run()
