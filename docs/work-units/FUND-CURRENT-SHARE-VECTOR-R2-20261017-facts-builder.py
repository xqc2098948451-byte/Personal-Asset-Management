"""Explicit, source-bound R2 research decisions. Counts are calculated downstream.

Legal category grids are adjudicated from the full prospectuses, not inferred
from the number of prior codes. Unmatched legal categories remain visible.
"""
import importlib.util
import json
import re
from pathlib import Path

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('r2_research',HERE/'FUND-CURRENT-SHARE-VECTOR-R2-20261017-research.py')
U=importlib.util.module_from_spec(spec);spec.loader.exec_module(U)

def build():
    R=U.records();old=U.rows('FUND-FINAL-OTC-TARGET-SHARES-20261017.csv');idx=U.document_index(R)
    legal={r['parents'][0]:r for r in R.values() if r['role'] in ['LATEST_EID_PROSPECTUS_VIEW','CURRENT_DIRECTORY_LATEST_PROSPECTUS','CURRENT_FULL_PROSPECTUS']}
    legal['018966']=R['A0046']
    parents=sorted({s['parent_primary_code'] for s in old})
    # Current legal settings read independently for every parent; these lists are
    # legal class/currency slots, not code-generated guesses or active-share counts.
    grids={
      '000834':['A:CNY','C:CNY'], '007721':['A:CNY','C:CNY','D:CNY'],
      '015299':['A:CNY','C:CNY','A:USD:SPOT'],
      '016055':['A:CNY','A:USD:SPOT','C:CNY','C:USD:SPOT','I:CNY'],
      '016452':['A:CNY','C:CNY','I:CNY'],
      '016532':['A:CNY','C:CNY','A:USD:SPOT','C:USD:SPOT','I:CNY'],
      '017028':['A:CNY','C:CNY','A:USD:SPOT','C:USD:SPOT'],
      '017641':['A:CNY','C:CNY','UNLETTERED_USD_CASH:USD:CASH','UNLETTERED_USD_SPOT:USD:SPOT'],
      '018043':['A:CNY','C:CNY','D:CNY'], '018064':['A:CNY','C:CNY','A:USD:SPOT'],
      '018966':['A:CNY','C:CNY','E:CNY','美元现汇:USD:SPOT','美元现钞:USD:CASH'],
      '019172':['A:CNY','C:CNY','A:USD:SPOT','C:USD:SPOT'],
      '019441':['A:CNY','C:CNY'], '019524':['A:CNY','C:CNY','I:CNY'],
      '019547':['A:CNY','C:CNY'], '019736':['A:CNY','C:CNY','A:USD:SPOT','C:USD:SPOT'],
      '040046':['A:CNY','C:CNY','A:USD:CASH','A:USD:SPOT'],
      '050025':['A:CNY','C:CNY','E:CNY','A:USD:SPOT','C:USD:SPOT'],
      '160213':['UNLABELLED_IN_DATED_SUMMARY:CNY'],
      '161125':['A:CNY','C:CNY','A:USD:SPOT','C:USD:SPOT'],
      '161130':['A:CNY','C:CNY','A:USD:SPOT','C:USD:SPOT'],
      '270042':['A:CNY','C:CNY','F:CNY','A:USD:SPOT','C:USD:SPOT'],
      '539001':['A:CNY','C:CNY','D:CNY','A:USD:SPOT','C:USD:SPOT']}
    # Distinct explicit legal clauses; no blanket "all categories reconciled" label.
    selectors={
      '000834':r'基金份额类别', '007721':r'分为A类、C类和D类|A类、C类和D类|称为D类',
      '015299':r'本基金C类基金份额目前暂不开通美元销售',
      '016055':r'基金份额类别', '016452':r'本基金.{0,100}A类.{0,100}C类.{0,100}I类|C类和I类基金份额',
      '016532':r'以上各类基金份额类别', '017028':r'本基金.{0,80}人民币销售和美元销售|基金份额类别',
      '017641':r'基金份额类别|基金份额的类别|人民币A类',
      '018043':r'本基金基金份额分为A类、C类和D类',
      '018064':r'本基金C类基金份额目前暂不开通美元销售',
      '018966':r'基金份额类别|基金份额分类', '019172':r'基金份额类别|人民币A类',
      '019441':r'本基金分为A类和C类基金份额', '019524':r'本基金A类、C类、I类基金份额分别设置基金代码',
      '019547':r'基金份额类别', '019736':r'本基金对A类人民币份额、A类美元份额、C类人民币份额、C类美元份额',
      '040046':r'除经基金管理人另行公告，C类基金份额目前仅设置人民币份额',
      '050025':r'基金份额分类|基金份额类别|基金份额的类别',
      '160213':r'本基金采取|本基金采用|基金份额的申购与赎回',
      '161125':r'每类基金份额的具体规定详见下表', '161130':r'基金份额类别|每类基金份额的具体规定详见下表',
      '270042':r'基金份额类别', '539001':r'基金份额类别'}
    facts=dict(date_semantics={
      'effective_from_exact':'First legal commencement of the continuous exact-code/class-currency lineage when explicitly supported; a parent inception date alone is insufficient. Later renaming, A designation or ETF transformation is recorded separately.',
      'effective_from_upper_bound':'Earliest positively obtained dated legal/class record in this bounded investigation; not asserted to be the first document ever published. It is never substituted into effective_from_exact.',
      'current_active':'Current operative share identity. Explicit future/unlaunched variants and uncertain launch states are separate from currently existing shares. Purchase suspensions and zero balances do not terminate a share.',
      'closure':'Any unknown current category, code, active status or official conflict prevents current closure. Known current vectors with only historical inception gaps use CLOSED_CURRENT_BUT_HISTORY_PARTIAL.'},
      discovered_exact_share_attributes={'015518':dict(official_share_name='华夏纳斯达克100ETF发起式联接（QDII）A（美元现汇）',share_class='A',currency='USD',currency_form='SPOT')},
      exact_share_reconciliation={},effective_dates={},parents={},additional_legal_share_records=[])
    all_rows=old+[dict(parent_primary_code='015299',share_code='015518',share_class='A',currency='USD',currency_form='SPOT')]
    for s in all_rows:
        code=s['share_code'];c=s['currency'];form='RMB' if c=='CNY' else s['currency_form']
        if c=='USD' and form=='UNRESOLVED':form='SPOT' # Explicit Bosera current prospectus: USD spot, no cash class.
        slot=s['share_class']+':'+c+(':'+form if c=='USD' else '')
        assert slot in grids[s['parent_primary_code']],(code,slot)
        facts['exact_share_reconciliation'][code]=dict(share_class=s['share_class'],currency=c,currency_form=form,legal_slot=slot)
        # Each exact code receives its own dated bound and search history, including
        # all previously unresolved dates; common documents may support multiple explicit codes.
        bounds=[]
        for r in R.values():
            for e in U.data(r).get('aaData',[]):
                if str(e.get('classificationCode',''))==code and e.get('reportSendDate'):
                    bounds.append((e['reportSendDate'],r,'aaData classificationCode='+code))
        bound,r,loc=min(bounds,key=lambda x:x[0]) if bounds else ('UNKNOWN',None,'')
        facts['effective_dates'][code]=dict(effective_from_exact='UNKNOWN',effective_from_upper_bound=bound,
            effective_date_status='UPPER_BOUND_ONLY' if bounds else 'UNRESOLVED',effective_to='UNKNOWN_NO_TERMINATION_OBSERVED',
            date_evidence=[U.proof(r,loc+' / reportSendDate='+bound,'Exact code appears in dated official legal-summary filing; upper bound only')] if bounds else [],
            date_searches=[r['request_id'] for r in R.values() if s['parent_primary_code'] in r['parents'] and
                r['role'] in ['INITIAL_YEAR_LEGAL_DIRECTORY','INITIAL_SHARE_CLASS_DOCUMENT','HISTORICAL_CLASS_DATE_DOCUMENT','CLASS_ADDITION_YEAR_DIRECTORY','CLASS_ADDITION_DOCUMENT','TARGETED_CLASS_DATE_DIRECTORY','TARGETED_DATE_DOCUMENT','SENTINEL_HISTORY_DIRECTORY']],
            date_gap='Exact independent class inception not yet proven; upper bound does not resolve this history gap.')

    def exact(codes,date,rid,locator,note=''):
        r=R[rid];t=U.compact(r)
        for code in codes:
            d=facts['effective_dates'][code];d.update(effective_from_exact=date,effective_from_upper_bound=date,
                effective_date_status='EXACT',date_gap='',date_source_strength='LEVEL_1_EXPLICIT_ADDITION' if r['role']=='CLASS_ADDITION_DOCUMENT' else 'LEVEL_2_EXPLICIT_LEGAL_COMMENCEMENT')
            d['date_evidence']=[U.proof(r,locator,'Explicit class commencement; '+note)]
            if rid not in d['date_searches']:d['date_searches'].append(rid)

    initial=[
      (['000834'],'2014-11-13','R0098'),(['007721','007722'],'2019-09-24','R0099'),
      (['015299','015300'],'2022-04-14','R0085'),(['016452','016453'],'2022-11-29','R0100'),
      (['016532','016533','016534','016535'],'2022-09-15','R0101'),
      (['017028','017030'],'2022-11-02','R0102'),(['017641','017642','017643'],'2023-04-06','R0103'),
      (['018043','018044'],'2023-04-11','R0104'),(['018064','018065'],'2023-05-10','R0105'),
      (['018966','018967','018968','018969'],'2023-08-02','R0106'),
      (['019172','019173','019174','019175'],'2023-09-25','R0107'),
      (['019441','019442'],'2023-09-27','R0108'),(['019524','019525'],'2023-10-19','R0109'),
      (['019547','019548'],'2023-11-29','R0110'),(['019736','019737'],'2024-03-22','R0083'),
      (['270042'],'2012-08-15','R0114')]
    for codes,date,rid in initial:
        exact(codes,date,rid,'Initial contract-effectiveness announcement / own listed class/currency allocation table; read with original dated class registration and current exact identity',
              'Only the initial classes actually listed are covered; later classes/currencies are excluded.')
    # Bosera's current product table gives dates per named exact class, rather than a parent-only date.
    for code,date in {'050025':'2012-06-14','006075':'2018-06-07','013425':'2021-09-07','013499':'2021-09-07','018738':'2023-07-04','016055':'2022-07-26','016056':'2022-07-26','016057':'2022-07-26','016058':'2022-07-26','024237':'2025-05-12'}.items():
        r=next((r for r in R.values() if '/fund/'+code in r['url'] and r['HTTP_status']==200 and 'bosera.com' in r['url']),None)
        year,month,day=date.split('-')
        assert r and (date in U.text(r) or re.search(year+r'年0?'+str(int(month))+r'月0?'+str(int(day))+r'日',U.compact(r))),code
        exact([code],date,r['request_id'],'Own exact class product / 成立日期='+date)
    exact(['160213'],'2010-04-29','A0176','Section 8 / original sole share contract effective date; complete current enumeration is separately UNRESOLVED')
    exact(['021773'],'2024-07-03','A0046','Important notice: 自2024年7月3日起本基金增设人民币E类基金份额')
    exact(['023422'],'2025-02-12','R0127','PDF page 1: 自2025年2月12日起增加D类人民币基金份额（基金代码：023422）')
    for codes,date,rid in [(['022523'],'2024-11-01','R0132'),(['019305'],'2023-09-01','R0134'),(['022525'],'2024-11-01','R0135'),(['012860','012861'],'2021-07-19','R0136'),(['012870','012871'],'2021-07-23','R0137'),(['006479','006480'],'2018-10-25','R0138')]:
        exact(codes,date,rid,'Own added-class exact code table and explicit effective date in the addition announcement')
    exact(['021000'],'2024-03-19','R0148','Own I summary, exact code 021000 and explicit note: 自2024年3月19日起，本基金增加I类基金份额')
    exact(['021838'],'2024-07-18','R0150','Own I-RMB summary, exact code 021838 and explicit note: I人民币自2024年7月18日起生效; publication day July 17 is not substituted')
    exact(['022664'],'2024-11-26','R0152','Own I summary: subordinate code 022664, class-specific reported contract commencement 2024-11-26; parent original 2023-10-19 is distinct')
    exact(['021778'],'2024-08-14','R0153','Own F exact code table and explicit note: 自2024年8月14日起增设F类基金份额; announcement publication August 12 is not substituted')
    # Original currency-specific offering codes + actual original commencement,
    # followed by explicit later renaming/continuity, rather than borrowing a
    # parent date for a currency that was introduced later.
    for codes,date,legal_rid,offering_rid in [(['040046','040047','040048'],'2013-08-02','A0174','R0111'),
                                           (['161125','003718'],'2016-12-02','R0020','R0112'),
                                           (['161130','003722'],'2017-06-23','R0037','R0113')]:
        exact(codes,date,legal_rid,'Original contract effectiveness and original currency-specific offering/code evidence; preserve continuous code lineage across later A-designation or ETF transformation',
              'This is continuous share-code inception, not the later legal-name/A-label effective date.')
        for code in codes:
            assert code in U.compact(R[offering_rid]),code
            facts['effective_dates'][code]['date_evidence'].append(U.proof(R[offering_rid],'Own original offering exact code/currency table','The relevant code and currency were in the original offering, not inferred from the parent date'))
            facts['effective_dates'][code]['lineage_note']='Original code/currency inception is separate from later A-label assignment, legal-name or ETF transformation.'
    for code in ['161125','003718']:
        facts['effective_dates'][code]['current_class_designation_effective_from']='2021-07-19'
        facts['effective_dates'][code]['date_evidence'].append(U.proof(R['R0136'],'Addition/renaming exact code table','Original same codes became A when C was added'))
    for code in ['161130','003722']:
        facts['effective_dates'][code]['current_class_designation_effective_from']='2021-07-23'
        facts['effective_dates'][code]['date_evidence'].append(U.proof(R['R0137'],'Addition/renaming exact code table','Original same codes became A when C was added'))
    facts['effective_dates']['017641']['current_class_designation_effective_from']='2023-09-01'
    facts['effective_dates']['017641']['date_evidence'].append(U.proof(R['R0134'],'Original RMB code 017641 renamed A; new C code 019305','Continuous old code is not a newly created share'))
    # Positive older documents improve bounds without pretending they specify an exact inception.
    for codes,date,rid,loc in [(['015518'],'2022-04-20','R0087','Own exact USD-spot A code 015518 product summary, publication 2022-04-20'),
                              (['012751','012752','012753'],'2021-10-14','R0156','Own exact code/currency activation table, first announced business date; no assertion that activation equals class creation'),
                              (['539001'],'2021-09-22','R0157','Existing same-code predecessor transformed to the current Nasdaq identity on this date; original code inception not fixed'),
                              (['021000'],'2024-03-28','R0133','Own code 021000 in current-at-date contract amendment; this is a fee amendment date, not an I-class launch date')]:
        for code in codes:
            d=facts['effective_dates'][code]
            if d['effective_date_status']!='EXACT' and date<d['effective_from_upper_bound']:
                d['effective_from_upper_bound']=date;d['date_evidence']=[U.proof(R[rid],loc,'Positive older existence bound only; no exact inception inference')]
    facts['effective_dates']['015518']['operational_launch_date']='2022-04-21'
    facts['effective_dates']['015518']['date_evidence'].append(U.proof(R['R0086'],'Own exact code 015518 USD spot / first operational date April 21','Operational opening is not substituted for exact legal class inception'))
    facts['effective_dates']['539001']['current_parent_identity_effective_from_exact']='2021-09-22'

    # Legal class signals with no proven current operative identity are retained,
    # including code-proven but launch/status-unresolved BaoYing USD classes.
    for cls,code in [('A','019738'),('C','019739')]:
        facts['additional_legal_share_records'].append(dict(parent_code='019736',observed_share_name='宝盈纳斯达克100指数发起（QDII）'+cls+'美元现汇',share_code=code,share_class=cls,currency='USD',currency_form='SPOT',
          share_existence_status='SHARE_EXISTENCE_PROVEN_LEGAL_SETTING',share_code_status='SHARE_CODE_PROVEN',current_active='UNKNOWN',current_status='CURRENT_STATUS_UNRESOLVED',
          effective_from_exact='UNKNOWN',effective_from_upper_bound='UNKNOWN',effective_date_status='UNRESOLVED',effective_to='UNKNOWN',
          note='R0084 original offering explicitly assigns this code but excludes USD from that initial offering; A0173 current prospectus explicitly retains A/C USD spot settings. Current operative activation/nonactivation and independent commencement remain unresolved. No zero-balance or missing-summary negative inference.',
          evidence=[U.proof(R['R0084'],'PDF pages 1/6 exact code/name table; initial RMB-only offering qualification','Exact USD code and legal category; initial launch was not proved'),U.proof(R['A0173'],'Fund raising / nine, category settings','Current law specifies A/C USD spot; activation gap retained')]))
    for cls in ['A','C']:
        facts['additional_legal_share_records'].append(dict(parent_code='017028',observed_share_name=cls+'类美元现汇份额',share_code='',share_class=cls,currency='USD',currency_form='SPOT',
          share_existence_status='SHARE_EXISTENCE_PROVEN_LEGAL_SETTING',share_code_status='SHARE_CODE_UNRESOLVED',current_active='UNKNOWN',current_status='CURRENT_STATUS_UNRESOLVED',
          effective_from_exact='UNKNOWN',effective_from_upper_bound='UNKNOWN',effective_date_status='UNRESOLVED',effective_to='UNKNOWN',
          note='Current prospectus legally sets A/C USD spot but the original offering did not open USD. Neither activation nor exact USD code is established by current RMB-only observations; never guess the adjacent codes.',
          evidence=[U.proof(R['A0165'],'Fund raising share currencies; original no-USD offering clause','Legal USD signal retained'),U.proof(R['R0131'],'Original offering currency/class settings','Historical offering is not current nonactivation proof')]))

    for p in parents:
        r=legal[p];codes=[s['share_code'] for s in all_rows if s['parent_primary_code']==p]
        q=U.quote_at(r,selectors[p],before=35,after=650)
        proof=[U.proof(r,'Own prospectus category/settings section (whitespace-normalized exact excerpt below)','Explicit current legal category grid; qualifications must be read with the full section',q)]
        qualified=[];gaps=[]
        if p=='016055':
            for label in ['A美元现汇','C美元现汇']:
                proof.append(U.proof(r,'Own prospectus / updated-document list / exact official product-summary title',
                    'USD spot form is explicitly named in the A/C product-summary titles, read with the unique current class/code table',U.quote_at(r,label,before=60,after=45)))
        if p in ['015299','018064']:
            qualified.append(dict(signal='C USD',disposition='EXPLICIT_CURRENT_NOT_OPENED_FUTURE_CONDITIONAL',evidence=U.proof(r,'Offering / currency paragraph','Current law expressly says C USD sales are not opened; future opening requires announcement',U.quote_at(r,'本基金C类基金份额目前暂不开通美元销售',after=75))))
        if p=='040046':
            qualified.append(dict(signal='C USD cash/spot',disposition='EXPLICIT_CURRENT_C_ONLY_RMB',evidence=U.proof(r,'Subscription section six, before fee table (category qualification only)','The specific current C-only-RMB clause qualifies the broad definition',U.quote_at(r,'除经基金管理人另行公告，C类基金份额目前仅设置人民币份额',after=0))))
        if p=='539001':
            qualified.append(dict(signal='D USD spot',disposition='SPECIFIC_D_ADDITION_ONLY_RMB',evidence=U.proof(R['R0127'],'PDF page 1','The specific D-creation clause limits D to RMB; complete subsequent change directory is checked',U.quote_at(R['R0127'],'本次新增的D类基金份额仅设置人民币份额',after=0))))
            proof.append(qualified[-1]['evidence'])
        if p=='019736':gaps.append('Current operative status and independent effective date of exact legally assigned USD codes 019738/019739 remain unresolved. HTTPS TLS failure R0001; public HTTP root R0162 succeeded but its actual product directory R0163 returned HTTP403 and stopped the host. No access bypass or negative inference.')
        if p=='017028':gaps.append('Legally specified A/C USD spot: current activation/nonactivation and exact codes unresolved; two explicit legal records retained.')
        if p=='160213':gaps.append('Current single-code catalog and sole original legal schedule are corroborative, but no explicit exhaustive current category statement fixed; absence of other search hits is not closure.')
        date_partial=any(facts['effective_dates'][c]['effective_date_status']!='EXACT' for c in codes)
        status='UNRESOLVED' if gaps else ('CLOSED_CURRENT_BUT_HISTORY_PARTIAL' if date_partial else 'CLOSED_EXACT')
        basis='UNRESOLVED' if gaps else ('MULTI_DOCUMENT_COMPLETE_ENUMERATION' if p in ['539001','040046','015299','018064'] else 'CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION')
        chain=[x for x in R.values() if x['parents']==[p] and x['role'] in ['CURRENT_CHANGE_CHAIN_DIRECTORY','CURRENT_CHANGE_CHAIN_DIRECTORY_PAGE']]
        entries=[e for x in chain for e in U.data(x).get('aaData',[])];total=U.data(next(x for x in chain if x['role']=='CURRENT_CHANGE_CHAIN_DIRECTORY')).get('iTotalRecords')
        assert len(entries)==total and len({e['uploadInfoId'] for e in entries})==total,(p,len(entries),total)
        # Current target identity uses the own investment/definition section, not unrelated fund menus.
        t=U.compact(r);wanted='SP500' if next(s for s in old if s['parent_primary_code']==p)['target_index']=='SP500' else 'NASDAQ100'
        term=r'标普500|标准普尔500|S&P500' if wanted=='SP500' else r'纳斯达克100|Nasdaq.?100|NASDAQ.?100'
        matches=list(re.finditer(r'(?:标的指数|目标指数|业绩比较基准).{0,80}(?:'+term+')',t,re.I))
        target_quote=t[matches[0].start():matches[0].end()+90] if matches else ''
        assert target_quote,(p,wanted)
        etf=re.search(r'本基金的目标ETF为.{0,250}',t) or re.search(r'目标ETF[：:]指?.{0,400}',t)
        facts['parents'][p]=dict(parent_code=p,official_parent_name=next(s['official_parent_name'] for s in old if s['parent_primary_code']==p),
          enumeration_document_type='CURRENT_PROSPECTUS',enumeration_document_date=U.document_date(r,idx),enumeration_effective_date='LATEST_CURRENT_LEGAL_VERSION; EXACT_VERSION_EFFECTIVE_DAY_NOT_SEPARATELY_STATED',
          enumeration_source_url=r['url'],enumeration_hash=r['body_sha256'],all_current_share_classes=grids[p],all_current_share_codes=codes,
          all_current_currencies=sorted({x.split(':')[1] for x in grids[p]}),historical_terminated_shares=[],
          completeness_basis=basis,PARENT_SHARE_VECTOR_STATUS=status,proof=proof,qualified_extra_signals=qualified,unresolved_gaps=gaps,
          current_share_code_list_is_exhaustive=not gaps,
          unresolved_legal_share_signals=[s for s in facts['additional_legal_share_records'] if s['parent_code']==p],
          change_chain=dict(start='2025-01-01',end='2026-10-17',request_ids=[x['request_id'] for x in chain],total_records=total,records_verified=len(entries),pagination_complete=True,
                            meaning='Explicit current legal grid plus all returned date-bounded subsequent changes; directory absence alone is never the legal completeness basis.'),
          target_index=wanted,target_index_evidence=U.proof(r,'Own index definition / investment objective / benchmark','Current named target index matches the fixed target family',target_quote),
          current_target_etf_statement=etf[0] if etf and next(s['product_form'] for s in old if s['parent_primary_code']==p)=='ETF_FEEDER' else 'NOT_APPLICABLE_OR_SEPARATE_ETF_NAME_LOCATOR_UNRESOLVED',current_target_etf_code_status='EXPLICIT_NAME_READ; EXACT_CODE_ONLY_IF_SEPARATELY_BOUND; HISTORICAL_CODE_NOT_REWRITTEN',
          current_target_identity_status='NO_CURRENT_INDEX_FAMILY_DRIFT_OBSERVED',current_history_partial=date_partial)
    path=U.D/(U.P+'-research-facts.json');path.write_text(json.dumps(facts,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'parent_facts':len(facts['parents']),'per_code_date_investigations':len(facts['effective_dates']),'additional_legal_records':len(facts['additional_legal_share_records'])},ensure_ascii=False))
    return facts

if __name__=='__main__':build()
