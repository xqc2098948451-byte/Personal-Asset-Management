"""Offline research rebuild. No network, adapters, contracts, or trading state writes."""
import collections
import copy
import csv
import datetime as dt
import hashlib
import io
import json
import pathlib
import re
import shutil
import subprocess
from urllib.parse import urlsplit

D = pathlib.Path(__file__).resolve().parent
ROOT = D.parent.parent
P = 'FUND-NASDAQ100-DIRECT-SALES-FINAL-20261018'
E = D / 'evidence' / P
SOURCE = '6369338e75c6e98c4972b824e32a8c62ccbfdd70'
BASE = 'FUND-CURRENT-DIRECT-SALES-SP500-CORRECTION-20261018-results.csv'
FULL = 'FUND-CURRENT-DIRECT-SALES-NASDAQ100-FINAL-20261018-results.csv'
ELIGIBLE = 'FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-NASDAQ100-FINAL.csv'
NAV = 'FUND-NAV-SOURCE-NEXT-INPUT-20261018-NASDAQ100-FINAL.csv'
MANUAL = 'FUND-NASDAQ100-OWNER-MANUAL-REVIEW-20261018.csv'
MATRIX = 'FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-NASDAQ100-FINAL'
GAPS = 'FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261018-NASDAQ100-FINAL.csv'
GROUPS = ('DIRECT_SALES_ELIGIBILITY', 'PURCHASE_STATUS', 'PURCHASE_LIMIT')
STATES = ('CURRENTLY_AVAILABLE', 'TEMPORARY_CURRENT_EXCLUSION', 'INELIGIBLE', 'UNRESOLVED')
TH18 = 'https://cdn-thweb.tianhongjijin.com.cn/fundnotice/e86faf849932c6322be615f0cec79d8c.pdf'
TH01 = 'https://cdn-thweb.tianhongjijin.com.cn/fundnotice/a63a69bc56fcdf5214ff8b34ae70b403.pdf'
HT22 = 'https://www.huatai-pb.com/upload/pdf/1789981500303-410-1l1g2i32nj2cm.pdf'
GFRMB = 'https://www.gffunds.com.cn/jjgg/zdsj/202610/P020261014313441350967.pdf'
GFRESUME = 'https://www.gffunds.com.cn/jjgg/zdsj/202610/P020261012571415396720.pdf'
GFUSD = 'https://www.gffunds.com.cn/jjgg/zdsj/202609/P020260910307983942745.pdf'
BYOLD = 'https://www.byfunds.com/2026/wsnotice/20260320/f20c91341c8a4649a9671a0b2c98ddc4.pdf'


def read(n):
    return json.loads((D / n).read_text('utf-8-sig'))


def write(n, value):
    (D / n).write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))


