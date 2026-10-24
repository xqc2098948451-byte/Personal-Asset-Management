# WU-024 Current Asset Read APIs — implementation candidate

本轮只实施已冻结资产读取契约。基线为 `bffdc08648e20c942a5267af0ce8adf3c2cef8f5`，分支为 `wu024-current-asset-read-apis-20261024`。WU014/WU017/WU018/WU021/WU023 前置均为 INTEGRATED_COMPLETE，正式进度仍为 26/44。

```text
RESULT=WU024_IMPLEMENTATION_COMPLETE_CANDIDATE
WU024_STATUS=IMPLEMENTATION_COMPLETE_CANDIDATE
WU024_ADMISSION_STATUS=CANDIDATE_NOT_INTEGRATED
PROJECT_PROGRESS=26/44
REVIEWED_RUNTIME_HEAD=8a9ebc828f457db194b3beec93e905d809ca18c3
ASSET_READ_SCHEMA_VERSION=asset-read-v1
NEW_DATABASE_SCHEMA_REQUIRED=NO
MIGRATION=NONE
TARGETED_TEST_COUNT=157
DEPENDENCY_CONE_TEST_COUNT=504
SECURITY_REGRESSION=PASS
INDEPENDENT_REVIEW=PASS_0_MATERIAL_FINDINGS
FULL_BACKEND_REQUIRED=NO_DEFERRED_TO_API_CLUSTER_GATE
FULL_BACKEND_RUN=NO
API_CLUSTER_FULL_GATE=DEFERRED_TO_WU027_EXACT_CANDIDATE
WU025_STATUS=NOT_ELIGIBLE_UNTIL_WU024_INTEGRATED
WU026_STATUS=NOT_ELIGIBLE_UNTIL_WU024_INTEGRATED
WU027_STATUS=NOT_ELIGIBLE_UNTIL_WU024_INTEGRATED
```

新增 `pam.api` package 和既有 `/api/v1/` 下九条 GET：overview、holdings、equity、equity/fund-pool、bonds、bonds/quotes、bonds/cashflows、gold、cash。只在 config/urls.py 增加 include；原 accounts/strategy/auth/alive 处理器和 namespace 保持。新增接口复用 owner session、is_owner、统一错误和 no-store；分页默认 50、上限 100，拒绝重复或未知查询。

CurrentAssetReadContext 在一个短事务内固定 CurrentAssessmentView、ValuationRun、RiskAssessment、capture/manifest、指标、run strategy 和精确 confirmation 引用。账户、DCA、NAV、配置和估值从该 capture/运行读取。较新 account revision、strategy activation、NAV 或 current contract 不替换旧 run。序列化阶段不调用估值、风险、现金流或收益计算器。

MetricDTO 保留规范十进制字符串/null、unit、state、date、input_dates、provenance、source refs 和原始 NOT_EVALUATED reason。没有字段级状态证据时返回 null/FIELD_LEVEL_STATUS_NOT_AVAILABLE。没有 CurrentAssessment 返回 503；单项缺失保持 200 + null/reason。

基金池精确复用 WU014 已接纳快照完整性证据，并逐批对照 WU016 accepted payload、manifest hash 和 upstream snapshot；不凭行数标 complete。保留 OWNER_POLICY_DEFAULT、独立 availability/direct-sales basis、LIMITED/SUSPENDED 语义和正式日期。snapshot 创建时间、assessment cutoff、官方版本日期分开；未持久化 evaluation timestamp 返回明确 null/reason。来源当前状态和 valuation input binding 分开。

报价仅消费已接纳 WU017 current side 指针。CLIENT_BUY 仍为 source sellDirtyPrice，CLIENT_SELL 仍为 source buyDirtyPrice。双侧日期/fallback、SYSTEM_CALCULATED YTM 与 NOT_EVALUATED reason 保留；run binding 只按 exact quote identity。无 issuerAcct/raw body/交易动作。报价 coverage 只覆盖已接纳 sides，不宣称全市场完整。

现金保留三类业务分类；pending allocation 始终为 cash，intended asset 只是用途。Emergency cash 分母及全部金额/权重均继承 run。黄金只读取 run 捕获的投资基金。Overview 只给 assessment 摘要，goal_summary 和 monthly_trend 分别明确等待 WU025/WU026。

已知不可用字段没有在 API 中补算：WU021 v1 未持久化的现金合计、聚合成本/浮动回报、部分债券组合字段返回 METRIC_NOT_PERSISTED_IN_RUN；已有持仓事实及逐持仓 persisted metric 正常展示。完整债券 conventions/cashflows 不足，cashflows 返回 200/NOT_EVALUATED/CASHFLOW_INPUT_UNAVAILABLE，不查 current contract 补旧 run。性能容量及未来 API-cluster/full-backend 门禁没有在本轮验证。

## 验证归属

有效结果为 157 unique targeted + 504 unique dependency/API/auth/security，均 0 failed/errors/skips。不是声称最终 HEAD 曾单次运行 661 项全绿：

- 隔离 Linux 原始 gate 在 `094393e42786bbc11a15141eeded57bac2588009` 执行 659 项，658 passed / 1 failed。失败是旧账户测试仍断言新授权 holdings GET 不存在。
- 该旧断言经过 RED→最小适配→2 PASS，包含原 accounts 五条确认路由 inventory；既有 strategy 测试的同类旧断言也有独立 RED/GREEN 记录。
- 最终基金池约束覆盖及来源日期修正经过负向 RED→6 项最终 native affected PASS。Linux gate 到 reviewed runtime 只改变 equity.py、test_asset_sources.py 和上述旧账户断言；其余基础及依赖 runtime tree 精确等同。
- 157/504 JUnit 按 testcase identity 去重，只替换明确复测的节点。原始 Linux FAIL、901 项过宽选择中断（计入通过数 0）和 158 项启动磁盘预检失败（测试未执行）全部保留。
- Fresh 独立审查核验全部差异、20 个源文件哈希、10 项基础树绑定、JUnit 逐节点内容及 scope；结论 PASS/0 material findings。独立边界探针最终 3 PASS；其配置/fixture 失败尝试也保留在审查证据中。

证据根为 `D:/Asset Manage/wu024-current-asset-read-api-20261024/`。field-contract-matrix.json、route-contracts.json、auth-security-matrix.json、targeted-junit.xml、dependency-cone-junit.xml、test-reconciliation.json、candidate-source-tree-binding.json、sanitized synthetic responses 和 independent-review.txt 给出精确依据。

最终文档提交只封口状态与证据说明，不改变受审 runtime/tests。实际 final candidate SHA、普通 candidate push、fresh fetch/remote equality 和 clean 状态事后写入该目录的 owner-return.json；本文件不预写自身 SHA 或未来 push 成功。不 merge/push main，不实施下游，不启动 scheduler，不执行真实 source request，不修改 frontend、schema、公式、publication 或 retention。
