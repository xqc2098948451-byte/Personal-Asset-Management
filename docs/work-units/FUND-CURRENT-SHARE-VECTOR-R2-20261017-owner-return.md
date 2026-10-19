# Phase A R2 Owner 回传

**独立审查 FAIL / REJECTED / NOT_READY；Phase B未执行。**

23个父基金的当前完整枚举接受20个，另3个仍有阻断缺口。冻结候选、脚本及原哈希清单均保持原样，本回传追加最终裁决。

| 字段 | 最终结果 |
|---|---|
| RESULT | STOPPED_BY_PHASE_A_R2_REVIEW_FAIL |
| SOURCE_MAIN_SHA | a949d88ca81d8994a033aa795a80c85876ac7181 |
| SOURCE_FREEZE_SHA | 569150f908a87ea5266ef6c55e5691ea762ee65c |
| REJECTED_R1_SHA | 8ee8f98f0aa847d1a1f426b996a8b20b5ae57453 |
| TARGET_PARENT_FUNDS | 23 |
| SP500_PARENT | 6 |
| NASDAQ100_PARENT | 17 |
| PRIOR_KNOWN_SHARES | 78 |
| CURRENT_ACTIVE_EXACT_SHARES | 79 |
| NEWLY_DISCOVERED_CURRENT_SHARES | 1 |
| TERMINATED_PRIOR_SHARES | 0 |
| SHARE_IDENTITY_CONFLICTS | 0 |
| PARENTS_CLOSED_EXACT | 14 |
| PARENTS_CLOSED_CURRENT_HISTORY_PARTIAL | 6 |
| PARENTS_UNRESOLVED | 3 |
| SHARES_WITH_EXACT_EFFECTIVE_FROM | 70 |
| SHARES_WITH_EFFECTIVE_DATE_UPPER_BOUND_ONLY | 9 |
| SHARES_WITH_EFFECTIVE_DATE_UNRESOLVED | 0 |
| DATE_STATISTICS_DENOMINATOR | CONFIRMED_CURRENT_ACTIVE_EXACT_SHARES_ONLY |
| ADDITIONAL_LEGAL_SHARE_RECORDS | 4 |
| ADDITIONAL_EXACT_CODES_CURRENT_STATUS_UNRESOLVED | 2 |
| LEGAL_SHARE_RECORDS_CODE_UNRESOLVED | 2 |
| ADDITIONAL_LEGAL_RECORDS_DATE_UNRESOLVED | 4 |
| CURRENT_TARGET_IDENTITY_DRIFT | 0 |
| CURRENT_TARGET_IDENTITY_DRIFT_SCOPE | No current index-family drift observed in all 23 own legal documents; current ETF names/statements retained, historical exact ETF codes are not claimed freshly revalidated. |
| COMPLETE_CURRENT_SHARE_VECTOR | UNRESOLVED |
| PHASE_B_INPUT_IDENTITY_SUFFICIENT | NO |
| PHASE_B_READINESS | NOT_READY |
| PHASE_B_STATUS | NOT_PERFORMED |
| INDEPENDENT_ACCURACY_REVIEW | FAIL |
| CANDIDATE_APPROVAL_STATUS | REJECTED |
| NETWORK_REQUESTS | 163 |
| FAILURES | 2 |
| EMPTY_HTTP_200_BODIES | 3 |
| HTTP_REDIRECTS | 3 |
| REUSED_R1_REQUEST_RECEIPTS | 237 |
| RETRIES | 0 |
| THIRD_PARTY_SOURCES_USED | 0 |
| FINANCIAL_LOGIN_USED | NO |
| CURRENT_COMPLETE_ENUMERATIONS_ACCEPTED_BY_REVIEWER | 20 |
| BRANCH | fund-current-share-vector-r2-20261017 |
| PUSH | NOT_PERFORMED |
| MERGE | NOT_PERFORMED |
| NEXT_ACTION | RETURN_TO_OWNER_FOR_TARGETED_SHARE_VECTOR_GAP_REVIEW |