def rows(n):
    with (D / n).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def js(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def csvwrite(n, data, fields=None):
    fields = fields or list(dict.fromkeys(k for r in data for k in r))
    with (D / n).open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in data:
            w.writerow({k: js(v) if isinstance(v, (list, dict)) else v for k, v in r.items()})


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def mtime(p):
    return dt.datetime.fromtimestamp(p.stat().st_mtime, dt.timezone.utc).isoformat()


def counts(data):
    return {k: sum(r['eligibility'] == k for r in data) for k in STATES}


def add_refs(row, key, values):
    row[key] = js(list(dict.fromkeys(json.loads(row.get(key) or '[]') + values)))


def browser_manifest(targets):
    """Retain application operations separately from instrumented HTTP wire records."""
    path = D / (P + '-request-manifest.jsonl')
    requests = [json.loads(line) for line in path.read_text('utf-8').splitlines()]
    http = [r for r in requests if r['request_id'].startswith('AR')]
    assert len(http) == 7 and all(r['retry_count'] == 0 for r in http)
    out = list(http)

    def br(url, codes, purpose, result, files=(), observed=None, kind='NORMAL_BROWSER_NAVIGATION', **extra):
        paths = [E / name for name in files]
        record = dict(request_id=f'BR{len(out)-len(http)+1:04d}', url=url,
                      host=urlsplit(url).hostname, share_codes=codes, purpose=purpose,
                      transport=kind, access_result=result, http_status='NOT_EXPOSED',
                      actual_remote_peer='NOT_EXPOSED', automatic_resource_requests='NOT_EXPOSED',
                      financial_login=False, security_guard_bypass=False, cookies_reused=False,
                      observation_timestamp=observed or 'NOT_EXPOSED',
                      retained_artifact_saved_at=max((mtime(p) for p in paths), default='NOT_EXPOSED'),
                      evidence_files=[dict(path=p.relative_to(D).as_posix(), sha256=sha(p),
                                           raw_kind='ORIGINAL_PUBLIC_ATTACHMENT' if p.suffix == '.pdf' else 'BROWSER_RENDERED_DERIVATIVE') for p in paths],
                      retry_count=0, **extra)
        out.append(record)

    observations = read('evidence/' + P + '/browser-observations.json')
    for ob in observations:
        c = ob.get('share_code')
        files = ([f'TH-{c}-{s}.ax.txt' for s in ('overview', 'sales', 'notices')] if c and c.startswith(('0180', '0225'))
                 else [f'HT-{c}-overview.ax.txt'] if c else [])
        br(ob['url'], [c] if c else ob['share_codes'], 'EXACT_PRODUCT_CURRENT_CHECK',
           ob['access_result'], files, ob['observed_at'],
           note='019737 itself NOT_ATTEMPTED: shared-host A failure; no exact-C request claimed.' if not c else '')
    gf = [c for c, r in targets.items() if '广发' in r['manager_name']]
    br('https://gfwx.gffunds.com.cn/funds/?fundcode=270042', gf, 'EXISTING_PARENT_LOCATOR',
       'OFFICIAL_PAGE_ACCESSIBLE_BUT_CONTENT_INSUFFICIENT', ['GF-270042-parent-overview.ax.txt', 'GF-parent-public-scripts.json'])
    br('https://www.gffunds.com.cn/funds/', gf, 'UNIFIED_EXACT_CODE_JOIN',
       'EXACT_IDENTITIES_FOUND_DISABLED_CONTROL_SEMANTICS_UNPROVEN', ['GF-unified-funds.ax.txt', 'GF-exact-target-rows.json', 'GF-unified-public-scripts.json'])
    br('https://www.gffunds.com.cn/funds/?fundcode=270042', ['270042'], 'EXACT_PARENT_PRODUCT_CURRENT',
       'OFFICIAL_PAGE_ACCESSIBLE_BUT_CONTENT_INSUFFICIENT', ['GF-270042-official-product.ax.txt', 'GF-product-visible-links.json'])
    br('https://www.gffunds.com.cn/funds/cpmp/allFunds.js', gf, 'VISIBLE_PUBLIC_SCRIPT_NORMAL_BROWSER',
       'ERR_BLOCKED_BY_CLIENT', note='Stopped; no bypass. Internal browser error page could not be snapshotted under browser policy.')
    br('https://www.thfund.com.cn/fundinfo/018043', ['018043', '018044', '022525'], 'REVISIT_VISIBLE_NOTICE_HREF',
       'OFFICIAL_LINK_RETAINED', ['TH-AC-current-notice-link.json'],
       note='One explicit browser revisit to expose actual notice href; not a repeated raw PDF download.')
    index = ('https://www.gffunds.com.cn/was5/web/search?andsen=&channelid=276901&exclude=&keyword='
             '%E5%B9%BF%E5%8F%91%E7%BA%B3%E6%96%AF%E8%BE%BE%E5%85%8B&orderby=-DOCRELTIME&orsen=&outlinepage=10&page=1&perpage=10&searchword='
             '%E5%B9%BF%E5%8F%91%E7%BA%B3%E6%96%AF%E8%BE%BE%E5%85%8B&templet=informationSearch.jsp&timescope=&timescopecolumn=&total=')
    br(index, gf, 'MANAGER_OWN_CURRENT_ANNOUNCEMENT_DIRECTORY', 'OFFICIAL_HEADLINES_ONLY_NOT_PDF_BODY', ['GF-official-announcement-index.ax.txt'])
    usd_meta = read('evidence/' + P + '/GF-USD-latest-notice-url.json')
    usd_codes = [c for c in gf if targets[c]['currency'] == 'USD']
    br(usd_meta['discovery_url'], usd_codes, 'MANAGER_OWN_USD_ANNOUNCEMENT_DIRECTORY',
       'OFFICIAL_HEADLINES_ONLY_NOT_PDF_BODY', ['GF-USD-official-announcements.ax.txt', 'GF-USD-latest-notice-url.json'], usd_meta['observed_at'])
    br(GFUSD, usd_codes, 'NORMAL_PUBLIC_PDF_VIEWER', 'OFFICIAL_PDF_VIEWER_BLANK_BODY_UNREAD',
       ['GF-USD-pdf-viewer.ax.txt', 'GF-USD-pdf-viewer.png'])
    br(HT22, ['019524', '019525', '022664'], 'PUBLIC_NOTICE_DOWNLOAD', 'PUBLIC_ATTACHMENT_RETAINED',
       ['HT-current-limit-20260922.pdf', 'HT-current-limit-20260922.txt'], kind='NORMAL_BROWSER_PUBLIC_ATTACHMENT_DOWNLOAD',
       parser_caution='pypdf startxref/EOF warning; all three pages extracted/rendered and visually checked, structural warning retained.')
    br(GFRMB, [c for c in gf if targets[c]['currency'] == 'CNY'], 'PUBLIC_ANNOUNCEMENT_DOWNLOAD_OPERATION',
       'OPERATION_TIMEOUT_NO_VERIFIED_LOCAL_BODY', kind='NORMAL_BROWSER_ATTACHMENT_OPERATION',
       candidate_urls=[GFRMB, GFRESUME], actual_attachment_request_count='NOT_EXPOSED',
       note='A loop operation timed out at 60 seconds and reset kernel. No verified download; execution of second URL not established. Not a successful original evidence retrieval.')
    path.write_bytes(('\n'.join(js(r) for r in out) + '\n').encode('utf-8'))
    return http, out, index


def build():
    committed = subprocess.check_output(['git', 'show', SOURCE + ':docs/work-units/' + BASE], cwd=ROOT)
    assert committed == (D / BASE).read_bytes(), 'SOURCE_ARTIFACT_DIFFERS_FROM_COMMITTED_BYTES'
    baseline = list(csv.DictReader(io.StringIO(committed.decode('utf-8-sig'), newline='')))
    original = {r['share_code']: r for r in baseline}
    inputs = {r['share_code']: r for r in baseline if r['target_index'] == 'NASDAQ100' and r['eligibility'] == 'UNRESOLVED'}
    assert set(inputs) == {r['share_code'] for r in rows(P + '-input.csv')}
    assert len(baseline) == len(original) == 79
    http, requests, gfindex = browser_manifest(inputs)
    cutoff = max(mtime(p) for p in E.iterdir() if p.is_file())
    evidence = []

    def ev(code, suffix, group, url, filename, locator, value, provenance='CURRENT_BROWSER_RENDERED_DERIVATIVE'):
        p = E / filename if filename else None
        eid = 'NDF-' + code + '-' + suffix
        evidence.append(dict(evidence_id=eid, share_code=code, field_group=group, official_url=url,
                             evidence_provenance=provenance, raw_path=p.relative_to(D).as_posix() if p else '',
                             source_sha256=sha(p) if p else '', observed_at='SEE_REQUEST_MANIFEST',
                             artifact_saved_at=mtime(p) if p else 'NOT_EXPOSED', exact_locator=locator,
                             observed_value=value, absence_used_as_positive=False, financial_login=False))
        return eid

    thtext = re.sub(r'\s+', '', (E / '232e970650a487db9942de46f7ef6d2c18f8da65dac66e42bc92162da0d42cb4.txt').read_text('utf-8'))
    start = thtext.index('暂停本基金D类基金份额单笔金额')
    single = thtext[start:thtext.index('，且', start)]
    start = thtext.index('单个基金账户单日累计申购D类基金份额')
    daily = thtext[start:thtext.index('。', start)]
    assert '100元以上（不含100元）' in single and '不得超过100元（不含100元）' in daily
    thobs = {o['share_code']: o for o in read('evidence/' + P + '/browser-observations.json') if o.get('share_code', '').startswith(('0180', '0225'))}
    gfrows = read('evidence/' + P + '/GF-exact-target-rows.json')
    final = copy.deepcopy(baseline)
    manual = []
    for row in final:
        c = row['share_code']
        if c not in inputs:
            continue
        manager = row['manager_name']
        is_th, is_ht, is_gf = '天弘' in manager, '华泰柏瑞' in manager, '广发' in manager
        url = (f'https://www.thfund.com.cn/fundinfo/{c}' if is_th else
               f'https://www.huatai-pb.com/products/zhishu/{c}/index.html' if is_ht else
               f'https://www.gffunds.com.cn/funds/?fundcode={c}' if is_gf else
               f'https://www.byfunds.com/fundDetail/{c}/index.html')
        row.update(direct_sales_eligibility='NOT_PROVEN_CURRENT', direct_sales_qualified='NOT_PROVEN_CURRENT',
                   manager_own_direct_eligible='NOT_PROVEN_CURRENT', purchase_status='UNRESOLVED', dca_status='UNRESOLVED',
                   purchase_limit_status='UNRESOLVED', purchase_limit_resolution='UNRESOLVED', limit_scope_status='UNRESOLVED',
                   eligibility='UNRESOLVED', evidence_basis='UNRESOLVED_CURRENT_EXACT_MANAGER_DIRECT_FACT',
                   checked_at=cutoff, current_check_cutoff=cutoff, source_retrieved_at='NOT_EXPOSED_SEE_REQUEST_MANIFEST',
                   status_as_of='NOT_PUBLISHED_CURRENT_OFFICIAL_PAGE' if is_th or is_ht else 'UNKNOWN',
                   status_as_of_semantics='Observation time is recorded separately; NAV date never used as transaction status date.',
                   explicit_current_positive='False', absence_rule_used='False', conflict='False', conflict_resolution_note='',
                   effective_from='UNKNOWN', purchase_limit_amount='', purchase_limit_scope=js(dict(scope='NOT_PROVEN')),
                   limit_effective_from='UNKNOWN', limit_status_as_of='UNKNOWN', suspension_reason='',
                   final_nasdaq_revision=P, final_source_commit=SOURCE, final_previous_eligibility=inputs[c]['eligibility'],
                   final_previous_unresolved_reason=inputs[c]['primary_unresolved_reason'], final_current_official_product_url=url,
                   current_official_product_url=url, final_review_ref=P + '-accuracy-review.json',
                   final_cutoff_semantics='Latest retained browser artifact saved-at within this bounded 2026-10-18 session; individual HTTP/browser timestamps in manifest.',
                   business_status_resolved_this_round='NO', final_current_direct_minimum='', final_product_level_status='UNRESOLVED',
                   final_secondary_gaps='[]', final_false_negative_cause='', final_notice_timeline='[]')
        refs, direct_refs, status_refs, limit_refs = [], [], [], []
        notices = []
        if is_th:
            ob = thobs[c]
            overview = (E / f'TH-{c}-overview.ax.txt').read_text('utf-8')
            sales = (E / f'TH-{c}-sales.ax.txt').read_text('utf-8')
            directory = (E / f'TH-{c}-notices.ax.txt').read_text('utf-8')
            assert c in overview and '直销机构' in sales and '天弘基金管理有限公司' in sales
            segment = directory[directory.index('临时公告 ('):directory.index('定期公告 (')]
            dates = re.findall(r'\btext (\d{4}-\d{2}-\d{2})', segment)
            assert len(dates) == ob['temporary_rendered'] == int(ob['temporary_declared'])
            assert dates == sorted(dates, reverse=True) and dates[0] == ob['newest']
            direct_refs.append(ev(c, 'DIRECT', GROUPS[0], url, f'TH-{c}-sales.ax.txt',
                                  'Exact product header/code and 销售机构 → 直销机构 → 天弘基金管理有限公司',
                                  dict(direct_sales_eligibility='PROVEN', basis='EXACT_SHARE_OFFICIAL_PRODUCT_DIRECT_INSTITUTION', generic_rollout_caveat_retained=True)))
            status_refs.append(ev(c, 'CURRENT', GROUPS[1], url, f'TH-{c}-overview.ax.txt', 'Exact code/name; subscription and DCA status',
                                  dict(subscription=ob['subscription'], dca=ob['dca'], observed_at=ob['observed_at'], status_date='NOT_PUBLISHED')))
            status_refs.append(ev(c, 'DIRECTORY', GROUPS[1], url, f'TH-{c}-notices.ax.txt', 'Complete rendered exact-product temporary directory',
                                  dict(count=len(dates), newest=dates[0], newer_than_sept18=[], scope='THIS_EXACT_PRODUCT_ONLY')))
            status_refs.append(ev(c, 'SEPT18', GROUPS[1], TH18, 'TH-AC-suspension-20260918.pdf',
                                  'p1 exact A/C/D table; p2 yes/yes/no and section2(1),(3)',
                                  dict(sent='2026-09-18', effective_from='2026-09-21', ac_suspended=True, d_not_suspended=True, d_sept01_limit_continues=True), 'CURRENT_OFFICIAL_PDF_ORIGINAL'))
            limit_refs.append(ev(c, 'SEPT01', GROUPS[2], TH01, 'TH-ACD-resumption-20260901.pdf',
                                 'p1 exact A/C/D code table/resumption Sep02; p2 section2(1)',
                                 dict(sent='2026-09-01', effective_from='2026-09-02', threshold_cny=100, dca_included=True, per_fund_account=True, period='SINGLE_DAY', aggregation='PER_EXACT_SHARE_CLASS'), 'CURRENT_OFFICIAL_PDF_ORIGINAL'))
            notices = [TH18, TH01]
            row.update(direct_sales_eligibility='PROVEN', direct_sales_qualified='PROVEN', manager_own_direct_eligible='PROVEN',
                       mainland_personal_eligible='PROVEN', direct_sales_provenance='MANAGER_OFFICIAL_EXACT_PRODUCT_DIRECT_INSTITUTION',
                       direct_sales_decision_authority='OWNER_SECTION11_EXACT_PRODUCT_DIRECT_INSTITUTION',
                       direct_sales_positive_evidence_date='NOT_PUBLISHED_CURRENT_OFFICIAL_PAGE', direct_sales_observation_timestamp=ob['observed_at'], source_retrieved_at=ob['observed_at'],
                       unresolved_reason='', primary_unresolved_reason='', current_blocker='',
                       business_status_resolved_this_round='YES', access_revalidation_result='OFFICIAL_CURRENT_EXACT_RENDERED_AND_PDF_EVIDENCE_RESOLVED',
                       final_false_negative_cause='DYNAMIC_RENDER_REQUIRED',
                       final_notice_timeline=js([dict(sent='2026-09-01', effective='2026-09-02', event='ACD_RESUME_POSITIVE100_LIMIT'), dict(sent='2026-09-18', effective='2026-09-21', event='AC_SUSPEND_D_EXPLICITLY_EXCLUDED_RETAINS100')]))
            if c != '022525':
                assert ob['subscription'] == ob['dca'] == '关闭'
                row.update(eligibility='TEMPORARY_CURRENT_EXCLUSION', purchase_status='TEMPORARILY_SUSPENDED', dca_status='TEMPORARILY_SUSPENDED',
                           evidence_basis='OFFICIAL_CURRENT_SUSPENSION', effective_from='2026-09-21',
                           purchase_limit_status='NOT_APPLICABLE_WHILE_FULLY_SUSPENDED', purchase_limit_resolution='RESOLVED',
                           limit_scope_status='NOT_APPLICABLE_WHILE_FULLY_SUSPENDED',
                           purchase_limit_scope='Full exact A/C subscription and DCA suspension; D not inherited.',
                           final_product_level_status='TEMPORARILY_SUSPENDED',
                           suspension_reason='2026-09-18 exact A/C notice effective2026-09-21; current exact page 关闭.')
            else:
                assert ob['subscription'] == ob['dca'] == '开放'
                rule = dict(single_transaction_limit_rule=single, daily_cumulative_limit_rule=daily,
                            single_threshold_cny=100, single_rejected_if='GT100', daily_threshold_boundary='AMBIGUOUS_OFFICIAL_WORDING',
                            original_whitespace_normalization_only=True, dca_included=True, per_fund_account=True,
                            period='SINGLE_DAY', aggregation='EXACT_SHARE_CLASS_SEPARATE', direct_minimum='NOT_ESTABLISHED_THIS_ROUND',
                            daily_exact100_unqualified_permission=False)
                row.update(eligibility='CURRENTLY_AVAILABLE', purchase_status='LIMITED_OPEN', dca_status='LIMITED_OPEN',
                           evidence_basis='OFFICIAL_CURRENT_POSITIVE', explicit_current_positive='True', effective_from='2026-09-02',
                           purchase_limit_status='POSITIVE_LIMIT_WITH_DAILY_BOUNDARY_QUALIFIER', purchase_limit_resolution='LIMIT_SCOPE_PARTIAL',
                           limit_scope_status='PARTIAL', purchase_limit_amount='100', purchase_limit_currency='CNY',
                           purchase_limit_scope=js(rule), limit_effective_from='2026-09-02', limit_status_as_of='NOT_PUBLISHED_CURRENT_OFFICIAL_PAGE',
                           single_transaction_limit_rule=single, daily_cumulative_limit_rule=daily,
                           threshold_inclusive='SINGLE_TRUE;DAILY_AMBIGUOUS', aggregation_scope='EXACT_SHARE_CLASS_SEPARATE',
                           account_scope='SINGLE_FUND_ACCOUNT', period_scope='SINGLE_DAY', transaction_scope='SINGLE_AND_DAILY_CUMULATIVE',
                           business_scope='SUBSCRIPTION_AND_DCA', channel_scope='MANAGER_DIRECT_AND_DISTRIBUTION',
                           execution_constraint='PRESERVE_DAILY100_BOUNDARY; DIRECT_MINIMUM_NOT_ESTABLISHED; NO_TRADE_EXECUTED',
                           final_product_level_status='LIMITED_OPEN', final_secondary_gaps=js(['LIMIT_SCOPE_PARTIAL_DAILY100_BOUNDARY']))
        elif is_ht:
            text = (E / f'HT-{c}-overview.ax.txt').read_text('utf-8')
            assert c in text and '正常开放' in text and '直销起购金额' in text and '10元' in re.sub(r'\s+', '', text)
            pdftext = re.sub(r'\s+', '', (E / 'HT-current-limit-20260922.txt').read_text('utf-8'))
            assert c in pdftext and 'A、C、I份额合并计算' in pdftext
            direct_refs.append(ev(c, 'DIRECT-MIN', GROUPS[0], url, f'HT-{c}-overview.ax.txt',
                                  'Exact code/name → 产品状态正常开放; 直销起购金额10元',
                                  dict(direct_sales_eligibility='PROVEN', direct_minimum_cny=10, product_label='正常开放')))
            status_refs.append(ev(c, 'CONFLICT', GROUPS[1], HT22, 'HT-current-limit-20260922.pdf',
                                  'p2 exact A/C/I table; section2 continuedp3; compare exact-product directminimum10',
                                  dict(product_level_status='LIMITED_OPEN', direct_minimum_cny=10, cap_cny=5,
                                       conflict='MINIMUM10_GT_CAP5', current_direct_positive_feasibility='UNRESOLVED'), 'CURRENT_OFFICIAL_PDF_ORIGINAL'))
            limit_refs.append(ev(c, 'LIMIT', GROUPS[2], HT22, 'HT-current-limit-20260922.pdf',
                                 'p2 restriction table and section2 continuedp3',
                                 dict(sent='2026-09-22', effective='2026-09-22', cap_cny=5, reject_comparator='GT5',
                                      dca_included=True, per_fund_account=True, period='SINGLE_DAY', transaction='SINGLE_AND_CUMULATIVE',
                                      aggregation='A_C_I_COMBINED', old_cap_cny=10,
                                      parser_caution='startxref/EOF warning retained; 3 rendered pages visually inspected'), 'CURRENT_OFFICIAL_PDF_ORIGINAL'))
            notices = [HT22]
            row.update(direct_sales_eligibility='PROVEN', direct_sales_qualified='PROVEN', manager_own_direct_eligible='PROVEN',
                       direct_sales_provenance='EXACT_OFFICIAL_PRODUCT_DIRECT_MINIMUM_RULE',
                       direct_sales_decision_authority='EXACT_PRODUCT_DIRECT10_RULE',
                       direct_sales_positive_evidence_date='NOT_PUBLISHED_CURRENT_OFFICIAL_PAGE',
                       source_retrieved_at=next(o['observed_at'] for o in read('evidence/' + P + '/browser-observations.json') if o.get('share_code') == c),
                       unresolved_reason='OFFICIAL_SOURCE_CONFLICT', primary_unresolved_reason='OFFICIAL_SOURCE_CONFLICT',
                       current_blocker='精确产品页直销起购10元，但2026-09-22公告单笔/单日上限5元；需确认当前直销最低金额或渠道适用例外，使正数申购区间成立。',
                       conflict='True', conflict_resolution_note='Retain both official statements. Product normal-open/positivecap does not establish feasible manager-direct order when minimum10 exceeds cap5.',
                       purchase_limit_status='EXACT_POSITIVE_CAP_DIRECT_MINIMUM_CONFLICT', purchase_limit_resolution='OFFICIAL_SOURCE_CONFLICT',
                       limit_scope_status='SCOPE_PROVEN_DIRECT_FEASIBILITY_CONFLICT', purchase_limit_amount='5', purchase_limit_currency='CNY',
                       purchase_limit_scope=js(dict(cap_cny=5, reject_comparator='GT5', threshold_inclusive=True,
                                                  dca_included=True, account='SINGLE_FUND_ACCOUNT', period='SINGLE_DAY',
                                                  transaction='SINGLE_AND_DAILY_CUMULATIVE', aggregation='A_C_I_COMBINED', direct_minimum_cny=10)),
                       limit_effective_from='2026-09-22', limit_status_as_of='2026-09-22',
                       access_revalidation_result='NORMAL_BROWSER_ACCESS_RESOLVED_OFFICIAL_SOURCE_CONFLICT',
                       final_current_direct_minimum='10 CNY', final_product_level_status='LIMITED_OPEN',
                       final_notice_timeline=js([dict(sent='2026-09-22', effective='2026-09-22', event='CAP10_TO5_ACI_COMBINED')]),
                       aggregation_scope='A_C_I_COMBINED', account_scope='SINGLE_FUND_ACCOUNT', period_scope='SINGLE_DAY',
                       transaction_scope='SINGLE_AND_DAILY_CUMULATIVE', business_scope='SUBSCRIPTION_AND_DCA',
                       execution_constraint='DO_NOT_ASSUME_POSITIVE_FEASIBLE_DIRECT_PURCHASE_WHILE10_MIN_GT5_CAP')
        elif is_gf:
            gr = next(x for x in gfrows if f'data-fundcode="{c}"' in x['html'])
            assert gr['html'].count('btn-buy-disable') == 2 and row['official_share_name'] in gr['text']
            notices = [GFUSD] if row['currency'] == 'USD' else [GFRMB, GFRESUME]
            status_refs.append(ev(c, 'EXACT-ROW', GROUPS[1], 'https://www.gffunds.com.cn/funds/', 'GF-exact-target-rows.json',
                                  f'tr[data-fundcode="{c}"]; exact class/currency; disabled subscription and DCA anchors',
                                  dict(exact_identity_confirmed=True, buy_class='btn-buy-disable', dca_class='btn-buy-disable',
                                       href='javascript:;', semantic_mapping_to_business_state='NOT_PROVEN', no_nav_or_third_party_values_used=True)))
            usd = row['currency'] == 'USD'
            idxurl = read('evidence/' + P + '/GF-USD-latest-notice-url.json')['discovery_url'] if usd else gfindex
            status_refs.append(ev(c, 'NOTICE-DISCOVERY', GROUPS[1], idxurl,
                                  'GF-USD-official-announcements.ax.txt' if usd else 'GF-official-announcement-index.ax.txt',
                                  'Manager own latest relevant currency-specific announcement headline; attachment body not read',
                                  dict(currency=row['currency'], latest_headline_date='2026-09-10' if usd else '2026-10-14',
                                       title_event='USD_SUSPENSION' if usd else 'RMB_SUSPENSION_AFTER_OCT12_RESUMPTION',
                                       official_pdf_url=notices[0], body_verified=False, exact_code_scope_verified=False, effective_date='UNVERIFIED')))
            row.update(unresolved_reason='STATUS_BINDING_INSUFFICIENT', primary_unresolved_reason='STATUS_BINDING_INSUFFICIENT',
                       current_blocker='已找到精确币种/类别行和对应币种暂停公告标题，但原件正文未读，缺exact code适用范围、起效日及当前管理人直销资格；disabled按钮不能独立证明业务暂停。',
                       access_revalidation_result='RENDERED_IDENTITY_FOUND_PUBLIC_DATA_HTTP405_NOTICE_BODY_UNREAD',
                       final_secondary_gaps=js(['DIRECT_SALES_ELIGIBILITY_NOT_PROVEN', 'HTTP_SECURITY_POLICY_BLOCK', 'OFFICIAL_PAGE_ACCESSIBLE_BUT_CONTENT_INSUFFICIENT']),
                       final_notice_timeline=js([dict(sent='2026-09-10', event='USD_SUSPENSION_HEADLINE_ONLY', body_verified=False)] if usd else
                                               [dict(sent='2026-10-12', event='RMB_RESUMPTION_HEADLINE_ONLY', body_verified=False), dict(sent='2026-10-14', event='RMB_SUSPENSION_HEADLINE_ONLY', body_verified=False)]))
        else:
            notices = [BYOLD]
            status_refs.append(ev(c, 'ACCESS', GROUPS[1], 'https://www.byfunds.com/fundDetail/019736/index.html', '',
                                  'AR0001 TLS EOF and BR exact-A browser ERR_CONNECTION_CLOSED; currentDNS/TCP passed',
                                  dict(exact_code_requested='019736', own_exact_request_made=c == '019736',
                                       c_not_attempted_due_shared_host_failure=c == '019737', current_business_body=False), 'CURRENT_TRANSPORT_FAILURE_METADATA'))
            row.update(unresolved_reason='TLS_OR_TRANSPORT_FAILURE', primary_unresolved_reason='TLS_OR_TRANSPORT_FAILURE',
                       current_blocker='本轮官网DNS和TCP443正常，但TLS/浏览器连接关闭，未取得当前精确产品的直销、申购和限额字段；C未重复请求同故障host。',
                       access_revalidation_result='TLS_OR_TRANSPORT_FAILURE' if c == '019736' else 'NOT_ATTEMPTED_SHARED_HOST_FAILURE',
                       final_secondary_gaps=js(['DIRECT_SALES_ELIGIBILITY_NOT_PROVEN', 'CURRENT_PURCHASE_STATUS_NOT_PROVEN']),
                       final_notice_timeline=js([dict(url=BYOLD, source='PRIOR_KNOWN_URL_ONLY_NOT_FETCHED_THIS_ROUND', current_applicability='UNVERIFIED')]))
        refs = direct_refs + status_refs + limit_refs
        row['final_evidence_refs'] = js(refs)
        row['final_known_status_or_announcement_urls'] = js(notices)
        row['final_latest_access_result'] = row['access_revalidation_result']
        for key, values in [('direct_sales_evidence_refs', direct_refs), ('direct_sales_evidence_ref', direct_refs),
                            ('purchase_status_evidence_refs', status_refs), ('purchase_status_evidence_ref', status_refs),
                            ('purchase_limit_evidence_refs', limit_refs), ('evidence_refs', refs)]:
            add_refs(row, key, values)
        add_refs(row, 'current_source_urls', [url] + notices)
        add_refs(row, 'current_check_request_ids', ['NASDAQ100_FINAL:' + x['request_id'] for x in requests if c in x.get('share_codes', [])])
        if row['eligibility'] == 'UNRESOLVED':
            if is_ht:
                sections = '产品详情：产品状态、直销起购金额；2026-09-22大额申购公告p2-3'
                expected = '确认当前本公司直销是否允许金额≤5元；直销最低10元是否过期/有追加申购例外，或限额是否已有更新；A/C/I合并、含定投、单账户单笔和单日累计。'
                directs = '已证明exact份额有直销规则；只需确认当前最低金额/渠道例外。'
            elif is_gf:
                sections = '产品页销售/直销机构、交易规则、申购及定投状态；对应币种暂停公告原件及后续恢复/限额公告'
                expected = f'核对exact code {c}、{row["currency"]}、{row["share_class"]}；本公司直销明确列示；暂停/恢复生效日、渠道范围、最新有效状态及单笔/单日/账户/跨份额限额。公告标题和disabled按钮本身不足。'
                directs = '确认exact code与管理人自营直销的正面绑定。'
            else:
                sections = '精确产品详情：销售机构/直销机构、申购状态、交易规则、大额申购及暂停/恢复公告'
                expected = f'核对exact code {c}的管理人直销资格、当前申购/定投是否开放、最新有效暂停/恢复日、正数额度及单笔/单日/账户/类别汇总规则。旧公告URL仅定位线索。'
                directs = '确认exact code由宝盈自营直销提供。'
            manual.append(dict(share_code=c, official_share_name=row['official_share_name'], parent_code=row['parent_code'],
                               manager=manager, share_class=row['share_class'], currency=row['currency'], exact_official_url=url,
                               known_status_or_announcement_urls=js(notices), DIRECT_SALES_ELIGIBILITY=directs,
                               CURRENT_PURCHASE_STATUS='确认截至本轮cutoff最新有效的管理人直销普通新增申购/定投状态。',
                               PURCHASE_LIMIT='确认最低金额与上限存在正数可行区间；保存单笔/单日/账户/渠道/跨份额原文。',
                               PAGE_SECTION_TO_CHECK=sections, EXPECTED_TEXT_OR_FIELD=expected,
                               unresolved_reason=row['unresolved_reason'], current_blocker=row['current_blocker'],
                               latest_access_result=row['access_revalidation_result'], owner_search_required='NO',
                               evidence_ref=P + '.json#/results/share_code=' + c))
    assert all({k: row[k] for k in old} == old for old, row in zip(baseline, final) if old['share_code'] not in inputs)
    csvwrite(FULL, final)
    target_rows = [r for r in final if r['share_code'] in inputs]
    csvwrite(P + '-results.csv', target_rows)
    csvwrite(P + '-evidence.csv', evidence)
    csvwrite(MANUAL, manual)
    available = [r for r in final if r['eligibility'] == 'CURRENTLY_AVAILABLE']
    csvwrite(ELIGIBLE, available)
    contracts = {f['code']: f for f in json.loads((ROOT / 'backend/pam/market/data/source01-v1.json').read_text('utf-8-sig'))['funds']}
    nav = []
    for r in available:
        f = contracts.get(r['share_code'])
        nav.append(dict(parent_code=r['parent_code'], share_code=r['share_code'], manager=r['manager_name'], currency=r['currency'],
                        share_class=r['share_class'], eligibility=r['eligibility'], existing_source01_contract='EXACT_CONTRACT_EXISTS' if f else 'NO_EXACT_CONTRACT',
                        existing_nav_source_url=f['source_url'] if f else '', candidate_nav_source='',
                        nav_source_gap='EXACT_CONTRACT_EXISTS_NO_NEW_ADMISSION' if f else 'MISSING_EXACT_SOURCE01_CONTRACT; adapter/refresh/fail-safe/source-admission not performed',
                        current_result_ref=FULL + '#share_code=' + r['share_code']))
    csvwrite(NAV, nav)
    manager_summary = []
    for manager in sorted({r['manager_name'] for r in target_rows}):
        rr = [r for r in target_rows if r['manager_name'] == manager]
        manager_summary.append(dict(manager=manager, input_count=len(rr), share_codes=[r['share_code'] for r in rr], **counts(rr),
                                    remaining_reasons=dict(collections.Counter(r['unresolved_reason'] for r in rr if r['eligibility'] == 'UNRESOLVED')),
                                    official_hosts=sorted({urlsplit(r['current_official_product_url']).hostname for r in rr}),
                                    research_only=True, SOURCE02_STATUS='NOT_PASS'))
    csvwrite(P + '-manager-summary.csv', manager_summary)
    locator = dict(revision=P, scope='RESEARCH_ONLY_TARGET13', production_networking_changed=False,
                   inherited_registries=['FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-locator-registry.json', 'FUND-DIRECT-SALES-GUOTAI-WANJIA-CLOSURE-20261018-locator-registry.json'], managers=[])
    for m in manager_summary:
        rr = [r for r in target_rows if r['manager_name'] == m['manager']]
        first = rr[0]
        is_gf = '广发' in m['manager']
        pattern = (first['current_official_product_url'].replace(first['share_code'], '{share_code}'))
        locator['managers'].append(dict(manager=m['manager'], share_codes=[r['share_code'] for r in rr], official_host=m['official_hosts'],
                                         product_url_pattern=pattern, exact_urls={r['share_code']: r['current_official_product_url'] for r in rr},
                                         status_url_pattern='https://www.gffunds.com.cn/funds/' if is_gf else pattern,
                                         announcement_urls=sorted({u for r in rr for u in json.loads(r['final_known_status_or_announcement_urls'])}),
                                         announcement_index=gfindex if is_gf else 'PRODUCT_VISIBLE_ANNOUNCEMENT_SECTION',
                                         dynamic_render_required='YES' if '天弘' in m['manager'] or is_gf else 'NOT_REQUIRED_FOR_CURRENT_SAVED_FIELDS' if '华泰' in m['manager'] else 'UNDETERMINED_TRANSPORT_FAILURE',
                                         known_public_xhr=['https://www.gffunds.com.cn/funds/cpmp/allFunds.js'] if is_gf else [],
                                         locator_proof='GF-exact-target-rows.json actual5 anchors' if is_gf else 'Reused manager root actual target anchors in reused-evidence.json' if '华泰' in m['manager'] else 'Inherited committed exact locator registry; current exact-page capture where accessible',
                                         source_ref=P + '-reused-evidence.json' if '华泰' in m['manager'] else P + '-input.csv',
                                         login_required=False, admission_status='RESEARCH_ONLY_NOT_PRODUCTION_ADMITTED'))
    write(P + '-locator-registry.json', locator)
    matrix = rows('FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-ACCESS-RECOVERY.csv')
    historical_count = len(matrix)
    for r in target_rows:
        for group in GROUPS:
            value = {k: r[k] for k in (['direct_sales_eligibility', 'direct_sales_qualified'] if group == GROUPS[0] else
                                       ['purchase_status', 'eligibility', 'effective_from', 'final_product_level_status', 'current_blocker'] if group == GROUPS[1] else
                                       ['purchase_limit_status', 'purchase_limit_amount', 'purchase_limit_currency', 'purchase_limit_scope', 'limit_scope_status'])}
            matrix.append(dict(parent_code=r['parent_code'], share_code=r['share_code'], manager=r['manager_name'], field_group=group,
                               source_role='NASDAQ100_FINAL_CURRENT_RESEARCH', source_priority='CURRENT_RESEARCH_OVERLAY',
                               source_host=urlsplit(r['current_official_product_url']).hostname,
                               source_url_or_endpoint=r['current_official_product_url'], http_method='NORMAL_BROWSER_AND_RETAINED_HTTP_GET;SEE_MANIFEST',
                               identity_parameters=js({k: r[k] for k in ['share_code', 'parent_code', 'share_class', 'currency']}),
                               response_format='RESEARCH_CAPTURE_AND_OFFICIAL_PDF', parser_or_locator=P + '-locator-registry.json',
                               business_date_semantics='Official effective dates retained separately; saved-at/retrieval/NAV date is not transaction status date.',
                               refresh_cadence='NOT_IMPLEMENTED_BY_THIS_RESEARCH', freshness_rule='CURRENT_BOUNDED_OFFICIAL_CHECK; REVALIDATE_BEFORE_PRODUCTION_ADMISSION',
                               fallback_source=js(json.loads(r['final_known_status_or_announcement_urls'])),
                               terms_review_status='AUTOMATION_NOT_ADMITTED', fallback_validation_status='NOT_PRODUCTION_VALIDATED',
                               http_method_basis='Actual instrumented HTTP and separately logged normal browser operations; browser wire status not exposed.',
                               access_status=r['access_revalidation_result'], validation_status='BUSINESS_RESEARCH_LAYER_ONLY',
                               evidence_ref=P + '.json#/results/share_code=' + r['share_code'], field_value_or_scope=js(value),
                               adapter_contract_status='NOT_ADMITTED_BY_THIS_WORK_UNIT',
                               notes='Latest research overlay. Historical rows preserved as historical provenance; never reclassify all historic candidate endpoints as checked. SOURCE02 NOT_PASS.',
                               evidence_ids=r['final_evidence_refs'], current_check_cutoff=cutoff))
    csvwrite(MATRIX + '.csv', matrix)
    oldgaps = rows('FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261018-ACCESS-RECOVERY.csv')
    gaps = copy.deepcopy(oldgaps)
    final_by = {r['share_code']: r for r in target_rows}
    for g in gaps:
        if g['share_code'] in inputs and g['field_group'] in GROUPS:
            r = final_by[g['share_code']]
            # Preserve the original missing requirement; annotate business fact separately from unbuilt adapter/refresh contracts.
            g.update(phase_b_gap_status='SEE_NASDAQ100_FINAL_CURRENT_RESEARCH',
                     reason_not_fixed='Current research: ' + (r['unresolved_reason'] or 'BUSINESS_STATUS_CLOSED') + '; original source/adapter requirement remains individually unvalidated.',
                     next_validation_needed='Read current overlay and exact manual task if unresolved; then validate original source/adapter/refresh/fail-safe requirement without assuming automatic closure.',
                     resolution_ref=P + '.json#/results/share_code=' + r['share_code'])
    for r in target_rows:
        for group in GROUPS:
            proven = (r['direct_sales_eligibility'] == 'PROVEN' if group == GROUPS[0] else
                      r['purchase_status'] != 'UNRESOLVED' if group == GROUPS[1] else r['purchase_limit_resolution'] in ('RESOLVED', 'LIMIT_SCOPE_PARTIAL'))
            partial = group == GROUPS[2] and r['limit_scope_status'] == 'PARTIAL'
            gaps.append(dict(share_code=r['share_code'], field_group=group,
                             missing_requirement='CURRENT_EXACT_RESEARCH_FACT_AND_SEPARATE_DOWNSTREAM_PRODUCTION_VALIDATION',
                             candidate_source=r['current_official_product_url'],
                             reason_not_fixed='NONBLOCKING_LIMIT_SCOPE_PARTIAL; adapter/refresh/admission outstanding' if partial else
                                              'BUSINESS_RESEARCH_PROVEN; adapter/refresh/admission outstanding' if proven else r['unresolved_reason'],
                             next_validation_needed=MANUAL + '#share_code=' + r['share_code'] if not proven else 'Preserve exact evidence; separately validate source adapter, refresh, fail-safe and production admission.',
                             phase_b_gap_status='BUSINESS_PROVEN_PRODUCTION_NOT_ADMITTED' if proven else 'CURRENT_BUSINESS_GAP',
                             current_operational_identity_blocking='NO', resolution_ref=P + '.json#/results/share_code=' + r['share_code']))
    csvwrite(GAPS, gaps)
    write(MATRIX + '.json', dict(revision=P, baseline='FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-ACCESS-RECOVERY.csv',
                               historical_rows_preserved=historical_count, research_overlay_rows=len(matrix)-historical_count,
                               matrix_csv=MATRIX + '.csv', gaps_csv=GAPS, updated_field_groups=list(GROUPS),
                               other_field_groups_inherited=True, non_target66_inherited=True, SOURCE02_STATUS='NOT_PASS'))
    (D / (MATRIX + '.md')).write_bytes(('# Nasdaq100 来源矩阵研究修订\n\n原矩阵历史行完整保留，追加目标13份额×3层的当前研究overlay。历史candidate endpoint不因此被标记为本轮成功核验。原gap仅在目标13的直销资格、申购状态、限额三组增加当前业务结论指引，原missing_requirement保留；追加39条明确业务研究层与adapter/refresh/fail-safe/admission的区别。其余字段组及66份额保持。SOURCE02_STATUS=NOT_PASS。\n').encode('utf-8'))
    ndx = [r for r in final if r['target_index'] == 'NASDAQ100']
    sp = [r for r in final if r['target_index'] == 'SP500']
    unresolved = [r for r in ndx if r['eligibility'] == 'UNRESOLVED']
    new_raw = {r['body_sha256'] for r in http if r.get('body_sha256')}
    new_raw.add(sha(E / 'HT-current-limit-20260922.pdf'))
    summary = dict(RESULT='FUND_NASDAQ100_FINAL_13_REVIEW_COMPLETE', SOURCE_SHA=SOURCE,
                   CURRENT_MAIN_SHA=read(P + '-baseline.json')['current_main_sha'], MAIN_DRIFT_CLASSIFICATION='NONE',
                   NASDAQ100_UNRESOLVED_INPUT_COUNT=len(inputs), NASDAQ100_UNRESOLVED_INPUT_CODES=list(inputs),
                   MANAGER_GROUPS=manager_summary, FINAL_NASDAQ100=counts(ndx), FINAL_79=counts(final),
                   UNRESOLVED_CODES=[r['share_code'] for r in unresolved],
                   UNRESOLVED_REASON_COUNTS=dict(collections.Counter(r['unresolved_reason'] for r in unresolved)),
                   MANUAL_OWNER_REVIEW_REQUIRED=len(manual), MANUAL_OWNER_REVIEW_CODES=[r['share_code'] for r in manual],
                   FALSE_NEGATIVE_CAUSE_COUNTS=dict(collections.Counter(r['final_false_negative_cause'] for r in target_rows if r['business_status_resolved_this_round'] == 'YES')),
                   FALSE_NEGATIVE_CAUSE_SEMANTICS='Newly resolved shares only; previous access failure was not proof of business exclusion. Unresolved10 are not counted as proven false negatives.',
                   SP500_UNRESOLVED=sum(r['eligibility'] == 'UNRESOLVED' for r in sp),
                   NASDAQ100_CURRENT_DIRECT_SALES_SCOPE='PARTIAL' if unresolved else 'CLOSED',
                   CURRENT_ELIGIBLE_EXACT_SHARES=len(available), TOTAL_SOURCE01_CONTRACTS=len(contracts),
                   SOURCE01_COVERED=sum(r['share_code'] in contracts for r in available),
                   NEED_NAV_SOURCE=sum(r['share_code'] not in contracts for r in available), NAV_NEXT_INPUT_ROWS=len(nav),
                   RAW_EVIDENCE_REUSED=len(read(P + '-reused-evidence.json')), NEW_RAW_EVIDENCE=len(new_raw), DUPLICATE_RAW_DOWNLOADS=0,
                   RAW_COUNT_SEMANTICS='Unique retained original response bodies: six HTTP responses (four405 plus two200 PDF) and one browser PDF=7 new; historical manager root reused once. AX/text/png/renamed-PDF copies are derivatives, not new downloads.',
                   DUPLICATE_SEMANTICS='No repeated successful original URL/body download. One TH browser revisit for notice href logged. Generic405 extracted text coincides across four distinct URLs; raw byte hashes differ. Incomplete browser operation actual wire count not exposed.',
                   NETWORK_REQUESTS=dict(instrumented_http_attempts=len(http), browser_top_level_navigations=sum(r['transport']=='NORMAL_BROWSER_NAVIGATION' for r in requests if r['request_id'].startswith('BR')),
                                         browser_attachment_operations=2, underlying_browser_wire_requests='NOT_EXPOSED',
                                         automatic_resource_requests='NOT_EXPOSED', dns_tcp_admitted_hosts=6),
                   SUCCESS=dict(instrumented_http=2, browser_navigation_retained=13, browser_original_attachment=1),
                   FAILURES=dict(instrumented_http=5, browser_navigation=2, browser_attachment_operation_timeout=1),
                   NETWORK_SUCCESS_SEMANTICS='Browser navigation success means retained rendered page or blank PDF viewer, not business proof; attachment timeouts are not HTTP wire counts.',
                   RETRIES=0, THIRD_PARTY_BUSINESS_SOURCES_USED=0, FINANCIAL_LOGIN_USED='NO', SECURITY_GUARD_BYPASS_USED='NO',
                   CONSERVATION=dict(ROWS=len(final), UNIQUE_CODES=len({r['share_code'] for r in final}), DUPLICATES=0,
                                     MISSING=len(set(original)-{r['share_code'] for r in final}), EXTRA=len({r['share_code'] for r in final}-set(original)),
                                     UNTOUCHED_ROWS_ORIGINAL_FIELDS_INHERITED=len(final)-len(inputs)),
                   SOURCE02_STATUS='NOT_PASS', INDEPENDENT_ACCURACY_REVIEW='SEE_SEPARATE_HASH_BOUND_ACCURACY_REVIEW',
                   CURRENT_CHECK_CUTOFF=cutoff, BRANCH='fund-nasdaq100-final-13-closure-20261018', PUSH='NOT_PERFORMED', MERGE='NOT_PERFORMED',
                   NEXT_ACTION='RETURN_TO_OWNER_WITH_EXACT_NASDAQ100_OFFICIAL_PAGES_TO_CHECK' if manual else 'RETURN_TO_OWNER_FOR_EXACT_NAV_SOURCE_CLOSURE')
    limitations = ['TH exact current sales tabs prove direct institution under Owner section11; SP500-specific1CNY minimum is not transferred to NDX.',
                   'TH D daily100 wording remains PARTIAL; positive limited-open current state is independently explicit.',
                   'HT3 product-level positivecap5 conflicts exact directminimum10. This is direct feasible range conflict, not merely incomplete cap precision.',
                   'GF formal PDF bodies not verified. Currency headline/disabledcontrols are discovery facts, not exact-code current suspension proof.',
                   'BY C request not repeated after sharedhost failure; no claim C exact URL was fetched.',
                   'Bounded latest relevant official directories/products through2026-10-18; not an exhaustive all-site search.',
                   'Browser HTTP status/remotepeer/automatic wire requests are not exposed; no fabricated200 or total wire count.',
                   'HT PDF startxref/EOF warning retained; all3 pages extracted/rendered and independently visually reviewed.',
                   'Only research artifacts are revised; production source admission, adapters, refresh and fail-safe remain outstanding.']
    artifacts = [P + x for x in ('.md', '.json', '-input.csv', '-results.csv', '-evidence.csv', '-manager-summary.csv', '-request-manifest.jsonl', '-locator-registry.json', '-accuracy-review.json', '-accuracy-review.md', '-sha256.json', '-verify.py')] + [MANUAL, FULL, ELIGIBLE, NAV, MATRIX + '.csv', MATRIX + '.json', MATRIX + '.md', GAPS]
    write(P + '.json', dict(summary=summary, results=target_rows, artifacts=artifacts, limitations=limitations,
                           source_results=BASE, full79_results_ref=FULL, evidence_ref=P + '-evidence.csv',
                           request_manifest_ref=P + '-request-manifest.jsonl', owner_manual_ref=MANUAL,
                           review_ref=P + '-accuracy-review.json', sha256_ref=P + '-sha256.json'))
    report = '# Nasdaq100 最后13条直销研究\n\n'
    report += '从SOURCE_SHA已提交79行程序筛选13条；只研究这13条。S&P50021行及其他45行原字段逐值继承。\n\n'
    report += '天弘018043/018044：精确销售页列明管理人直销机构，09-18公告自09-21暂停申购/定投，当前精确页关闭，转TEMPORARY_CURRENT_EXCLUSION。022525：09-01公告自09-02恢复正数限额，09-18明确D不暂停且继续100元规则，当前精确页开放，转CURRENTLY_AVAILABLE/LIMITED_OPEN；daily100边界PARTIAL，不套用SP500的1元最低额。\n\n'
    report += '华泰柏瑞019524/019525/022664：精确产品页有直销起购10元，09-22公告将单笔/单日上限从10降至5，A/C/I合并、含定投、单基金账户。直销资格PROVEN，但正数直销可行区间冲突，三条OFFICIAL_SOURCE_CONFLICT。不能凭“正常开放”或正上限直接判可买，也不作永久不适格。原PDF有startxref/EOF解析警告；3页完整提取/渲染并目视核对，警告保留。\n\n'
    report += '广发5条：统一表完成code/类别/币种连接，购买/定投按钮disabled，但业务状态映射未证明。人民币公告标题10-12恢复后10-14再次暂停；美元最新相关标题09-10暂停。正文未读取成功，起效日及exact code范围不冒充已核实，五条STATUS_BINDING_INSUFFICIENT。宝盈2条：当前DNS/TCP正常，A的TLS EOF及浏览器连接关闭；C不重复同故障host，仍TLS_OR_TRANSPORT_FAILURE。\n\n'
    report += '公告目录和产品页有界核验；附带出现的其他基金不作为本轮研究。广发产品页风险收益第三方数据不用于业务裁决。没有搜索引擎、第三方业务源、金融登录或安全绕过。\n\n'
    report += '三层裁决与人工任务如下；精确URL、需查看区块和预期字段详见Owner CSV。\n\n| share_code | direct_sales_eligibility | purchase_status | eligibility | unresolved_reason |\n|---|---|---|---|---|\n'
    report += ''.join('| ' + ' | '.join(r[k] for k in ['share_code', 'direct_sales_eligibility', 'purchase_status', 'eligibility', 'unresolved_reason']) + ' |\n' for r in target_rows)
    report += '\n```json\n' + json.dumps(summary, ensure_ascii=False, indent=2) + '\n```\n\n'
    report += 'Fresh Review及其输入SHA单独存档；本文件不自称审查已通过。完整79行、eligible、NAV均从同一结果重建。SOURCE02仍NOT_PASS。\n\n'
    report += '本轮只处理最新业务结果中的 Nasdaq100 未决精确份额。S&P500 已闭合，不再重查。所有仍需Owner人工确认的项目均提供精确官方页面和需要查看的字段，不再要求Owner自行搜索。\n'
    (D / (P + '.md')).write_bytes(report.encode('utf-8'))
    instruction = pathlib.Path(r'C:\Users\xqc\.codex\attachments\fb391c24-3f2b-4dcb-99c9-07f28c4bf7e5\已粘贴的文本.txt')
    shutil.copyfile(instruction, D / (P + '-owner-instruction.txt'))
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    build()
