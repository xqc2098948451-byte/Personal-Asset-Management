"""Record the failed Phase A gate; preserve baseline decisions, never run Phase B."""
import csv, hashlib, json, pathlib, shutil

D = pathlib.Path(__file__).resolve().parent
P = 'FUND-SP500-DIRECT-SALES-FINAL-CLOSURE-20261018'
BASE = 'FUND-CURRENT-DIRECT-SALES-ACCESS-RECOVERY-20261018-results.csv'
TARGETS = {'007721', '007722', '022523'}

def read(name):
    return json.loads((D / name).read_text('utf-8-sig'))

def write(name, value):
    (D / name).write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))

def rows(name):
    with (D / name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def csvwrite(name, data):
    fields = list(dict.fromkeys(k for row in data for k in row))
    with (D / name).open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in data:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v for k, v in row.items()})

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def counts(data):
    return {k: sum(r['eligibility'] == k for r in data) for k in ['CURRENTLY_AVAILABLE', 'TEMPORARY_CURRENT_EXCLUSION', 'INELIGIBLE', 'UNRESOLVED']}

def finalize():
    review = read(P + '-accuracy-review.json')
    assert review['verdict'] == 'FAIL', 'Only a failed review may use this finalizer'
    snapshot = D / 'evidence' / P / 'rejected-candidate'
    assert not snapshot.exists(), 'Rejected candidate must not be overwritten'
    snapshot.mkdir()
    mapping = []
    for suffix in ['.csv', '.json', '.md', '-evidence.csv', '-target-binding.csv', '-79-row-review-input.csv', '-build.py']:
        source = D / (P + suffix)
        target = snapshot / source.name
        shutil.copyfile(source, target)
        mapping.append(dict(original_path=source.relative_to(D).as_posix(), preserved_path=target.relative_to(D).as_posix(), sha256=sha(target), disposition='REJECTED_REVIEW_CANDIDATE_NOT_APPROVED_BUSINESS_RESULT'))
    write(P + '-rejected-candidate-map.json', mapping)
    candidate_evidence = rows(P + '-evidence.csv')
    for item in candidate_evidence:
        item['review_disposition'] = 'OBSERVED_SOURCE_FACT_ONLY; CURRENT_DIRECT_ROLLOUT_NOT_PROVEN'
    entry = D / 'evidence' / P / 'TH-022523-public-direct-entry.ax.txt'
    observation = read('evidence/' + P + '/TH-022523-public-direct-entry-observation.json')
    candidate_evidence.append(dict(evidence_id='SPA-022523-DIRECT-ENTRY-BLOCKER', share_code='022523', field_group='DIRECT_SALES_ELIGIBILITY', claim='Public exact direct entry redirects to login; no exact current direct rollout visible; no login performed.', source_type='MANAGER_OFFICIAL_RENDERED_PAGE', evidence_acquisition='CODEX_NORMAL_BROWSER_NO_LOGIN', official_url=observation['requested_url'], raw_path=entry.relative_to(D).as_posix(), source_sha256=sha(entry), retrieved_at=observation['observed_at'], observed_value='REDIRECT_TO_LOGIN_REQUIRED; exact_share_catalog_visible=false', review_disposition='FAIL_GATE_BLOCKER; NO_CURRENT_DIRECT_POSITIVE'))
    csvwrite(P + '-evidence.csv', candidate_evidence)

    baseline = rows(BASE)
    sp500 = [r.copy() for r in baseline if r['target_index'] == 'SP500']
    bindings = []
    blockers = []
    blocker = '公告及精确销售页证明规则覆盖，但保留尚未开通/具体上线查询例外；尚缺当前面向境内个人的管理人自有直销渠道 exact 份额已上线正证据。'
    for row in sp500:
        code = row['share_code']
        if code not in TARGETS:
            continue
        observed_status = 'LIMITED_OPEN' if code == '022523' else 'TEMPORARILY_SUSPENDED'
        row.update(phase_a_review='FAIL', phase_a_eligibility_decision='UPSTREAM_UNRESOLVED_RETAINED', phase_a_direct_sales_determination='NOT_PROVEN_CURRENT', phase_a_observed_product_purchase_status=observed_status, phase_a_current_blocker=blocker, phase_a_evidence_refs=[e['evidence_id'] for e in candidate_evidence if e['share_code'] == code], phase_a_business_promotion_approved='NO')
        binding = dict(share_code=code, share_class=row['share_class'], official_name=row['official_share_name'], direct_sales_eligibility='NOT_PROVEN_CURRENT', purchase_status=row['purchase_status'], observed_official_product_purchase_status=observed_status, eligibility='UNRESOLVED', announcement_date='2026-09-18', effective_from='2026-09-02' if code == '022523' else '2026-09-21', limit_effective_from='2026-09-02' if code == '022523' else 'NOT_APPLICABLE_WHILE_FULLY_SUSPENDED', source_url='https://cdn-thweb.tianhongjijin.com.cn/fundnotice/03dce16e9e068e8edd1a5aa6a127b3de.pdf', source_sha256='7b09d344fbdef9cb492f56bb08600585109b2a321d5f6a333c3bf0a993f707ac', exact_locator='PDF pages1-2 class/code table; current exact product overview/sales/notices; direct-entry login blocker', current_blocker=blocker, review_disposition='FAILED_CANDIDATE_NOT_PROMOTED')
        bindings.append(binding)
        blockers.append(dict(share_code=code, fund_name=row['official_share_name'], manager=row['manager_name'], exact_official_product_url=f'https://www.thfund.com.cn/fundinfo/{code}', known_official_direct_entry=f'https://etrade.thfund.com.cn/webtrade/page/fund/fundList.html?fundcode={code}', locator_authority=P+'-historical-locator-discovery.json', required_field='DIRECT_SALES_CURRENT_EXACT_SHARE_ROLLOUT', where_to_check='产品页“销售机构”存在上线查询保留条款；请Owner在其本人管理人官方直销渠道确认exact code已上线、境内个人可新增申购。网页登录入口提示交易迁往APP/微信服务号；本轮未登录。', public_entry_result='OBSERVED_LOGIN_REQUIRED' if code=='022523' else 'DETERMINISTIC_LOCATOR_NOT_VISITED', already_proven_product_status=observed_status, current_blocker=blocker))
    assert len(sp500) == 21
    assert all({k: r[k] for k in old} == old for old, r in zip([r for r in baseline if r['target_index']=='SP500'], sp500))
    csvwrite(P + '.csv', sp500)
    csvwrite(P + '-target-binding.csv', bindings)
    csvwrite(P + '-owner-followup.csv', blockers)
    csvwrite(P + '-79-row-preserved-baseline.csv', baseline)
    # The old review input keeps its name but is explicitly rejected. Canonical results use preserved baseline.
    summary = dict(RESULT='PHASE_A_REVIEW_FAILED_STOPPED_BEFORE_PHASE_B', SOURCE_SHA='0d0f0c7a8a05c87adf388e3a8152510115df6dbf', TARGET_CODES=sorted(TARGETS), SP500=counts(sp500), SP500_CURRENT_DIRECT_SALES_SCOPE='PARTIAL', PHASE_A_REVIEW='FAIL', PHASE_B_STATUS='NOT_STARTED_PHASE_A_FAIL_GATE', FULL79=counts(baseline), ALL79_ORIGINAL_FIELDS_PRESERVED=True, BUSINESS_STATE_PROMOTIONS=0, SOURCE02_STATUS='NOT_PASS', THIRD_PARTY_BUSINESS_SOURCES_USED=0, FINANCIAL_LOGIN_USED='NO', SECURITY_GUARD_BYPASS_USED='NO', COUNT_RECONCILIATION='Upstream total16 UNRESOLVED = SP5003 + NASDAQ10013. Phase B targets were not researched or generated.', NETWORK=dict(DIRECT_COLLECTOR_ATTEMPTS=8, DIRECT_HTTP200=8, DIRECT_SUCCESS=4, DIRECT_WAF=4, BROWSER_TOP_LEVEL_NAVIGATIONS=4, BROWSER_AUTOMATIC_RESOURCE_REQUESTS='NOT_EXPOSED', SEARCH_QUERIES=6, SEARCH_SNIPPETS_USED_AS_BUSINESS_EVIDENCE=0), NEXT_ACTION='OWNER_CURRENT_EXACT_DIRECT_ROLLOUT_EVIDENCE_REQUIRED_BEFORE_NEW_PHASE_A_REVIEW')
    write(P+'.json', dict(summary=summary, results=sp500, target_bindings=bindings, evidence=candidate_evidence, canonical_full79_ref=P+'-79-row-preserved-baseline.csv', rejected_candidate_map_ref=P+'-rejected-candidate-map.json', review_ref=P+'-accuracy-review.json', limitations=[blocker, 'Product-page purchase status is an observation, not approved current manager-own-direct eligibility.', 'D daily100 original wording retains its boundary qualifier; no exact daily100 execution claim.', 'No NASDAQ research, revised eligible manifest or NAV input produced after the failed gate.']))
    report = '''# S&P500 PHASE A：独立复核失败，按门禁停止

RESULT = PHASE_A_REVIEW_FAILED_STOPPED_BEFORE_PHASE_B
PHASE_A_REVIEW = FAIL
SP500_CURRENT_DIRECT_SALES_SCOPE = PARTIAL
PHASE_B_STATUS = NOT_STARTED_PHASE_A_FAIL_GATE

两份Owner提供的官方PDF已直接读取并逐页核对。007721 A、007722 C：2026-09-18公告自2026-09-21暂停申购与定投，当前精确产品页显示关闭。022523 D：未继承A/C全面暂停，当前精确页显示申购及定投开放；仍受2026-09-01公告自09-02生效的100元限制。单基金账户、单笔及单日累计、含定投；每日恰好100元边界原文有保留，不作无条件可执行认定。这些仅是已核实的产品业务观察。

最终未决原因：2025-06-03公告确实列明三个代码及销售机构/直销中心/网上直销系统规则，但排除尚未开通或暂停业务；当前精确销售页与最新招募说明书仍保留具体上线查询条款。公开直销入口跳转登录查询页，提示交易已迁往APP/微信服务号，未显示exact份额实际上线情况。未登录、未填表、未操作验证码。因此不能把一般产品“开放”提升为当前境内个人可在管理人自有直销渠道申购的证明。

独立Reviewer否决候选的PROVEN及D CURRENTLY_AVAILABLE推广。正式21行CSV保留上游原字段及UNRESOLVED判定，仅增加phase_a观察列。完整79行保留基线文件与上游原列逐值一致；被否决候选有独立快照和哈希映射，不作为已批准结果。

SP500保持AVAILABLE4 / TEMPORARY14 / INELIGIBLE0 / UNRESOLVED3。
完整79行保持AVAILABLE22 / TEMPORARY39 / INELIGIBLE2 / UNRESOLVED16。
上游16是SP5003与NASDAQ10013之和，不能称为16条NASDAQ100未决。PHASE B未开始，也未生成其清单、业务Revision、eligible或NAV input。

下一步：Owner需提供当前官方直销渠道三个exact code实际上线及个人申购范围的证据；已核实的A/C暂停和D限额事实可复用。参见owner-followup.csv中的官方入口及查看位置。SOURCE02继续NOT_PASS。没有修改生产代码，没有push或merge。
'''
    (D/(P+'.md')).write_bytes(report.encode('utf-8'))
    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    finalize()
