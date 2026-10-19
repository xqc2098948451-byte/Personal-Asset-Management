# 当前基金直销业务分类冻结

Fresh Independent Review PASS，最终79行UNRESOLVED为0，批准APPROVED_DIRECT_SALES_BUSINESS_FREEZE。业务cutoff为2026-10-18（Asia/Shanghai）；S&P500与Nasdaq100当前业务分类均CLOSED。其余76条原字段按SOURCE继承，没有重新研究。

冻结的是当前正面证据支持的业务分类。华泰3条为LIMITED_OPEN、专项公告上限5CNY，首次/追加、显示最低金额实际适用及跨渠道等执行scope仍PARTIAL；不声称最低10已经豁免或任意(0,5]订单必然可执行。

当前可购：精确份额具备管理人自营直销资格及当前开放/限额开放正面证据。临时排除：结构上可归入直销范围，当前官方暂停等临时规则排除申购。结构不合格：本研究个人管理人直销范围的官方资格排除，继承精确原因。

SOURCE02保持NOT_PASS。NAV合同与adapter、refresh、fail-safe、生产准入、terms、费用、指数及FX尚未完成。没有启动NAV adapter或修改SOURCE01；无push/merge。

```json
{
  "RESULT": "FUND_DIRECT_SALES_BUSINESS_FINAL_CLOSURE_COMPLETE",
  "SOURCE_SHA": "093a7ddd13914f15b86154771f6e23223d139495",
  "CURRENT_MAIN_SHA": "f8755c497314995171a86ea1c009ebcef819b83c",
  "CURRENT_SHARE_INPUT": 79,
  "FINAL_79": {
    "CURRENTLY_AVAILABLE": 29,
    "TEMPORARY_CURRENT_EXCLUSION": 48,
    "INELIGIBLE": 2,
    "UNRESOLVED": 0
  },
  "CURRENTLY_AVAILABLE": 29,
  "TEMPORARY_CURRENT_EXCLUSION": 48,
  "INELIGIBLE": 2,
  "UNRESOLVED": 0,
  "SP500_SCOPE": "CLOSED",
  "NASDAQ100_SCOPE": "CLOSED",
  "CURRENT_DIRECT_SALES_BUSINESS_SCOPE": "CLOSED",
  "DIRECT_SALES_BUSINESS_CLASSIFICATION": "CLOSED",
  "business_cutoff": "2026-10-18",
  "business_cutoff_timezone": "Asia/Shanghai",
  "last_target3_check_capture_saved_at": "2026-10-18T09:48:55.579Z",
  "other76_fact_policy": "EXACT_SOURCE_ORIGINAL_FIELDS_INHERITED_WITHOUT_NEW_RESEARCH",
  "INDEPENDENT_ACCURACY_REVIEW": "PASS",
  "CANDIDATE_APPROVAL_STATUS": "APPROVED_DIRECT_SALES_BUSINESS_FREEZE",
  "DIRECT_SALES_BUSINESS_GAPS_REMAINING": 0,
  "EXECUTION_SCOPE_STATUS": "PARTIAL_RETAINED_FOR_TARGET3; NOT_A_CLASSIFICATION_GAP",
  "SOURCE02_STATUS": "NOT_PASS",
  "PRODUCTION_ADMISSION": "NOT_PERFORMED",
  "classification_definitions": {
    "CURRENTLY_AVAILABLE": "Exact share has positive current manager-own direct qualification and OPEN/LIMITED_OPEN business evidence. Limited scope may retain unproven order-specific execution details; not an order-acceptance guarantee.",
    "TEMPORARY_CURRENT_EXCLUSION": "Share remains structurally within manager-direct scope but current effective official suspension or temporary restriction excludes current purchase.",
    "INELIGIBLE": "Existing official exact-share structural/personal-manager-direct qualification exclusion for this research scope; inherited reasons preserved, not conflated with temporary suspension."
  },
  "uncompleted_production_requirements": [
    "exact NAV source contracts",
    "NAV adapters and validation",
    "refresh schedule",
    "fail-safe",
    "production source admission",
    "source-use terms",
    "fees",
    "index reference",
    "FX reference"
  ],
  "execution_scope_audit_ref": "FUND-HUATAI-PB-FINAL3-CLOSURE-20261018-field-semantics.csv",
  "review_ref": "FUND-HUATAI-PB-FINAL3-CLOSURE-20261018-accuracy-review.json",
  "review_sha256": "0a6e5485d52a5076ff8b37e2d2e90ef5e922eb951befc4f773ffc04133ae0891",
  "candidate_manifest_sha256": "b209841654e4cb49c0cc9a0fbca43253c93273b22d6da47942b93fd9f2ef3ae6",
  "bound_artifacts": [
    {
      "path": "FUND-HUATAI-PB-FINAL3-CLOSURE-20261018.json",
      "sha256": "c2d5ba513f1f46987da776bf4e7f6b00b574f91a1e5951b97f7bfeae005e8ce6"
    },
    {
      "path": "FUND-HUATAI-PB-FINAL3-CLOSURE-20261018-results.csv",
      "sha256": "611f668b6cfed5859e8bd8b644f0bdf460daabad8dce47fee2954f7cb7d24fc4"
    },
    {
      "path": "FUND-HUATAI-PB-FINAL3-CLOSURE-20261018-evidence.csv",
      "sha256": "46f310959c474349c5f952ca0b052a6ae8ef21627f4cd05e10a340f0d96982b8"
    },
    {
      "path": "FUND-HUATAI-PB-FINAL3-CLOSURE-20261018-field-semantics.csv",
      "sha256": "c82f4135d107fec372788a20736eeadc0b49a9bfbd4101405b094f9625ad3611"
    },
    {
      "path": "FUND-HUATAI-PB-FINAL3-CLOSURE-20261018-source-timeline.csv",
      "sha256": "f1cb82d3ef684991a93c2ca40a05691679c423a3658211c5eae02a0c23983752"
    },
    {
      "path": "FUND-HUATAI-PB-FINAL3-CLOSURE-20261018-review-candidate.json",
      "sha256": "b209841654e4cb49c0cc9a0fbca43253c93273b22d6da47942b93fd9f2ef3ae6"
    },
    {
      "path": "FUND-HUATAI-PB-FINAL3-CLOSURE-20261018-accuracy-review.json",
      "sha256": "0a6e5485d52a5076ff8b37e2d2e90ef5e922eb951befc4f773ffc04133ae0891"
    },
    {
      "path": "FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv",
      "sha256": "aae3b4499eb0a8974e01d6fcb004211e41400b50e44fcaaa5f3a02f0599e63b6"
    },
    {
      "path": "FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-CLOSED.csv",
      "sha256": "fb1c175650a72ba19773ba7424d4cadc90689b8c143e446b14f4a9b334a2b5fc"
    },
    {
      "path": "FUND-NAV-SOURCE-NEXT-INPUT-20261018-CLOSED.csv",
      "sha256": "6cd35d72dd0df343cc38ed2cb166660dbf5d077b202c31731557c019ea50cb4f"
    },
    {
      "path": "FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-CLOSED.csv",
      "sha256": "91702183e9020e0799dc93b15131a71f86c6b71d11f5c5596bfc876e54e70f0b"
    },
    {
      "path": "FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-CLOSED.json",
      "sha256": "ce36b7f03a675fd26f9cec5b45210e53b913fe76ff876e7f28417529c2b9910f"
    },
    {
      "path": "FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261018-CLOSED.csv",
      "sha256": "77e531d86e9ec6eeeb3f47bedbb94579d1b295987bcb1483e7f8f2a153c9dc26"
    },
    {
      "path": "FUND-CURRENT-DIRECT-SALES-BUSINESS-GAPS-20261018-CLOSED.csv",
      "sha256": "98a262eac8c52792772a139a7b677458ac1fe9f1c0856fa933d62889ae1dc4eb"
    }
  ],
  "PUSH": "NOT_PERFORMED",
  "MERGE": "NOT_PERFORMED",
  "NEXT_ACTION": "RETURN_TO_OWNER_FOR_EXACT_NAV_SOURCE_CLOSURE"
}
```
