"""Offline adversarial tests. Synthetic fixtures never enter business outputs."""
from pathlib import Path
import hashlib,importlib.util,json,tempfile,unittest
from unittest.mock import patch

HERE=Path(__file__).parent
s=importlib.util.spec_from_file_location('eid_final',HERE/'FUND-EID-FINAL-PASS-20261016-eid-final-pass.py')
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)

def dataset(rows=(),metas=(),fund_outcome='SUCCESS',reports=None,conflict=False):
    d=m.Dataset.__new__(m.Dataset)
    d.bycode={'000000':{'cutoff_conflict':'TRUE' if conflict else 'FALSE','final_route':'TEST_ONLY'}}
    d.metadata={'000000':list(metas)};d.inherited={}
    d.queries={('000000','fund'):dict(primary_code='000000',query_kind='fund',rows=list(rows),outcome=fund_outcome,attempt_ids=['TEST_ONLY'],receipt={'source_url':'http://eid.csrc.gov.cn/fund/disclose/advanced_search_fund.do','sha256':'TEST_ONLY'})}
    if reports:d.queries[('000000','reports')]=reports
    d.legal=lambda code:(None,None,None)
    return d

FUND={'idStr':'123','shortName':'TEST_ONLY','fundType':'股票型','code':'000000'}
META={'fundId':'123','fundShortName':'TEST_ONLY','fundCode':'000000','uploadInfoId':'456'}