79仅为已确认当前精确身份的子集，不是最终获批份额池。日期70精确、9上界仅以这79条为分母；另4条法律记录的日期未决。原78条保留，新增已确认当前身份为015518。

## Sentinel裁决

### 019736_REVIEW

```json
{
  "confirmed_current_vector": [
    "019736:A:CNY:RMB",
    "019737:C:CNY:RMB"
  ],
  "additional_legal_vector": [
    "019738:A:USD:SPOT:current_active_UNKNOWN",
    "019739:C:USD:SPOT:current_active_UNKNOWN"
  ],
  "USD_SHARE_STATUS": "EXACT_CODES_PROVEN_CURRENT_ACTIVE_UNRESOLVED",
  "COMPLETENESS": "UNRESOLVED",
  "judgment": "原始仅人民币发售和当前人民币观察不能排除现行法律保留的美元份额；必须继续UNKNOWN。"
}
```

### 040046_REVIEW

```json
{
  "CURRENT_SHARE_VECTOR": [
    "040046:A:CNY:RMB",
    "014978:C:CNY:RMB",
    "040047:A:USD:CASH",
    "040048:A:USD:SPOT"
  ],
  "USD_SHARE_STATUS": "A_CASH_AND_A_SPOT_CURRENT; C_CURRENT_ONLY_RMB_BY_SPECIFIC_CURRENT_CLAUSE",
  "COMPLETENESS": "CLOSED_CURRENT_BUT_HISTORY_PARTIAL",
  "current_input_identity_accepted_for_this_parent": true
}
```

### 015518_REVIEW

```json
{
  "parent_code": "015299",
  "CURRENT_SHARE_VECTOR": [
    "015299:A:CNY:RMB",
    "015300:C:CNY:RMB",
    "015518:A:USD:SPOT"
  ],
  "USD_SPOT_SHARE": "PROVEN",
  "EXACT_CODE": "015518",
  "COMPLETENESS": "CLOSED_CURRENT_BUT_HISTORY_PARTIAL",
  "effective_from_exact": "UNKNOWN",
  "effective_from_upper_bound": "2022-04-20",
  "operational_launch_date": "2022-04-21",
  "current_input_identity_accepted_for_this_parent": true
}
```

## 阻断事项

- R2-F01 / P1：019738/019739美元现汇法律类别与代码已经证明，但截至冻结取证时当前是否启用未闭合。2024年初始不发售不能推出2026年不存在；现行招募说明书仍保留四类。候选如实保留UNKNOWN是正确处理，但Owner要求的23父基金完整当前枚举因此未完成。 后续要求：取得官方当前激活或明确当前未启用的证据并绑定两个代码；不得以初始未发售、零余额、空结果或HTTP失败作不存在证明。
- R2-F02 / P1：国泰017028现行法律明确A/C各人民币与美元现汇、四类分别赋码，但候选只确认017028/017030人民币。两条美元法律记录代码及当前激活状态均未证；原始发售美元暂不开放仅为初始事实，不能作为当前排除依据。 后续要求：官方材料逐一绑定A/C美元现汇exact code，并证明当前有效或明确当前未启用；维持额外法律记录可见直到闭合。
- R2-F03 / P1：160213当前单代码身份可接受，但完整枚举尚缺足够肯定性证明。当前招募说明书的募集与存续段、单一产品对象和目录单一结果并不自动证明现行只有这一类。候选保持UNRESOLVED与Owner标准一致，该未决父基金仍阻断全局23/23准入。 后续要求：取得当前完整类别设置说明或足以穷尽枚举的多文档连续链；不得把未检出其他类别当否定证明。

## 非阻断精度问题

