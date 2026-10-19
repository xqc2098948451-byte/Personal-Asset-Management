# 基金管理人官网最终补证

保留固定14,170主代码名单及已有前序证据；本轮发现截止日后已生效变更者按当前官网有效事实确认，并另存截止日旧身份。不声称14170只均已重新验证到2026-10-17，也不再将混合结果称为纯2026-06-30状态快照。

```json
{
  "result": "FUND_MANAGER_SITE_FINAL_CLOSURE_COMPLETE",
  "generated_at": "2026-10-17T08:29:35.614447+00:00",
  "source_main_sha": "a949d88ca81d8994a033aa795a80c85876ac7181",
  "eid_pass_sha": "28e6e40d740eb5aade77d880af5e51a7ab3533b4",
  "temporal_policy": {
    "fixed_universe_reference_date": "2026-06-30",
    "observed_change_review_date": "2026-10-17",
    "policy": "FIXED_20260630_UNIVERSE_WITH_OBSERVED_CURRENT_EFFECTIVE_CHANGES",
    "owner_amendment_verbatim": "6月30日之后转变的按照现在的事实确认信息",
    "scope_note": "保留固定14,170主代码名单及已有前序证据；本轮发现截止日后已生效变更者按当前官网有效事实确认，并另存截止日旧身份。不声称14170只均已重新验证到2026-10-17，也不再将混合结果称为纯2026-06-30状态快照。"
  },
  "input_rows": 283,
  "input_unique_codes": 283,
  "input_working_tree_bytes_sha256": "77b45a4463c3beaa5489bf972c87c013c04fe2671c4117d51765606cfc368540",
  "input_immutable_git_blob_sha256": "de40e241073ed2c197a848ee26a0e6a3545535cc80c43564a4450a8ea05ca119",
  "input_newline_normalized_equal": true,
  "unique_managers": 71,
  "input_reason_counts": {
    "FOF_RELATION_NOT_RESOLVED": 1,
    "REPORT_BODY_NOT_AVAILABLE": 28,
    "BENCHMARK_ONLY": 55,
    "CUTOFF_CONFLICT": 199
  },
  "manager_site_results": {
    "TARGET_SP500_OTC": 0,
    "TARGET_NASDAQ100_OTC": 0,
    "NON_TARGET_PROVEN": 278,
    "TARGET_INDEX_BUT_NOT_OTC": 0,
    "OFFICIAL_PUBLIC_DATA_UNRESOLVED": 5
  },
  "final_unresolved_reason_counts": {
    "MANAGER_SITE_TECHNICAL_FAILURE": 5
  },
  "index_identity_targets_all_channels": {
    "SP500": 10,
    "NASDAQ100": 29
  },
  "final_otc_targets": {
    "SP500": 6,
    "NASDAQ100": 17
  },
  "final_universe": {
    "rows": 14170,
    "unique_codes": 14170,
    "non_target": 14126,
    "target_index_all_channels": 39,
    "otc_target": 23,
    "unresolved": 5,
    "status_counts": {
      "NON_TARGET_PROVEN": 14126,
      "OFFICIAL_PUBLIC_DATA_UNRESOLVED": 5,
      "TARGET_NASDAQ100_OTC": 17,
      "TARGET_SP500_OTC": 6,
      "TARGET_INDEX_BUT_NOT_OTC": 16
    }
  },
  "conservation": {
    "manager_rows": 283,
    "manager_unique": 283,
    "full_rows": 14170,
    "full_unique": 14170,
    "duplicates": 0,
    "missing": 0,
    "extra": 0
  },
  "known39_false_non_target": 0,
  "known159_false_target": 0,
  "control_evidence": {
    "known39": {
      "index_recall": 39,
      "total": 39,
      "eid_target_confirmed": 39,
      "eid_insufficient": 0,
      "eid_no_information": 0,
      "technical_failure": 0,
      "false_non_target": 0
    },
    "known159": {
      "total": 159,
      "false_targets": 0
    }
  },
  "control_scope": "Frozen legal-evidence parser re-run by baseline.py plus shared precise-identity boundary guard; no 39 new downloads asserted.",
  "requests": {
    "TOTAL": 570,
    "SUCCESS": 464,
    "FAILURES": 62,
    "REDIRECTS": 44,
    "RETRIES": 4,
    "browser_capture_records": 27,
    "outcome_counts": {
      "SOFT_BLOCK": 6,
      "SUCCESS": 464,
      "REDIRECT": 44,
      "NETWORK_FAILURE": 39,
      "HTTP_FAILURE": 14,
      "APPLICATION_FAILURE": 2,
      "OUT_OF_SCOPE_REDIRECT": 1
    },
    "count_scope": "Manifest capture/request events; browser HTTP subrequests and search engine requests are not exposed and are not invented."
  },
  "independent_accuracy_review": "PASS",
  "fund_universe_status": "FINAL_WITH_BOUNDED_OFFICIAL_PUBLIC_DATA_UNRESOLVED",
  "freeze_state": "PUBLIC_DATA_CANDIDATE_REVIEW_PASSED_OWNER_FREEZE_PENDING",
  "reviewed_artifact_sha256": {
    "FUND-MANAGER-SITE-CLOSURE-20261017-results.csv": "392e40bc76d6ef1bddbe25556bf402f44d00335f63dc1ead76ebce29148146c4",
    "FUND-MANAGER-SITE-CLOSURE-20261017-targets.csv": "8b581493554d9ab3c006bad9734be18bf777cf58df6b1d68c408b517438271f3",
    "FUND-MANAGER-SITE-CLOSURE-20261017-non-targets.csv": "f0303524916c5025e6039d7d7b888d109a18b2456fcaf831268fb5e47e2643b7",
    "FUND-MANAGER-SITE-CLOSURE-20261017-unresolved.csv": "3d11c4159229cf23435901e70881773deb9715fe847e6e8ae2555a99d98c94c3",
    "FUND-MANAGER-SITE-CLOSURE-20261017-evidence.csv": "98afbc3159c18212e18da207203290cdcf52a7561620fa795ba69623df25109b",
    "FUND-MANAGER-SITE-CLOSURE-20261017-manager-summary.csv": "d8bb7dd7fdf389bf36bfa52cf09084204a22b7774680b27e5e100a7cb6122050",
    "FUND-MANAGER-SITE-CLOSURE-20261017-request-manifest.jsonl": "2a60bc3520e082ee9395a0f881ef198aae46ba71e894cd7a65fdaa84c2dac706",
    "FUND-MANAGER-SITE-CLOSURE-20261017-route-audit.json": "37a9798b0c564eff03d40f740f856717f117667e5a56c22de3a58a3cb6d2328c",
    "FUND-FINAL-UNIVERSE-20260630.csv": "903df38826a3995aa3929d75fb5068efb9b5dbf95b2c80dd1867f237d6a0dce4"
  },
  "evidence_storage": "D:\\Asset Manage\\fund-manager-site-closure-evidence-20261017",
  "checked_unique_raw_files": 630,
  "inherited_evidence_limit": "前序接受的12257条排除等沿用不可变阶段来源；其中无raw文档的行明确hash_role为接受artifact哈希，不伪装raw，不补造官网URL或完整法定名称。",
  "push": "NOT_PERFORMED",
  "branch": "fund-manager-site-final-closure-20261017",
  "blockers": [],
  "bounded_unresolved_codes": [
    "000824",
    "023234",
    "027125",
    "027506",
    "159193"
  ],
  "next_action": "RETURN_TO_OWNER_FOR_BOUNDED_UNRESOLVED_REVIEW",
  "channel_status_scope": "Structural channel evidence; not a real-time subscription/suspension check. Proven liquidation lifecycle is separately recorded.",
  "material_evidence_limitations": [
    "三份华泰柏瑞官网PDF缺正常EOF，必要物理页1–2已恢复核读，独立审查需重新提取相同页；原始字节及异常说明保留。",
    "浏览器可见DOM/AX节选透明标记为节选字节，不能代表HTTP原始响应；HTTP状态不可得时留空。",
    "旧法律名或当前更名生效日未获证明者留空；不将成立日、文件目录日、经理任职日或基准调整日冒充身份变更日。"
  ]
}
```

逐码资料见 results/evidence/unresolved 表；原始文件保存在 D:\Asset Manage\fund-manager-site-closure-evidence-20261017，由 manifest 的 SHA256 与页码定位复核。浏览器DOM节选明确标为节选，HTTP状态未知保留空值。来源无信息、技术失败不构成排除证据。

最终终态以 results.csv 和全集CSV为准；decisions/needs/bounded-a/c 是分组中间工作稿，不另设最终状态。五只未决由根代理 bounded-review 的有限路径复核保留；早期 independent-review-working 不是最终审查，最终审查见 accuracy-review。