class DecisionTests(unittest.TestCase):
    def test_all_index_boundary_safeguards(self):self.assertEqual(m.safeguards()['boundary_and_positive_evidence_safeguards'],'PASS')
    def test_first_empty_is_insufficient(self):self.assertEqual(dataset().decision('000000')['final_eid_status'],m.INSUFF)
    def test_two_successful_empty_paths_are_no_information(self):
        d=dataset(reports={'outcome':'SUCCESS','rows':[],'reported_total':0})
        self.assertEqual(d.decision('000000')['final_eid_status'],m.NOINFO)
    def test_nonzero_report_total_never_no_information(self):
        d=dataset(reports={'outcome':'SUCCESS','rows':[],'reported_total':20})
        self.assertNotEqual(d.decision('000000')['final_eid_status'],m.NOINFO)
    def test_registry_network_failure_is_technical(self):self.assertEqual(dataset(fund_outcome='TECHNICAL_FAILURE').decision('000000')['final_eid_status'],m.TECH)
    def test_report_catalog_network_failure_is_technical(self):self.assertEqual(dataset(reports={'outcome':'TECHNICAL_FAILURE','rows':None}).decision('000000')['final_eid_status'],m.TECH)
    def test_existing_information_cannot_erase_new_query_failure(self):
        d=dataset(metas=[dict(META,fundShortName='某纯债债券')],fund_outcome='TECHNICAL_FAILURE')
        self.assertEqual(d.decision('000000')['final_eid_status'],m.TECH)
    def test_cutoff_conflict_precedes_negative_asset_type(self):
        d=dataset(rows=[dict(FUND,fundType='债券型')],metas=[dict(META,fundShortName='某纯债债券')],conflict=True)
        a=d.decision('000000');self.assertEqual((a['final_eid_status'],a['decision_reason']),(m.INSUFF,'CUTOFF_CONFLICT'))
    def test_exact_own_report_aliases_resolve_inherited_name_conflict(self):
        legal={'identity_valid':True,'period_valid':True,'post_cutoff_history':[],'name':'新正式基金名称','own_aliases':['新正式基金名称','新基金简称'],'own_history_clauses':[]}
        self.assertTrue(m.inherited_conflict_resolved(legal,{'all_official_names':json.dumps(['新正式基金名称','新基金简称'])}))
        self.assertFalse(m.inherited_conflict_resolved(legal,{'all_official_names':json.dumps(['新基金简称A'])}))
    def test_own_explicit_precutoff_rename_can_resolve_history(self):
        old='旧正式证券投资基金名称';new='新正式证券投资基金名称'
        legal={'identity_valid':True,'period_valid':True,'post_cutoff_history':[],'name':new,'own_aliases':[new],'own_history_clauses':[{'dates':['2026-05-01'],'text':'本基金于2026年5月1日由'+old+'更名为'+new}]}
        self.assertTrue(m.inherited_conflict_resolved(legal,{'all_official_names':json.dumps([old,new])}))
        legal['own_history_clauses'][0]['dates']=['2026-07-01']
        self.assertFalse(m.inherited_conflict_resolved(legal,{'all_official_names':json.dumps([old,new])}))
    def test_positive_history_after_cutoff_does_not_clear_conflict(self):
        legal={'identity_valid':True,'period_valid':True,'post_cutoff_history':['TEST_ONLY_POST_CUTOFF'],'name':'某基金','own_aliases':['某基金'],'own_history_clauses':[]}
        self.assertFalse(m.inherited_conflict_resolved(legal,{'all_official_names':json.dumps(['某基金'])}))
    def test_multiple_exact_code_fundids_are_not_silently_joined(self):
        d=dataset(rows=[FUND,dict(FUND,idStr='124')],metas=[META]);self.assertEqual(d.decision('000000')['decision_reason'],'LEGAL_NAME_CONFLICT')
    def test_inherited_conflict_does_not_accept_another_funds_body(self):
        d=dataset(rows=[FUND],metas=[META],conflict=True)
        legal=dict(primary_code='111111',identity_valid=False,period_valid=True,post_cutoff_history=[],name='TEST_ONLY_OTHER_FUND')
        d.legal=lambda code:(legal,'http://eid.csrc.gov.cn/xbrl/REPORT/HTML/TEST_ONLY.html',{})
        a=d.decision('000000');self.assertEqual(a['decision_reason'],'LEGAL_NAME_CONFLICT');self.assertNotEqual(a['official_name'],'TEST_ONLY_OTHER_FUND')
    def test_positive_asset_requires_interim_corroboration(self):
        self.assertNotEqual(dataset(rows=[dict(FUND,fundType='债券型')],metas=[META]).decision('000000')['final_eid_status'],m.NON)
        d=dataset(rows=[dict(FUND,fundType='债券型')],metas=[dict(META,fundShortName='某纯债债券')])
        self.assertEqual(d.decision('000000')['final_eid_status'],m.NON)
    def test_missing_body_resource_is_insufficient(self):
        d=dataset(rows=[FUND],metas=[META]);d.queries[('000000','body')]={'outcome':'RESOURCE_NOT_AVAILABLE'}
        self.assertEqual(d.decision('000000')['final_eid_status'],m.INSUFF)
    def test_body_transport_failure_is_technical(self):
        d=dataset(rows=[FUND],metas=[META]);d.queries[('000000','body')]={'outcome':'TECHNICAL_FAILURE'}
        self.assertEqual(d.decision('000000')['final_eid_status'],m.TECH)
    def test_recursive_target_query_failure_propagates_to_parent(self):
        d=dataset(rows=[FUND],metas=[META]);d.queries[('111111','fund')]=dict(outcome='TECHNICAL_FAILURE',rows=None,attempt_ids=['TEST_ONLY_CHILD'],receipt={'source_url':'http://eid.csrc.gov.cn/fund/disclose/advanced_search_fund.do','sha256':'TEST_ONLY'})
        legal=dict(primary_code='000000',identity_valid=True,period_valid=True,post_cutoff_history=[],name='某联接基金',fields=[dict(label='投资目标',value='投资于目标ETF。')],
            channel='PROVEN_OTC_ACCESSIBLE',target_etf_code='111111',target_etf_name='某ETF',sha256='TEST_ONLY')
        d.legal=lambda code:(legal,'http://eid.csrc.gov.cn/xbrl/REPORT/HTML/TEST_ONLY.html',{}) if code=='000000' else (None,None,None)
        self.assertEqual(d.decision('000000')['final_eid_status'],m.TECH)
    def test_benchmark_target_does_not_become_tracking_mandate(self):
        a=m.classify_legal('某普通股票型证券投资基金',[{'label':'业绩比较基准','value':'NASDAQ100指数'}])
        self.assertEqual((a['status'],a['reason']),(m.INSUFF,'BENCHMARK_ONLY'))
    def test_optional_etf_investment_is_not_own_tracking_mandate(self):
        a=m.classify_legal('某普通基金',[{'label':'投资策略','value':'本基金可以投资于跟踪NASDAQ100指数的ETF。'}])
        self.assertEqual(a['status'],m.INSUFF)
    def test_explicit_non_tracking_statement_is_not_target(self):
        a=m.classify_legal('某普通基金',[{'label':'投资目标','value':'本基金不跟踪标普500指数。'}])
        self.assertEqual(a['status'],m.INSUFF)
    def test_positive_active_mandate_with_target_benchmark_is_non_target(self):
        a=m.classify_legal('某普通股票型证券投资基金',[{'label':'投资目标','value':'自下而上精选股票，进行主动投资。'},{'label':'业绩比较基准','value':'S&P500指数'}])
        self.assertEqual(a['status'],m.NON)
    def test_observed_positive_equity_selection_and_dynamic_allocation(self):
        values=['本基金优选医疗保健行业股票。','通过行业内个股的精选实现基金资产的保值增值。','从中挑选具备卓越商业模式和较强竞争力的优质企业。','通过系统深入挖掘具有估值优势的高端制造行业上市公司股票。','对本基金资产在股票、债券、现金之间的投资比例进行动态调整。']
        for value in values:
            with self.subTest(value=value):
                a=m.classify_legal('某普通股票型证券投资基金',[{'label':'投资策略','value':value},{'label':'业绩比较基准','value':'S&P500指数'}])
                self.assertEqual((a['status'],a['reason']),(m.NON,'POSITIVE_OWN_ACTIVE_STRATEGY'))
    def test_actual_eid_discretionary_strategy_regression(self):
        d=m.Dataset()
        for code in ['000711','000751','000793','000804']:
            with self.subTest(primary_code=code):
                a=d.decision(code)
                self.assertEqual((a['final_eid_status'],a['decision_reason']),(m.NON,'POSITIVE_OWN_ACTIVE_STRATEGY'))
    def test_fof_style_list_does_not_prove_equity_selection(self):
        a=m.classify_legal('某混合型基金中基金(FOF)',[{'label':'投资策略','value':'可投资品种涵盖优选策略、股票多头等不同策略类型。'}])
        self.assertEqual(a['status'],m.INSUFF)
    def test_full_target_precedes_discretionary_stock_selection_words(self):
        a=m.classify_legal('某标普500指数证券投资基金',[{'label':'投资策略','value':'本基金跟踪标普500指数，优选股票，并对本基金资产在股票、债券、现金之间的投资比例进行动态调整。'}],channel='PROVEN_OTC_ACCESSIBLE')
        self.assertEqual(a['status'],m.SP)
    def test_theme_with_stock_type_needs_positive_active_evidence(self):self.assertEqual(m.classify_legal('某科技股票型证券投资基金')['status'],m.INSUFF)
    def test_independent_review_actual_positive_evidence_regressions(self):
        codes=set()
        def collect(value):
            if isinstance(value,dict):
                for child in value.values():collect(child)
            elif isinstance(value,list):
                for child in value:collect(child)
            elif isinstance(value,str) and len(value)==6 and value.isascii() and value.isdigit():codes.add(value)
        for suffix in ['-accuracy-review-initial-fail.json','-accuracy-review-second-fail.json','-accuracy-review-third-fail.json']:
            receipt=json.loads((HERE/('FUND-EID-FINAL-PASS-20261016'+suffix)).read_text('utf-8'))
            for finding in receipt['findings']:
                for key,value in finding.items():
                    if key.startswith('affected'):collect(value)
        self.assertGreaterEqual(len(codes),153)
        d=m.Dataset()
        for code in codes:
            with self.subTest(primary_code=code):
                a=d.decision(code);self.assertEqual(a['final_eid_status'],m.NON);self.assertTrue(a['positive_proof'] and a['evidence_hash'])
    def test_incidental_tracking_error_does_not_veto_own_active_selection(self):
        value='本基金精选个股构建组合。债券投资需考量流动性、跟踪误差。'
        self.assertEqual(m.classify_legal('某普通基金',[dict(label='投资策略',value=value)])['status'],m.NON)
    def test_fof_tracking_market_conditions_is_not_a_passive_mandate(self):
        value='本基金灵活投资于多种基金。本基金将紧密跟踪市场环境的变化，精选基金并调整资产配置。'
        self.assertEqual(m.classify_legal('某混合型基金中基金(FOF)',[dict(label='投资策略',value=value)])['status'],m.NON)
    def test_explicit_other_formal_index_names(self):
        for name in ['永赢创业板指数型发起式证券投资基金','浦银上海清算所高等级优选短期融资券指数证券投资基金','天弘新华沪港深新兴消费品牌指数证券投资基金']:
            with self.subTest(name=name):self.assertEqual(m.classify_legal(name)['status'],m.NON)
    def test_named_own_index_after_label_or_before_tracking_role(self):
        for value in ['本基金紧密跟踪标的指数---中证中航军工主题指数。','本基金指数化投资部分选择上证180指数作为跟踪目标指数，并作为业绩衡量基准。']:
            self.assertEqual(m.classify_legal('某基金',[dict(label='投资目标',value=value)])['status'],m.NON)
        self.assertEqual(m.classify_legal('某基金',[dict(label='投资目标',value='本基金的标的指数为标普500指数。')],channel='PROVEN_OTC_ACCESSIBLE')['status'],m.SP)
    def test_optional_or_child_index_role_does_not_become_own_target(self):
        values=['本基金可选择标普500指数作为跟踪目标指数。','本基金可以投资于ETF，该ETF标的指数为标普500指数。','本基金投资于将标普500指数作为标的指数的ETF。','本基金所投资基金选择标普500指数作为跟踪目标指数。']
        for value in values:
            with self.subTest(value=value):self.assertEqual(m.classify_legal('某普通基金',[dict(label='投资策略',value=value)])['status'],m.INSUFF)
    def test_formal_name_without_interim_is_usable_but_conflict_is_preserved(self):
        own=dict(primary_code='000000',name='某中证500指数证券投资基金',identity_valid=True,contract_date='2019-01-01',category='股票型',operation='开放式')
        for conflict in (False,True):
            d=dataset(rows=[FUND],conflict=conflict);d.queries[('000000','detail')]=dict(outcome='SUCCESS',receipt={'raw_path':'TEST_ONLY','sha256':'TEST_ONLY','source_url':'http://eid.csrc.gov.cn/fund/disclose/fund_detail.do'})
            with patch.object(m,'parse_detail',return_value=own):a=d.decision('000000')
            self.assertEqual(a['final_eid_status'],m.INSUFF if conflict else m.NON)
            if not conflict:self.assertEqual((a['evidence_report_id'],a['evidence_upload_info_id'],a['evidence_period']),('','',''))
        own['contract_date']='2026-07-01';d=dataset(rows=[FUND]);d.queries[('000000','detail')]=dict(outcome='SUCCESS',receipt={'raw_path':'TEST_ONLY','sha256':'TEST_ONLY','source_url':'http://eid.csrc.gov.cn/fund/disclose/fund_detail.do'})
        with patch.object(m,'parse_detail',return_value=own):a=d.decision('000000')
        self.assertEqual((a['final_eid_status'],a['decision_reason']),(m.INSUFF,'CUTOFF_CONFLICT'))
    def test_new_active_allocation_requires_positive_language(self):
        for value in ['本基金通过积极主动的资产配置获取超额收益。','本基金采用动态调整策略，在市场上涨阶段适当增加权益类资产配置比例，在市场下行周期适当降低权益类资产配置比例。']:
            self.assertEqual(m.classify_legal('某普通基金',[dict(label='投资策略',value=value)])['status'],m.NON)
        for value in ['本基金不进行主动资产配置。','本基金不是主动资产配置。','本基金并非主动资产配置。','本基金定期动态调整持仓。']:
            self.assertEqual(m.classify_legal('某普通基金',[dict(label='投资策略',value=value)])['status'],m.INSUFF)
    def test_unresolved_own_passive_index_cannot_be_overridden_by_selection_words(self):
        value='本基金紧密跟踪某全球指数。本基金精选股票构建组合。'
        self.assertEqual(m.classify_legal('某普通基金',[dict(label='投资策略',value=value)])['status'],m.INSUFF)
    def test_additional_own_selection_and_allocation_forms(self):
        values=['本基金精选具有竞争优势、成长潜力和合理估值的上市公司。','本基金选择具有领先优势、创新能力及成长潜力的上市公司进行投资。','本基金对股票进行筛选和研究精选。','本基金通过基金优选和动态调整基金资产在各大类资产类别间的比例实现目标。','本基金使用多因素选股模型构建市场中性策略。','本基金根据市场情况对大类资产比例进行动态调整。','本基金动态确定权益和固定收益类资产的配置比例。','本基金积极、主动的投资管理并主动判断市场时机。']
        for value in values:
            with self.subTest(value=value):self.assertEqual(m.classify_legal('某普通基金',[dict(label='投资策略',value=value)])['status'],m.NON)
    def test_selection_negation_optional_child_and_entity_description_are_not_own_active_proof(self):
        values=['本基金不采用选股模型。','本基金未使用选股模型。','本基金不依赖选股模型。','本基金不选择股票。','本基金不对股票进行筛选。','本基金可以投资于采用选股模型的基金。','本基金可以投资于精选股票的基金。','本基金所投资基金采用选股模型。','主动采用技术革新的行业和公司。','公司享有产品定价主动权。']
        for value in values:
            with self.subTest(value=value):self.assertEqual(m.classify_legal('某普通基金',[dict(label='投资策略',value=value)])['status'],m.INSUFF)
    def test_explicit_commodity_allocation_name_is_distinct_from_equity_theme(self):
        self.assertEqual(m.asset_identity('国泰大宗商品配置证券投资基金(LOF)'),'COMMODITY')
        self.assertEqual(m.asset_identity('某大宗商品股票型证券投资基金'),'')
    def test_macro_allocation_decisions_include_determining_ratios_and_classes(self):
        values=['本基金研究宏观经济周期，确定组合中股票、债券和现金的比例。','本基金把握宏观经济及投资市场变化，动态调整投资组合比例，自上而下配置资产。','资产配置策略采用资产配置模型，通过宏观经济和估值分析，进行股票、固定收益证券和现金等大类资产的合理配置。','本基金综合宏观经济和资产估值，选取合适的资产种类。','本基金根据宏观经济和市场政策变化进行适度动态配置。','本基金根据宏观经济、信用风险和风险预算进行合理的资产配置。','本基金依据宏观经济和经济周期不同阶段表现，在大类资产中进行配置。','通过宏观政策和经济环境研究，综合评估各类资产的风险收益，动态调整策略。']
        for value in values:
            with self.subTest(value=value):self.assertEqual(m.classify_legal('某普通基金',[dict(label='投资策略',value=value)])['status'],m.NON)
    def test_allocation_context_without_positive_decision_stays_unresolved(self):
        for value in ['本基金研究宏观经济，关注股票、债券和现金。','资产配置策略、股票投资策略、债券投资策略。','本基金的权益资产比例不低于80%。','本基金定期动态调整持仓。']:
            with self.subTest(value=value):self.assertEqual(m.classify_legal('某普通基金',[dict(label='投资策略',value=value)])['status'],m.INSUFF)
    def test_company_selection_includes_affirmative_excavation_not_opportunity_theme_alone(self):
        for value in ['本基金挖掘具有领先优势的企业。','本基金努力挖掘质地优秀且具有增长潜力的上市公司。','挖掘相关产业链优质公司。','本基金以竞争优势挖掘为核心，投资具备较高内在价值的股票并构建组合。']:
            self.assertEqual(m.classify_legal('某普通基金',[dict(label='投资目标',value=value)])['status'],m.NON)
        for value in ['本基金挖掘科技创新主题的投资机会。','本基金不挖掘股票。','本基金不甄选上市公司。','本基金所投资基金采用挖掘优质公司策略。']:
            self.assertEqual(m.classify_legal('某普通基金',[dict(label='投资目标',value=value)])['status'],m.INSUFF)
    def test_subportfolio_passive_words_do_not_veto_independent_own_active_decisions(self):
        values=['本基金采用将自上而下的资产配置与自下而上的个股选择相结合、构造被动的通胀跟踪组合与适度的主动投资相结合的策略。','本基金根据宏观经济确定股票、债券和现金的比例。本基金主题投资相匹配的股票组合，进行被动式投资。']
        for value in values:self.assertEqual(m.classify_legal('某普通基金',[dict(label='投资策略',value=value)])['status'],m.NON)
    def test_genuine_own_unknown_passive_mandate_keeps_veto(self):
        for value in ['本基金被动跟踪目标指数。本基金精选股票。','本基金旨在被动复制某未知指数。本基金精选股票。','本基金是一只被动投资产品。本基金优选股票。','本基金采用完全复制法。本基金挖掘优质上市公司。']:
            with self.subTest(value=value):self.assertEqual(m.classify_legal('某普通基金',[dict(label='投资策略',value=value)])['status'],m.INSUFF)
    def test_sector_timing_and_own_instrument_selection_are_positive_decisions(self):
        for value in ['本基金对看好的行业适当增加投资，对看淡的行业适当减少投资。','本基金通过大类资产配置，优选投资标的。','本基金采用股债轮动。']:
            self.assertEqual(m.classify_legal('某普通基金',[dict(label='投资策略',value=value)])['status'],m.NON)
    def test_fof_risk_parity_allocation_differs_from_style_and_generic_fund_quality(self):
        name='某混合型基金中基金(FOF)'
        self.assertEqual(m.classify_legal(name,[dict(label='投资目标',value='本基金通过风险平价策略进行大类资产配置，分散投资于不同风险收益特征的基金。')])['status'],m.NON)
        for value in ['本基金以积极投资风格构建与风险收益水平匹配的基金组合。','本基金投资于不同资产类别中的优质基金。','本基金使用多策略量化模型。']:
            self.assertEqual(m.classify_legal(name,[dict(label='投资目标',value=value)])['status'],m.INSUFF)
    def test_new_active_language_in_benchmark_or_child_or_optional_object_is_not_own_proof(self):
        value='本基金根据宏观经济确定股票、债券和现金的配置比例。'
        self.assertEqual(m.classify_legal('某普通基金',[dict(label='业绩比较基准',value=value)])['status'],m.INSUFF)
        for value in ['本基金可以投资于根据宏观经济确定股票、债券比例的基金。','本基金所投资基金采用股债轮动策略。','本基金不确定股票、债券和现金的配置比例。']:
            self.assertEqual(m.classify_legal('某普通基金',[dict(label='投资策略',value=value)])['status'],m.INSUFF)
    def test_observed_cutoff_conflicts_cannot_be_overridden_by_new_active_language(self):
        d=m.Dataset()
        for code in ['000894','501208']:
            with self.subTest(primary_code=code):
                a=d.decision(code);self.assertEqual((a['final_eid_status'],a['decision_reason']),(m.INSUFF,'CUTOFF_CONFLICT'))
    def test_further_actual_company_selection_cases_closed_by_the_same_rule(self):
        d=m.Dataset()
        for code in ['000996','002229','018045']:
            with self.subTest(primary_code=code):
                a=d.decision(code);self.assertEqual(a['final_eid_status'],m.NON);self.assertTrue(a['positive_proof'] and a['evidence_hash'])
    def test_bare_growth_word_does_not_become_active(self):self.assertEqual(m.classify_legal('美国成长')['status'],m.INSUFF)
    def test_plain_fof_does_not_become_active_by_absence(self):self.assertEqual(m.classify_legal('某混合型基金中基金(FOF)')['status'],m.INSUFF)
    def test_risk_or_date_fof_name_alone_needs_positive_active_strategy(self):
        for name in ['某稳健目标风险混合型基金中基金(FOF)','某养老目标日期2040混合型基金中基金(FOF)']:
            self.assertEqual(m.classify_legal(name)['status'],m.INSUFF)
    def test_negated_active_management_is_not_positive_evidence(self):
        a=m.classify_legal('某普通基金',[{'label':'投资策略','value':'本基金不进行主动管理。'}]);self.assertEqual(a['status'],m.INSUFF)
    def test_fof_index_fund_selection_is_not_own_index_mandate(self):
        a=m.classify_legal('某混合型基金中基金(FOF)',[{'label':'投资策略','value':'本基金动态调整资产配置，并精选基金。对跟踪S&P500指数的指数基金，考察跟踪误差。'}])
        self.assertEqual(a['status'],m.NON);self.assertEqual(a['family'],'ACTIVE_NON_INDEX')
    def test_positive_fof_scoring_and_selection_is_active(self):
        a=m.classify_legal('某精选混合型基金中基金(FOF)',[{'label':'投资策略','value':'从收益能力、稳定性、风险水平和管理人角度对基金进行评分做二次筛选。'},{'label':'业绩比较基准','value':'沪深300指数70%+债券指数30%'}])
        self.assertEqual(a['status'],m.NON);self.assertEqual(a['reason'],'POSITIVE_OWN_ACTIVE_STRATEGY')
    def test_etf_fof_basket_can_be_proven_active_but_designated_target_stays_protected(self):
        name='某混合型基金中基金(ETF-FOF)'
        self.assertEqual(m.classify_legal(name,[{'label':'投资策略','value':'本基金主动管理，精选基金并动态调整资产配置。'}])['status'],m.NON)
        self.assertEqual(m.classify_legal(name,[{'label':'投资目标','value':'本基金主要投资于目标ETF。'}])['status'],m.INSUFF)
    def test_underlying_index_example_is_not_promoted_to_own_target(self):
        a=m.classify_legal('某普通基金',[{'label':'投资策略','value':'可投资于跟踪NASDAQ100指数的ETF，也可选择其他基金。'}])
        self.assertEqual(a['status'],m.INSUFF)
    def test_generic_replication_phrase_does_not_invent_non_target_index(self):
        a=m.classify_legal('某基金',[{'label':'投资策略','value':'本基金采用完全复制法，即按照标的指数构建组合。'}])
        self.assertEqual(a['status'],m.INSUFF)
    def test_generic_global_index_name_does_not_resolve_an_index(self):
        self.assertEqual(m.classify_legal('某全球指数证券投资基金')['status'],m.INSUFF)
    def test_gold_stock_index_is_not_commodity_asset_class(self):
        a=m.classify_legal('某中证沪深港黄金产业股票指数证券投资基金')
        self.assertEqual(a['status'],m.NON);self.assertNotEqual(a['family'],'MUTUALLY_EXCLUSIVE_ASSET_CLASS')
    def test_explicit_shanghai_gold_and_commodity_futures_are_non_target(self):
        for name in ['广发上海金交易型开放式证券投资基金联接基金','建信易盛郑商所能源化工期货交易型开放式指数证券投资基金发起式联接基金']:
            self.assertEqual(m.classify_legal(name)['status'],m.NON)
        self.assertNotEqual(m.asset_identity('某上海金融股票指数证券投资基金'),'COMMODITY')
    def test_explicit_mainland_all_a_share_and_strategic_components_index(self):
        for name in ['建信中证A股指数增强型发起式证券投资基金','战略新兴成指交易型开放式指数证券投资基金发起式联接基金']:
            self.assertEqual(m.classify_legal(name)['status'],m.NON)
    def test_positive_discretionary_fof_phrases_observed_in_eid(self):
        for value in ['通过积极主动的投资管理，力争获取超越业绩比较基准的投资收益。','根据宏观经济、资本市场的动量因素和事件驱动做出资产动态调整决策。','通过大类资产配置，灵活投资于多种具有不同风险收益特征的基金。']:
            a=m.classify_legal('某混合型基金中基金(FOF)',[{'label':'投资目标','value':value}]);self.assertEqual(a['status'],m.NON)
    def test_passive_veto_overrides_growth_name(self):
        a=m.classify_legal('某成长股票型证券投资基金',[{'label':'投资目标','value':'本基金被动跟踪目标指数。'}])
        self.assertEqual(a['status'],m.INSUFF)
    def test_target_index_without_otc_channel_is_separate(self):self.assertEqual(m.classify_legal('某标普500ETF')['status'],m.CHANNEL)
    def test_feeder_is_target_when_own_otc_proven(self):self.assertEqual(m.classify_legal('某纳斯达克100ETF联接',channel='PROVEN_OTC_ACCESSIBLE')['status'],m.ND)
    def test_report_own_and_target_blocks_stay_separate(self):
        source='''<html><body>2026年中期报告 2026-06-30<a name="tabItem1_fundIntro"></a><table><tr><td>基金名称</td><td>某联接基金</td></tr><tr><td>基金主代码</td><td>000000</td></tr><tr><td>基金运作方式</td><td>契约型开放式</td></tr><tr><td>基金名称</td><td>某标普500ETF</td></tr><tr><td>基金主代码</td><td>159999</td></tr><tr><td>基金运作方式</td><td>交易型开放式</td></tr></table><a name="tabItem1_explain"></a><table><tr><td>投资目标</td><td>本基金投资于目标ETF。</td></tr></table></body></html>'''
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'TEST_ONLY.html';raw=source.encode();p.write_bytes(raw)
            r=m.parse_report(str(p),hashlib.sha256(raw).hexdigest(),'000000')
            self.assertTrue(r['identity_valid'] and r['period_valid']);self.assertEqual(r['name'],'某联接基金')
            self.assertEqual(r['target_etf_code'],'159999');self.assertEqual(r['channel'],'PROVEN_OTC_ACCESSIBLE')
    def test_foreign_or_unresolved_target_is_not_fuzzy_joined(self):
        a=m.classify_legal('某混合FOF',[{'label':'投资目标','value':'投资于指定目标ETF。'}]);self.assertEqual(a['status'],m.INSUFF)
    def test_cutoff_input_is_exact_git_blob(self):
        rows=m.inputs();self.assertEqual(len(rows),1715);self.assertEqual(len({r['primary_code'] for r in rows}),1715)
    def test_known39_offline_same_parser_recall(self):
        d=m.Dataset();confirmed=[]
        for c,e in d.known39.items():
            legal,_,_=d.legal(c);self.assertTrue(legal['identity_valid'] and legal['period_valid'])
            a=m.classify_legal(legal['name'],legal['fields'],legal['channel']);self.assertEqual(a['identity'],e['index']);self.assertNotEqual(a['status'],m.NON);confirmed.append(c)
        self.assertEqual(len(confirmed),39)

class CollectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec=importlib.util.spec_from_file_location('TEST_ONLY_collector',Path(r'D:\Asset Manage\fund-eid-final-pass-evidence-20261016\collect.py'))
        cls.collect=importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.collect)
    def test_http200_temporary_body_error_has_four_bounded_attempts(self):
        c=self.collect;attempts=[]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);body=root/'TEST_ONLY.body';body.write_text('系统异常，请稍后重试。',encoding='utf-8')
            def response(code,kind,url,params,retry):
                attempts.append(retry);return dict(attempt_id='TEST_ONLY_'+str(retry),HTTP_status=200,complete=True,raw_path=str(body))
            with patch.object(c,'STATE',root/'TEST_ONLY-state.jsonl'),patch.object(c,'LOG',root/'TEST_ONLY-events.jsonl'),patch.object(c,'request',response),patch.object(c.time,'sleep',lambda n:None):
                a=c.obtain('000000','body','http://eid.csrc.gov.cn/xbrl/REPORT/HTML/TEST_ONLY.html',{})
            self.assertEqual(a['outcome'],'TECHNICAL_FAILURE');self.assertEqual(attempts,[0,1,2,3])
    def test_observed_eid_request_busy_message_is_temporary_failure(self):
        self.assertEqual(self.collect.application_failure('{"success":false,"message":"请求繁忙，请稍后再试！"}'.encode(),'view'),'TRANSIENT_APPLICATION_ERROR')

if __name__=='__main__':unittest.main(verbosity=2)
