# FUND EID metadata enumeration — 2026-10-16

本包仅覆盖公开匿名 EID `advanced_search_xbrl.do` 的 `reportYear=2026`、`reportTypeCode=FB020`、其余业务过滤为空、每页20条的中期 XBRL 目录。作者枚举校验结果为 **YES**；fresh exact-Work 独立审查仍由根任务单独记录。本包不改变 `FUND_BUSINESS=PARTIAL`、`SOURCE-02=NOT_PASS` 或任何 target/share/current 业务结论。

| 项目 | 精确结果 |
|---|---:|
| 预期目录页 / 成功目录页 | 700 / 700 |
| 继承旧页 / 本轮新增目录页 | 2 / 698 |
| 有目的校验请求 | 3 |
| 失败目录页 / retry | 0 / 0 |
| 目录行 / unique uploadInfoId | 13999 / 13999 |
| unique fundId / display code | 13999 / 13999 |
| fixed primary codes | 14170 |
| exact catalog code→single fundId | 13822 |
| 本目录内 identity unresolved | 348 |
| 最小 request-start 间隔（秒） | 5.545882 |
| 最小 end→start 间隔（秒） | 5.100198 |

数据入口为 [normalized metadata](FUND-EID-METADATA-20261016-normalized-metadata.csv)、[fixed-code identity base](FUND-EID-METADATA-20261016-fixed-code-identity.csv)、[raw manifest](FUND-EID-METADATA-20261016-raw-manifest.jsonl)、[query profile](FUND-EID-METADATA-20261016-query-profile.json)、[field schema](FUND-EID-METADATA-20261016-field-schema.json) 和 [enumeration seal](FUND-EID-METADATA-20261016-METADATA_ENUMERATION_SEAL.json)。[辅助名称候选](FUND-EID-METADATA-20261016-auxiliary-name-candidates.json) 只用于召回线索，不能承担 target completeness 或法律分类。

`raw-manifest` 保留每页/每次校验的原始响应路径、SHA256、HTTP headers、完整 query、UTC、row-ID vector/hash、retry 与 receipt 绑定。旧offset0/20原件未改，原capture时间单独继承；旧回执只有所选headers，缺少的旧headers未补造。新回执/raw均唯一命名。表内所有原metadata字段逐字保留，未按fund/code去重丢报告；code保持六位文本。页内ordinal从0开始。相同fundId多个uploadInfoId保留为多报告，相同code多个fundId标identity ambiguity，相同复合 `(uploadInfoId,fundId,fundCode)` 重复阻止无重叠的枚举封印。

原采集preview不作为最终输入。最终从成功页的原始UTF-8 bytes重新构建全部行，并核验CSV与不可变external `normalized-metadata.sealed.rows.jsonl` 全字段一致。其exact路径、hash、bytes、rowcount在seal的 `sealed_normalized_jsonl_binding` 中；所有源query/input/output绑定均见seal。

本轮请求窗口为 `2026-10-16T03:00:54.980938+00:00` 至 `2026-10-16T04:08:33.948749+00:00`，wall time `4058.967811` 秒。700个有效目录页与收尾prefix/interior复核均报告total13999；offset13980实际19行，offset14000返回空 `aaData`，且该越界空响应的两个total字段均为0。此API边界原值单独保留，没有伪写为13999，也不拿越界空页的0替代有效目录分母。随后offset0/7000均恢复报告13999并逐raw hash/row-order匹配原件。全量offset、有效范围total、终页、空terminal、无重复页/复合row ID及无gap均离线核验。默认接口未暴露稳定排序键或snapshot token，因此结论是capture window内观察到的目录完整性，**不是服务端事务快照保证**，也不是其他类型/年份全部metadata或完整legal corpus的证明。

fixed14170以继承官方snapshot为锚，cutoff `2026-06-30`、official issue field `2026-07-19`、web generated/PubDate `2026-08-22T19:47:19` 分别保留。exact join只证明目录code与fundId的操作性关联。`NO_EID_MATCH` 只表示本2026FB020目录无exact code；alias/share、改名/转型、全EID absence、法律cutoff适用性均未由该缺失推定。`reportYear=2026` 和中期type是待审报告线索；upload date在cutoff之后不自动代表身份post-cutoff-only。未读取正文、未新增法律target、QDII、share、currency或current判断。

所有研究脚本位于external evidence目录，标明 `RESEARCH_ONLY / NOT_PRODUCTION_RUNTIME`。采集器在offset400完成后的节流窗接受独立预审补强并按missing pages恢复，v1/v2 exact hashes、维护事件和无网络故障注入回执保留。最终脚本/数据hash绑定见seal与external author验证回执。

本分支仅新增本前缀docs/evidence；backend/frontend/ops、frozen66、STOP refs与债券历史证据均保持原样。没有报告正文抓取、认证、cookie绕过、并发、债券请求、runtime改动、amend/rebase/push/merge。