- R2-F04 / P2：三条日期上界仍为保守有效值，但与“earliest positively obtained dated legal/class record”定义不符：018066给2026-05-29，而已保存A0023于2023-05-20送出并明确018066美元现汇（开放日另为2023-05-22）；000055给2026-06-05，而R0138已在2018-10-25增C公告中明示原美元现汇000055；008971给2026-06-30，而A0035于2026-06-03已明示C代码。以上可收紧上界，不能据此推定精确创设日；70精确/9上界分类数不受影响。 后续要求：后续专项修订应纳入已保存的更早正面证据，收紧上界；保持EXACT为UNKNOWN。该问题不会使当前身份失效，故不单独阻断当前状态输入。
- R2-F05 / P2：161130历史产品形式为LOF，脚本据product_form条件将当前target ETF字段写成NOT_APPLICABLE_OR_SEPARATE_ETF_NAME_LOCATOR_UNRESOLVED。其当前招募说明书明确为ETF联接基金，主要投资易方达纳斯达克100ETF；LOF外壳不排除ETF联接关系。独立审阅未见指数族漂移，但候选字段没有完整保留这项当前关系。 后续要求：后续修订按当前法律的目标ETF关系提取，而非仅按历史product_form筛选；不据此虚构已fresh核验的精确ETF代码。当前share identity和目标指数族不因此失效。

## 验证与边界

756个冻结输入、423个复用Git blob及新旧原始请求记录核对通过。只读verify.py验证结构、来源、78条守恒、79条确认身份及4条法律记录通过；结构校验不构成业务完整性批准。

新R2请求163次：技术/HTTP失败2次，空HTTP200为3次，普通重定向3次，重试0次；R1原始请求收据237份另行保留。失败未用来推断份额不存在。第三方来源0，金融登录NO。

23份当前自身法律文件未观察到SP500/NASDAQ100指数族漂移；161130目标ETF名称字段遗漏见R2-F05。未声称所有历史ETF精确代码均已fresh复核。生产代码及6个SOURCE01合同未改，R1原样保留。

本地提交仅保存R2研究artifact及必要的精确字节Git属性，不push、不merge。精确COMMIT SHA在提交后的最终回传中给出，可通过本文件所在提交定位。

## 审查绑定与文件

- [FUND-CURRENT-SHARE-VECTOR-R2-20261017-sha256.json](FUND-CURRENT-SHARE-VECTOR-R2-20261017-sha256.json)：SHA256 `a82f874a0317ffabf95794e3b98e26ee7e032bcb6c15c5659c4600250862d7d0`。
- [FUND-CURRENT-SHARE-VECTOR-R2-20261017-accuracy-review.json](FUND-CURRENT-SHARE-VECTOR-R2-20261017-accuracy-review.json)：SHA256 `f5387f4f3b93b624f04f71c6f1332269bcee19c1b5d60d38e046c2f99f62e54d`。
- [FUND-CURRENT-SHARE-VECTOR-R2-20261017-accuracy-review.md](FUND-CURRENT-SHARE-VECTOR-R2-20261017-accuracy-review.md)：SHA256 `85cc12a0181114ac9e5cfe80baacb649c3671b62e02c8a8f7900bf61794e3095`。
- 完整字段与artifact路径：[FUND-CURRENT-SHARE-VECTOR-R2-20261017-owner-return.json](FUND-CURRENT-SHARE-VECTOR-R2-20261017-owner-return.json)。
- 全包哈希：`FUND-CURRENT-SHARE-VECTOR-R2-20261017-final-sha256.json`，追加绑定原输入、原清单、正式审查和回传，不覆盖冻结清单。

## Owner下一步

目前不需要资料上传、金融登录或权限操作。若希望继续，下一轮限定为019736、017028、160213的当前身份/完整枚举补证，并修正R2-F04/F05。23/23当前完整枚举经独立接受前，不能进入Phase B。

本Revision只解决23个目标父基金的当前精确份额完整性，不执行直销状态、限额或NAV工作。只有当前share identity输入经独立审查证明足够完整后，才允许进入Phase B。
