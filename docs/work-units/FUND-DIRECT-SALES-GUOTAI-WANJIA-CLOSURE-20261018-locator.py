"""Research-only exact-share locator; never performs search or network I/O."""
import json, pathlib, re
from urllib.parse import urlsplit, urlunsplit
D=pathlib.Path(__file__).resolve().parent;P='FUND-DIRECT-SALES-GUOTAI-WANJIA-CLOSURE-20261018'
TARGETS={'017028':'GUOTAI','017030':'GUOTAI','160213':'GUOTAI','019441':'WANJIA','019442':'WANJIA'}
TEMPLATES={'GUOTAI':'https://e.gtfund.com/Etrade/Jijin/view/id/{share_code}','WANJIA':'https://www.wjasset.com/products/qdii/{share_code}/index.html'}
STATES=['OFFICIAL_PAGE_NOT_FOUND','OFFICIAL_PAGE_ACCESS_BLOCKED','OFFICIAL_PAGE_FOUND_STATIC_CONTENT_INCOMPLETE','OFFICIAL_PAGE_FOUND_DYNAMIC_RENDER_REQUIRED','OFFICIAL_PAGE_CURRENT_EVIDENCE_FOUND']
def locate(code):
    if not isinstance(code,str) or not re.fullmatch(r'\d{6}',code) or code not in TARGETS:raise ValueError('Outside authorized exact-share scope')
    manager=TARGETS[code]
    return dict(manager=manager,product_url_template=TEMPLATES[manager],share_code=code,official_url=TEMPLATES[manager].format(share_code=code),search_engine_required=False,dynamic_content_required='DETERMINE_AFTER_STATIC_CAPTURE',known_tabs=['交易状态','销售机构','基金公告'],known_current_fields=['exact_share_code','direct_sales_channels','purchase_status','single_transaction_limit','daily_cumulative_limit','page_time_fields'])
def route_key(url):
    u=urlsplit(url);path=u.path
    if u.hostname in ['e.gtfund.com','www.gtfund.com'] and re.fullmatch(r'/etrade/jijin/view/id/\d{6}',path,re.I):path=path.lower()
    return urlunsplit((u.scheme.lower(),u.netloc.lower(),path,u.query,''))
def page_state(http_status=None,static_has_exact=False,current_fields=False,has_dynamic_markers=False,transport_error=None):
    if transport_error or http_status is None or http_status in [401,403,405,412,429] or http_status>=500:return 'OFFICIAL_PAGE_ACCESS_BLOCKED'
    if http_status in [404,410]:return 'OFFICIAL_PAGE_NOT_FOUND'
    if static_has_exact and current_fields:return 'OFFICIAL_PAGE_CURRENT_EVIDENCE_FOUND'
    if has_dynamic_markers:return 'OFFICIAL_PAGE_FOUND_DYNAMIC_RENDER_REQUIRED'
    return 'OFFICIAL_PAGE_FOUND_STATIC_CONTENT_INCOMPLETE'
def extract_gt_initialization(html):
    """Decode JSON-valued script fields without evaluating third-party code.

    navDate is a NAV timestamp, never a transaction-status effective date.
    Retained flags remain raw values until independently established semantics.
    """
    start=html.find('var gtOptions =');out={'transaction_status_as_of':None}
    if start<0:return out
    chunk=html[start:];code=re.search(r"\bfundcode:\s*'([0-9]{6})'",chunk)
    if code:out['fundcode']=code.group(1)
    decoder=json.JSONDecoder()
    for key in ['navDate','limits','flags','detail']:
        match=re.search(r'\b'+key+r':\s*',chunk)
        if match:
            try:out[key]=decoder.raw_decode(chunk[match.end():])[0]
            except json.JSONDecodeError:out[key+'_parse_state']='STATIC_INITIALIZATION_INCOMPLETE'
    return out
if __name__=='__main__':
    data=dict(research_only=True,SEARCH_ENGINE_REQUIRED='NO',targets=[locate(c) for c in TARGETS],workflow_states=STATES,dynamic_fallback_order=['rendered DOM after normal address guard','embedded JSON','public no-login official XHR/API discovered from page','script initialization data','Owner-provided rendered official page admission with separate provenance'])
    (D/(P+'-locator-registry.json')).write_bytes((json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
