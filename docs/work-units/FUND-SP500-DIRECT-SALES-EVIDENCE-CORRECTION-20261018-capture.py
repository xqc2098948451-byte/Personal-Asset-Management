"""Bounded correction: exactly three existing Tianhong PDF URLs and two hosts."""
import csv, importlib.util, json, pathlib, sys

D = pathlib.Path(__file__).resolve().parent
P = 'FUND-SP500-DIRECT-SALES-EVIDENCE-CORRECTION-20261018'
OLD = 'FUND-SP500-DIRECT-SALES-FINAL-CLOSURE-20261018'
TARGETS = {'007721', '007722', '022523'}
HOSTS = {'cdn-thweb.tianhongjijin.com.cn', 'www.thfund.com.cn'}

def write(name, value):
    (D/name).write_bytes((json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))

def initialize():
    before = json.loads((D/(OLD+'-baseline.json')).read_text('utf-8-sig'))
    baseline_name = OLD+'-79-row-preserved-baseline.csv'
    with (D/baseline_name).open(encoding='utf-8-sig',newline='') as f:
        rows = list(csv.DictReader(f))
    assert len(rows)==79 and {r['share_code'] for r in rows if r['target_index']=='SP500' and r['eligibility']=='UNRESOLVED'}==TARGETS
    write(P+'-baseline.json',dict(source_commit='bfb5cf3d718363e62734c07d2ef6002798642ed4',original_research_commit='0d0f0c7a8a05c87adf388e3a8152510115df6dbf',source_results=baseline_name,target_codes=sorted(TARGETS),target_official_hosts=sorted(HOSTS),host_mappings=before['host_mappings'],phase_b_authorized=False,other76_research_authorized=False))
    requests = {r['request_id']:r for r in map(json.loads,(D/(OLD+'-request-manifest.jsonl')).read_text('utf-8').splitlines())}
    purposes = [('AR0007','EXACT_SHARE_MANAGER_OFFICIAL_DIRECT_SALES_NOTICE'),('AR0002','SEPT01_EXACT_CLASS_RESUMPTION_AND_POSITIVE_LIMIT'),('AR0001','SEPT18_AC_SUSPENSION_AND_D_CONTINUED_LIMIT')]
    write(P+'-queue-official-originals.json',[dict(manager='天弘基金管理有限公司',share_codes=sorted(TARGETS),url=requests[key]['url'],purpose=purpose,previous_sha256=requests[key]['body_sha256'],slot='EXISTING_OFFICIAL_PDF_ORIGINAL') for key,purpose in purposes])

def run():
    command = sys.argv[1]
    if command=='init':
        initialize(); return
    assert command in {'dns','fetch'}, 'No Phase B or other operations in this correction'
    spec = importlib.util.spec_from_file_location('guarded_normal_stack',D/'FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-capture.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module); module.P=P
    baseline = json.loads((D/(P+'-baseline.json')).read_text('utf-8-sig'))
    assert set(baseline['target_codes'])==TARGETS and set(baseline['target_official_hosts'])==HOSTS
    if command=='dns':
        module.phase_a()
    else:
        queue = D/(P+'-queue-official-originals.json')
        items = json.loads(queue.read_text('utf-8-sig'))
        historical = [json.loads(x) for x in (D/(OLD+'-request-manifest.jsonl')).read_text('utf-8').splitlines()]
        permitted = {x['url'] for x in historical if x['request_id'] in {'AR0001','AR0002','AR0007'}}
        assert len(items)==3 and {x['url'] for x in items}==permitted
        assert all(set(x['share_codes'])==TARGETS for x in items)
        sys.argv=['collector','fetch',str(queue)]; module.fetch()

if __name__=='__main__':
    run()
