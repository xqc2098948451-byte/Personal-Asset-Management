# SOURCE02 CSRC EID unified formal source consolidation

RESULT = SOURCE02_EID_UNIFIED_SOURCE_INCOMPLETE

Source candidate `5f208c4e0b0378fa6bf72f52b783c8dab241803b`; current main `f8755c497314995171a86ea1c009ebcef819b83c`. 本任务属于 WU-014 的来源核验，不是新的正式 Work Unit。

Owner source policy: PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID; MANAGER_PRODUCTION_DEPENDENCY=NO; historical manager evidence retained. 最小治理变更与fresh三类审查见 SOURCE02-EID-GOVERNANCE-20261018-*。

Exact-share mappings 79/79; 23 fundIds. EID-only FORMAL_V1 690/711; missing 21; exact-share complete 58/79.

| Field group | EID formal | Required |
| --- | ---: | ---: |
| LEGAL_IDENTITY | 79 | 79 |
| TARGET_INDEX | 79 | 79 |
| TARGET_ETF_RELATION | 79 | 79 |
| SHARE_CLASS | 79 | 79 |
| CURRENCY | 79 | 79 |
| MANAGER_IDENTITY | 79 | 79 |
| DIRECT_SALES_ELIGIBILITY | 58 | 79 |
| PURCHASE_STATUS | 79 | 79 |
| PURCHASE_LIMIT | 79 | 79 |

逐份额缺口、检索路径和原因见 `SOURCE02-EID-UNIFIED-FORMAL-SOURCE-20261018-gaps.csv`。缺口代表本轮已核验有界路径中尚不能正式提供该cell；不将有限检索未找到夸大成EID全站不存在。已知业务事实与生产EID字段可得性分开。

原始PDF按body hash去重，一份多份额公告由多个cell引用同一raw。每个FORMAL_V1保留literal quote、exact scope、文档实例、版本/日期、parser与hash；未知生效日不以发布日或抓取日替代。NAV路径仅identity导航，NAV不进入711格。

CURRENT_SOURCE_USE_ADMITTED_FOR_V1=NOT_PASS; SOURCE02_STATUS=NOT_PASS. Fresh accuracy review=PENDING.

Network: 169 requests, 166 successes, 0 failures, retries=0; minimum start interval=5.150264024734497; duplicate URL raw downloads=0. No third-party source, financial login or security bypass.

230 historical manager source/field entries across 21 hosts retained as CORROBORATION_ONLY / HISTORICAL_EVIDENCE_ONLY, contributing zero EID-only cells. All prior artifacts/hashes/provenance remain intact.

业务23 parents /79 exact shares /29 available /48 temporary exclusion /2 ineligible /0 unresolved不变。EID规范化来源字段与最终业务分类分别记录，不通过本轮来源字段重算业务池。WU014 runtime、WU016、WU020未开始；scheduler/cleanup未启用；未push、未merge。

本轮按Owner决定将CSRC EID作为基金生产正式数据统一入口。EID页面中的rnd参数不作为稳定source identity，使用fundId及官方document/instance identity。所有manager官网历史证据继续保留，但不参与EID-only正式字段覆盖计算。只有EID真实能够自动取得、exact scope与字段语义可验证的字段才计入FORMAL_V1。
