# R2 fixed universe business closure candidate

14170只业务分类已闭合；其中14165只由既有官方公开证据链闭合，5只由Owner在官方数据缺口基础上作最终非目标裁定。

守恒：10 + 29 + 14131 = 14170。场外6 + 17 = 23是39个指数目标的子集，不再加总。旧全集与Manager Site artifacts保持原样。

固定名单基准日2026-06-30，继承已接受的后续生效变更；本轮Owner裁定日期2026-10-17。本版本不是所有基金均在当日重新核验的快照。SOURCE-02仍NOT_PASS。

```json
{
  "source_main_sha": "a949d88ca81d8994a033aa795a80c85876ac7181",
  "manager_closure_sha": "b29507da402488a2297561e69cfb624709fb34fa",
  "revision": "R2_OWNER_ADJUDICATION_CANDIDATE",
  "fixed_universe": 14170,
  "index_identity_targets_all_channels": {
    "SP500": 10,
    "NASDAQ100": 29
  },
  "final_otc_parent_targets": {
    "SP500": 6,
    "NASDAQ100": 17
  },
  "final_non_target": 14131,
  "final_business_unresolved": 0,
  "official_public_data_directly_closed": 14165,
  "owner_adjudicated": 5,
  "business_classification_closed": 14170,
  "official_public_data_unresolved_before_owner": 5,
  "evidence_count_basis": "Inherited accepted official-evidence chain plus five explicit Owner decisions; no new official-data closure or live revalidation asserted.",
  "temporal_policy": {
    "fixed_universe_reference_date": "2026-06-30",
    "observed_change_review_date": "2026-10-17",
    "policy": "FIXED_20260630_UNIVERSE_WITH_OBSERVED_CURRENT_EFFECTIVE_CHANGES",
    "owner_amendment_verbatim": "6月30日之后转变的按照现在的事实确认信息",
    "scope_note": "保留固定14,170主代码名单及已有前序证据；本轮发现截止日后已生效变更者按当前官网有效事实确认，并另存截止日旧身份。不声称14170只均已重新验证到2026-10-17，也不再将混合结果称为纯2026-06-30状态快照。"
  },
  "inherited_evidence_limit": "前序接受的12257条排除等沿用不可变阶段来源；其中无raw文档的行明确hash_role为接受artifact哈希，不伪装raw，不补造官网URL或完整法定名称。",
  "source_csv": "FUND-FINAL-UNIVERSE-20260630.csv",
  "source_csv_sha256": "903df38826a3995aa3929d75fb5068efb9b5dbf95b2c80dd1867f237d6a0dce4",
  "old_evidence_field_semantics": "Original evidence_source/url/hash/ref and final_unresolved_reason remain historical official-pass evidence, including the five gaps. Owner authority is only in the appended adjudication fields and changed decision_source_stage.",
  "source02_status": "NOT_PASS",
  "production_admission": "NOT_GRANTED"
}
```
