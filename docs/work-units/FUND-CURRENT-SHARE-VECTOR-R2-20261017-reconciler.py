"""Emit R2 research artifacts and conservation totals; no business/runtime admission."""
import importlib.util
import json
from collections import Counter
from pathlib import Path

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('r2_research',HERE/'FUND-CURRENT-SHARE-VECTOR-R2-20261017-research.py')
U=importlib.util.module_from_spec(spec);spec.loader.exec_module(U)

def reconcile():
    c=U.read(U.P+'-classified.json');R=U.records();old=U.rows('FUND-FINAL-OTC-TARGET-SHARES-20261017.csv')
    universe=U.rows('FUND-FINAL-UNIVERSE-20260630-R2.csv')
    fixed=[r for r in universe if r['is_otc_target'].lower()=='true']
    assert {r['primary_code'] for r in fixed}==set(c['original_parent_set'])
    assert len(universe)==14170 and len(old)==len({s['share_code'] for s in old})
    # Actually read the other source inputs; their counts/provenance remain source facts.
    matrix=U.rows('FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261017.csv')
    gaps=U.rows('FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261017.csv')
    U.read('FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261017.json')
    (U.D/'FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261017.md').read_text('utf-8')
    shares=c['shares'];extra=c['additional_legal_share_records'];parents=c['parent_research']
    active=[s for s in shares if s['current_status']=='CURRENT_ACTIVE_SHARE']
    pc=Counter(p['PARENT_SHARE_VECTOR_STATUS'] for p in parents.values())
    dc=Counter(s['effective_date_status'] for s in active)
    new_requests=[r for r in R.values() if r['provenance']=='R2_NEW_REQUEST']
    summary=dict(TARGET_PARENT_FUNDS=len(fixed),SP500_PARENT=sum(r['is_sp500'].lower()=='true' for r in fixed),
       NASDAQ100_PARENT=sum(r['is_nasdaq100'].lower()=='true' for r in fixed),PRIOR_KNOWN_SHARES=len(old),
       CURRENT_ACTIVE_EXACT_SHARES=len(active),NEWLY_DISCOVERED_CURRENT_SHARES=sum(not s['prior_known_share'] for s in active),
       TERMINATED_PRIOR_SHARES=sum(s['current_status']=='CURRENT_TERMINATED_SHARE' and s['prior_known_share'] for s in shares),
       SHARE_IDENTITY_CONFLICTS=sum(s['current_status']=='CURRENT_IDENTITY_CONFLICT' for s in shares),
       PARENTS_CLOSED_EXACT=pc['CLOSED_EXACT'],PARENTS_CLOSED_CURRENT_HISTORY_PARTIAL=pc['CLOSED_CURRENT_BUT_HISTORY_PARTIAL'],
       PARENTS_UNRESOLVED=pc['UNRESOLVED'],SHARES_WITH_EXACT_EFFECTIVE_FROM=dc['EXACT'],
       SHARES_WITH_EFFECTIVE_DATE_UPPER_BOUND_ONLY=dc['UPPER_BOUND_ONLY'],SHARES_WITH_EFFECTIVE_DATE_UNRESOLVED=dc['UNRESOLVED'],
       DATE_STATISTICS_DENOMINATOR='CONFIRMED_CURRENT_ACTIVE_EXACT_SHARES_ONLY',
       ADDITIONAL_LEGAL_SHARE_RECORDS=len(extra),ADDITIONAL_EXACT_CODES_CURRENT_STATUS_UNRESOLVED=sum(bool(s['share_code']) for s in extra),
       LEGAL_SHARE_RECORDS_CODE_UNRESOLVED=sum(not s['share_code'] for s in extra),ADDITIONAL_LEGAL_RECORDS_DATE_UNRESOLVED=sum(s['effective_date_status']=='UNRESOLVED' for s in extra),
       CURRENT_TARGET_IDENTITY_DRIFT=0,CURRENT_TARGET_IDENTITY_DRIFT_SCOPE='No current index-family drift observed in all 23 own legal documents; current ETF names/statements retained, historical exact ETF codes are not claimed freshly revalidated.',
       COMPLETE_CURRENT_SHARE_VECTOR='UNRESOLVED' if pc['UNRESOLVED'] else 'CLOSED',
       PHASE_B_INPUT_IDENTITY_SUFFICIENT='NO',PHASE_B_READINESS='NOT_READY',PHASE_B_STATUS='NOT_PERFORMED',
       INDEPENDENT_ACCURACY_REVIEW='PENDING_FRESH_REVIEW',CANDIDATE_APPROVAL_STATUS='UNREVIEWED_CANDIDATE',
       NETWORK_REQUESTS=len(new_requests),FAILURES=sum(r['HTTP_status'] is None or r['HTTP_status']>=400 for r in new_requests),
       EMPTY_HTTP_200_BODIES=sum(r['HTTP_status']==200 and r.get('bytes')==0 for r in new_requests),
       HTTP_REDIRECTS=sum(r['HTTP_status'] in [301,302,303,307,308] for r in new_requests),
       REUSED_R1_REQUEST_RECEIPTS=sum(r['provenance']=='REUSED_REJECTED_R1_RAW_ONLY' for r in R.values()),
       RETRIES=sum(r['retry'] for r in new_requests),THIRD_PARTY_SOURCES_USED=0,FINANCIAL_LOGIN_USED='NO')
    sentinels={}
    for p in ['019736','040046','015299']:
        cur=[dict(share_code=s['share_code'],share_class=s['share_class'],currency=s['currency'],currency_form=s['currency_form'],
                  official_share_name=s['official_share_name'],current_active=s['current_active'],effective_from_exact=s['effective_from_exact'],
                  effective_from_upper_bound=s['effective_from_upper_bound'],effective_date_status=s['effective_date_status']) for s in shares if s['parent_code']==p]
        cur.extend(s for s in extra if s['parent_code']==p)
        key='015518_REVIEW' if p=='015299' else p+'_REVIEW'
        sentinels[key]=dict(parent_code=p,CURRENT_SHARE_VECTOR=cur,
          USD_SHARE_STATUS='EXACT_CODES_019738_019739_PROVEN_CURRENT_ACTIVE_UNRESOLVED' if p=='019736' else
                           'A_CASH_040047_A_SPOT_040048_CURRENT; C_ONLY_RMB_BY_EXPLICIT_CURRENT_LEGAL_CLAUSE' if p=='040046' else
                           'A_USD_SPOT_015518_PROVEN; C_USD_EXPLICITLY_NOT_OPENED_IN_CURRENT_LAW',
          COMPLETENESS=parents[p]['PARENT_SHARE_VECTOR_STATUS'])
        if p=='015299':sentinels[key].update(USD_SPOT_SHARE='PROVEN',EXACT_CODE='015518')
    out=dict(work_unit='FUND_CURRENT_SHARE_VECTOR_PHASE_A_REVISION_2',source_main_sha='a949d88ca81d8994a033aa795a80c85876ac7181',
      source_freeze_sha=U.BASE,rejected_r1_reference_sha=U.REJECTED,
      authority='R1 is rejected and used only for raw reference material. Source inputs and all R2 decisions are independently reconciled.',
      current_check_window=dict(first_reused_capture=min(r['request_start'] for r in R.values()),last_r2_capture=max(r['request_end'] for r in new_requests),
                                per_share_observation_time='Use each identity evidence retrieved_at; later R2 captures do not silently refresh an earlier page.'),
      summary=summary,source_input_counts=dict(universe=len(universe),matrix_rows=len(matrix),gap_rows=len(gaps)),
      date_semantics=c['date_semantics'],parents=parents,shares=shares,additional_legal_share_records=extra,sentinels=sentinels,
      current_eligible_manifest='NOT_PRODUCED_PHASE_B_PROHIBITED',nav_work='NOT_PERFORMED',source02_status='NOT_PASS')
    (U.D/(U.P+'.json')).write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n','utf-8')
    vector=[];dates=[];delta=[];evidence=[]
    def ev(parent,code,kind,items):
        for e in items:
            evidence.append(dict(evidence_id=f'E{len(evidence)+1:04d}',parent_code=parent,share_code=code,claim_kind=kind,**e))
    for s in shares:
        v={k:s[k] for k in ['parent_code','share_code','official_share_name','share_class','currency','currency_form','prior_known_share','prior_share_code','current_status','current_active','share_existence_status','share_code_status','effective_from_exact','effective_from_upper_bound','effective_date_status','effective_to']}
        v.update(record_id='CODE_'+s['share_code'],record_kind='CONFIRMED_CURRENT_EXACT_SHARE',parent_closure=parents[s['parent_code']]['PARENT_SHARE_VECTOR_STATUS'])
        vector.append(v)
        dates.append(dict(record_id=v['record_id'],parent_code=s['parent_code'],share_code=s['share_code'],confirmed_current_active=True,
           **{k:v for k,v in s.items() if k.startswith('effective_') or k in ['date_evidence','date_searches','date_gap','date_source_strength','lineage_note','current_class_designation_effective_from','current_parent_identity_effective_from_exact','operational_launch_date']}))
        ev(s['parent_code'],s['share_code'],'CURRENT_IDENTITY',s['identity_evidence'])
        ev(s['parent_code'],s['share_code'],'CLASS_DATE',s['date_evidence'])
        old_row=next((r for r in old if r['share_code']==s['share_code']),None)
        events=['UNCHANGED_CURRENT_SHARE' if old_row else 'NEWLY_DISCOVERED_CURRENT_SHARE']
        if old_row and old_row['share_class']!=s['share_class']:events.append('SHARE_CLASS_CORRECTION')
        if old_row and old_row['currency']!=s['currency']:events.append('CURRENCY_CORRECTION')
        if old_row and old_row['currency_form']=='UNRESOLVED' and s['currency_form']!='UNRESOLVED':events.append('FORM_RESOLVED')
        events.append('EFFECTIVE_DATE_RESOLVED' if s['effective_date_status']=='EXACT' else 'EFFECTIVE_DATE_PARTIAL' if s['effective_date_status']=='UPPER_BOUND_ONLY' else 'UNRESOLVED')
        for event in events:delta.append(dict(record_id=v['record_id'],parent_code=s['parent_code'],share_code=s['share_code'],event=event,comparison_scope='SOURCE_FREEZE_ORIGINAL_78',prior_known_share=s['prior_known_share'],current_status=s['current_status']))
    for i,s in enumerate(extra,1):
        rid='LEGAL_SIGNAL_'+str(i)
        vector.append(dict(parent_code=s['parent_code'],share_code=s['share_code'],official_share_name=s['observed_share_name'],share_class=s['share_class'],currency=s['currency'],currency_form=s['currency_form'],
          prior_known_share=False,prior_share_code='',current_status=s['current_status'],current_active=s['current_active'],share_existence_status=s['share_existence_status'],share_code_status=s['share_code_status'],
          effective_from_exact=s['effective_from_exact'],effective_from_upper_bound=s['effective_from_upper_bound'],effective_date_status=s['effective_date_status'],effective_to=s['effective_to'],record_id=rid,record_kind='LEGAL_CATEGORY_CURRENT_STATUS_UNRESOLVED',parent_closure='UNRESOLVED'))
        dates.append(dict(record_id=rid,parent_code=s['parent_code'],share_code=s['share_code'],confirmed_current_active=False,
                          **{k:v for k,v in s.items() if k.startswith('effective_')},date_evidence=s['evidence'],date_gap=s['note']))
        ev(s['parent_code'],s['share_code'],'LEGAL_EXTRA_SIGNAL',s['evidence'])
        delta.append(dict(record_id=rid,parent_code=s['parent_code'],share_code=s['share_code'],event='UNRESOLVED',comparison_scope='SOURCE_FREEZE_ORIGINAL_78',prior_known_share=False,current_status=s['current_status']))
    for p,item in parents.items():
        ev(p,'','CURRENT_ENUMERATION',item['proof'])
        ev(p,'','CURRENT_TARGET',[item['target_index_evidence']])
        for q in item['qualified_extra_signals']:ev(p,'','QUALIFIED_EXTRA_SIGNAL',[q['evidence']])
    U.csv_write(U.D/(U.P+'.csv'),vector)
    U.csv_write(U.D/(U.P+'-parent-closure.csv'),list(parents.values()))
    # Date records have optional lineage fields; keep a deterministic union of keys.
    date_fields=list(dict.fromkeys(k for d in dates for k in d))
    U.csv_write(U.D/(U.P+'-effective-dates.csv'),[{k:d.get(k,'') for k in date_fields} for d in dates],date_fields)
    U.csv_write(U.D/(U.P+'-delta.csv'),delta)
    U.csv_write(U.D/(U.P+'-evidence.csv'),evidence)
    (U.D/(U.P+'-sentinels.json')).write_text(json.dumps(sentinels,ensure_ascii=False,indent=2)+'\n','utf-8')
    md=['# Phase A R2 current share vector — unreviewed candidate','',
      '**Complete current share vector remains UNRESOLVED. Phase B is NOT_PERFORMED and readiness is NOT_READY.**','',
      'R1 is rejected reference evidence only. No R1 candidate summary is used as an input ceiling. All 78 inherited records remain intact, and class directories plus legal sections are independently reconciled.','',
      '## Recomputed counts','',*['- '+k+' = '+str(v) for k,v in summary.items()],'',
      f'The {dc["EXACT"]} exact and {dc["UPPER_BOUND_ONLY"]} upper-bound statistics apply only to the confirmed current exact share set. {len(extra)} additional legal records remain explicitly unresolved and are present in the vector, parent and date outputs. They are not silently dropped or counted as confirmed active.','',
      '## Parent completeness','', '| Parent | Current exact codes | Closure | Basis |','|---|---|---|---|']
    for p,item in parents.items():md.append('| '+p+' | '+', '.join(item['all_current_share_codes'])+' | '+item['PARENT_SHARE_VECTOR_STATUS']+' | '+item['completeness_basis']+' |')
    md+=['','## Sentinel conclusions','',
      '- 019736: current RMB A/C 019736/019737 confirmed. Original official offering assigns USD spot A=019738 and C=019739, but expressly did not offer USD initially. Current legal settings retain the USD categories; current operative activation/nonactivation is unproven. HTTPS TLS and public product-directory HTTP403 are technical gaps, not absence evidence. Parent UNRESOLVED.',
      '- 040046: RMB A 040046, RMB C 014978, USD cash A 040047 and USD spot A 040048 confirmed. The specific current legal clause says C currently only has RMB, qualifying the broad currency definition. Current vector closed; C exact historical inception remains partial.',
      '- 015518: current exact A USD SPOT, not FORM_UNRESOLVED. Its own summary and 2022 first business announcement bind the code/form. Exact independent legal inception remains unknown; positive existence bound 2022-04-20 and operational opening 2022-04-21 are separate. Parent 015299 has A/C RMB plus A USD spot; current law expressly leaves C USD unopened.',
      '- Other unresolved parents: 017028 A/C USD spot exact code and current activation unresolved; 160213 lacks an explicit exhaustive current category statement despite corroborating singleton observations.',
      '- 539001: the broad A/C/D currency definition is qualified by the specific D creation notice: D only RMB, code023422, effective2025-02-12. The complete date-bounded subsequent change directory is retained.','',
      '## Date and target interpretation','',
      'A code’s continuous inception is separated from later A designation, renaming or ETF transformation. Later class dates are never borrowed from the parent. Upper bounds are never copied into exact inception. Purchase opening dates are not automatically inception dates. Per-share evidence and searches are in the effective-dates artifact.',
      'All 23 own legal documents were checked for current index family and, when applicable, target ETF statements. No index-family drift was observed. This does not claim that every inherited exact ETF code has been freshly revalidated; current statements and this limit are explicit in each parent record.','',
      'No direct-sales eligibility, current purchase status/limit, NAV, fee calculation, adapter or scheduler work is performed. Runtime and all SOURCE01 contracts remain outside this additive research revision.','',
      'Independent review is pending. The worker does not equate history-partial closure with reviewer acceptance or Phase B admission.']
    (U.D/(U.P+'.md')).write_text('\n'.join(md)+'\n','utf-8')
    print(json.dumps(summary,ensure_ascii=False))
    return out

if __name__=='__main__':reconcile()
