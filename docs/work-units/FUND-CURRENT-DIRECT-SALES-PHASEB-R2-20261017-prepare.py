"""Freeze R2 targets and classify pre-research gaps from exact Phase B artifacts."""
import collections, csv, hashlib, importlib.util, json
from pathlib import Path
D = Path(__file__).resolve().parent
P = 'FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017'
OLD = 'FUND-CURRENT-DIRECT-SALES-PHASEB-20261017'
SOURCE_SHA = 'f292a79adb8495abbe9357c5fa7ef52535eec149'
spec = importlib.util.spec_from_file_location('phaseb_common', D/(OLD+'-common.py'))
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)

def main():
    rows = c.rows(OLD+'-results.csv')
    decisions = c.read(OLD+'-decisions.json')['rows']
    unresolved = c.rows(OLD+'-unresolved.csv')
    eligible = c.rows(c.ELIG)
    assert len(rows) == len({r['share_code'] for r in rows}) == 79
    assert collections.Counter(r['eligibility'] for r in rows) == {'CURRENTLY_AVAILABLE':7,'TEMPORARY_CURRENT_EXCLUSION':23,'INELIGIBLE':2,'UNRESOLVED':47}
    assert {r['share_code'] for r in unresolved} == {r['share_code'] for r in rows if r['eligibility']=='UNRESOLVED'}
    assert {r['share_code'] for r in eligible} == {r['share_code'] for r in rows if r['eligibility']=='CURRENTLY_AVAILABLE'}
    limits = [r for r in rows if r['eligibility']=='CURRENTLY_AVAILABLE' and r['purchase_limit_resolution']=='UNRESOLVED' and float(r['purchase_limit_amount'])>0]
    assert len(limits) == 5
    inv = c.read(OLD+'-manager-inventory.json')
    domains = {r['manager_name']:r['official_domain'] for r in inv}
    enums = ['NO_CURRENT_MANAGER_STATUS_SOURCE','DIRECT_SALES_ELIGIBILITY_NOT_PROVEN','SHARE_NOT_FOUND_ON_CURRENT_STATUS_PAGE','CURRENT_OFFICIAL_SOURCE_ACCESS_FAILURE','PURCHASE_STATUS_AMBIGUOUS','PERSONAL_VS_INSTITUTIONAL_SCOPE_AMBIGUOUS','DIRECT_VS_DISTRIBUTION_CHANNEL_AMBIGUOUS','USD_OR_SPECIAL_SHARE_SCOPE_AMBIGUOUS','OFFICIAL_SOURCE_CONFLICT','OTHER']
    before=[]
    for r in unresolved:
        host=domains[r['manager_name']]
        if host in ['www.huatai-pb.com','www.thfund.com.cn','www.byfunds.com','www.gffunds.com.cn']:
            reason='CURRENT_OFFICIAL_SOURCE_ACCESS_FAILURE'
        elif host=='www.wjasset.com': reason='SHARE_NOT_FOUND_ON_CURRENT_STATUS_PAGE'
        elif host=='www.gtfund.com': reason='DIRECT_SALES_ELIGIBILITY_NOT_PROVEN'
        elif host in ['www.jsfund.cn','www.ccbfund.cn']: reason='NO_CURRENT_MANAGER_STATUS_SOURCE'
        elif host=='www.efunds.com.cn' and r['currency']=='USD': reason='USD_OR_SPECIAL_SHARE_SCOPE_AMBIGUOUS'
        else: reason='PURCHASE_STATUS_AMBIGUOUS'
        before.append(dict(share_code=r['share_code'],manager_name=r['manager_name'],target_index=r['target_index'],currency=r['currency'],primary_reason_before=reason,classification_basis=r['unresolved_reason'],original_request_ids=r['current_check_request_ids']))
    counts={k:sum(r['primary_reason_before']==k for r in before) for k in enums}
    assert sum(counts.values())==47
    c.csv_write(P+'-unresolved-reasons-before.csv', before)
    managers=[]
    for m in inv:
        us=[r for r in before if r['manager_name']==m['manager_name']]
        ls=[r for r in limits if r['manager_name']==m['manager_name']]
        if not us and not ls: continue
        managers.append(dict(manager_name=m['manager_name'],official_domain=m['official_domain'],unresolved_share_codes=[r['share_code'] for r in us],limit_scope_share_codes=[r['share_code'] for r in ls],sp500_priority=any(r['target_index']=='SP500' for r in us),primary_reasons=dict(collections.Counter(r['primary_reason_before'] for r in us)),method=('alternative official host/path discovery; stop failed host' if us and all(r['primary_reason_before']=='CURRENT_OFFICIAL_SOURCE_ACCESS_FAILURE' for r in us) else 'reuse full raw; unified status/announcement directory before exact product/legal fallback'),host_end_to_start_seconds=m['host_end_to_start_seconds']))
    managers.sort(key=lambda m:(not m['sp500_priority'],m['official_domain']))
    c.write(P+'-manager-inventory.json',managers)
    files=[OLD+'-results.csv',OLD+'-unresolved.csv',c.ELIG,OLD+'-evidence.csv',OLD+'-manager-summary.csv',c.INPUT,'../../backend/pam/market/data/source01-v1.json']
    c.write(P+'-baseline.json',dict(source_phaseb_sha=SOURCE_SHA,starting_counts=dict(collections.Counter(r['eligibility'] for r in rows)),input_rows=79,targeted_unresolved=[r['share_code'] for r in unresolved],targeted_limit_scope=[r['share_code'] for r in limits],unresolved_reason_counts_before=counts,input_hashes={f:c.sha(D/f) for f in files},target_counts_before={t:dict(collections.Counter(r['eligibility'] for r in rows if r['target_index']==t)) for t in ['SP500','NASDAQ100']},original_decisions=decisions))
    print(json.dumps(dict(input_rows=79,counts=counts,limit_targets=[r['share_code'] for r in limits],manager_groups=len(managers)),ensure_ascii=False,indent=2))
if __name__=='__main__': main()
