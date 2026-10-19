"""Research-only exact residual collector using the reviewed normal network stack."""
import importlib.util,json,pathlib,sys
from urllib.parse import urlsplit
D=pathlib.Path(__file__).resolve().parent
P='FUND-NASDAQ100-FINAL10-OWNER-EVIDENCE-CLOSURE-20261018'
def module():
    s=importlib.util.spec_from_file_location('reviewed_normal_stack',D/'FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-capture.py')
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m.P=P;return m
def run():
    b=json.loads((D/(P+'-baseline.json')).read_text('utf-8-sig'))
    assert b['input_count']==len(set(b['target_codes']))
    m=module()
    if sys.argv[1]=='dns':
        m.phase_a()
    elif sys.argv[1]=='fetch':
        queue=pathlib.Path(sys.argv[2]);items=json.loads(queue.read_text('utf-8-sig'))
        admitted={x['host'] for x in json.loads((D/(P+'-phase-a-raw.json')).read_text('utf-8-sig'))['hosts'] if x['HOST_HTTP_ADMISSION']=='YES' and x['tcp_443_success']}
        assert all(set(x['share_codes'])<=set(b['target_codes']) and x['share_codes'] for x in items),'NON_RESIDUAL_SHARE'
        assert all(urlsplit(x['url']).scheme=='https' and urlsplit(x['url']).hostname in admitted for x in items),'UNADMITTED_OFFICIAL_HOST'
        # Existing successful raw bodies must be explicitly reused instead of downloaded again.
        cache=json.loads((D/(P+'-cache-index.json')).read_text('utf-8-sig'))
        assert all(not any(c['normalized_url']==x['url'] and c['http_status']==200 and c['access_result'] not in ['WAF_OR_ANTI_BOT','HTTP_SECURITY_POLICY_BLOCK'] for c in cache) for x in items),'REUSE_EXISTING_SUCCESSFUL_RAW'
        m.fetch()
    else:
        raise ValueError('Only residual host admission and scoped official fetch are supported')
if __name__=='__main__':run()
