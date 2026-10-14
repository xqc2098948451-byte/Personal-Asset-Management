# SOURCE-02 / SOURCE-05 用户决策对齐执行返回包

本轮已发布最小治理、SOURCE02重评证据、SOURCE05唯一私有完整JSON及真实schema候选/合成fixtures。**SOURCE02 / SOURCE05仍NOT_PASS；WU014/016/017未实施，WU020未到达。** 记录/安全工具/schema准确性review PASS不等于source或生产准入。机器完整字段见[执行证据包](SOURCE-USER-ALIGNMENT-EVIDENCE-20261014.json)。

## main 与冻结基线

起点main `05935640aa6f34abeb2fb37f8094a41938ae4b14`；本返回候选authoring base `89066ea3ab2c614c62451cac2557074ff2899af2`。最终普通集成main SHA、clean/remote及53frozen检查由[发布后seal](<D:/Asset Manage/continuation-evidence/user-alignment-final-seal-20261014.json>)记录，并在本轮最终回复明确给出；候选不伪造自引用最终SHA。

Product/Frontend **V3**、Architecture **V10**、Plan **V7** FROZEN/PUBLISHED；53正文=7+32+14。后端、frontend、归档framework及全部旧证据不改；新增ops仅单次隔离评估工具与合成review fixtures，不是WU017或后台adapter。

## 治理发布链

| 记录 | reviewed Work SHA | publication SHA | integration main SHA |
| --- | --- | --- | --- |
| [BCR-002](../changes/BCR-002-official-snapshot-availability-evidence.md) | `2a38c1823f947fa94f98df0266d664f2c5d96e8f` | `3a7c5c40ece3a038a37763c598540c084a75f41e` | `6f9329e9d351bd3a938de474f38f88b1e7676bd6` |
| [ACR-008](../architecture/changes/ACR-008-official-snapshot-availability-evidence.md) | `650459e27ce9df5b9b22b36640917943936bdbea` | `e5f1bc8437d0965073d9607e69e78f29a3aeae48` | `768f984fb21dede8e07c8f73bdb4a108867c48e2` |
| [IPCR-005](../implementation/changes/IPCR-005-official-snapshot-availability-evidence.md) | `aa1ce8d5a143679b39b229736b82be324ef68b13` | `2c4af025f3c1f3611c1e8464a2cc3e33e38e7ac6` | `2a706b34799638fadcaba4fd83162059653b1f99` |
| [ACR-009](../architecture/changes/ACR-009-source05-one-time-private-quarantine.md) | `9d074f00ceee4c353837ae109ce8a10dbe75d3d1` | `45225aacc713f1b7c88e8e8d321c6b047d32a4df` | `74471fb882539a218c0b76d6e8b0c4b463528d27` |
| [IPCR-006](../implementation/changes/IPCR-006-source05-one-time-private-quarantine.md) | `5ec8b4cab7e04aeabacbb6048b6bad2ae904763b` | `46961b4283efe254751469aa935bb96214778916` | `4714f46530fbf8f5b5b013e2057b26b73c3a046b` |

五项均fresh exact-SHA独立review PASS/0 material，审查路径/hash见机器包。BCR002/ACR008/IPCR005取消开放世界未来无新增证明，固定最新已识别适用官方快照作本manifest scope；availability与evidence_basis分开，absence规则只在七前提闭合且真实成功当前官网检查后使用，DNS/TLS/WAF/空模板/冲突不可当absence。ACR009/UDR008/IPCR006只授权一个未知schema raw的私有quarantine例外，具体工具仍须独立审查，无全局K02/BodyStore/生产准入。

## SOURCE02

固定中国证监会《公募基金产品索引（截至20260630）》快照版本 **2026-06-30**。官方发文/issue字段 **2026-07-19**、网页PubDate/生成 **2026-08-22 19:47:19** 分开记录，未编造统一发布日期；快照assessment cutoff **2026-10-14T09:13:11.977109Z**。本轮有界官方发布页/名录页/full XLSX取得，未识别具体更晚冲突快照；不声称全球无更晚。full XLSX1062379bytes/SHA `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`，14170唯一主码。40名称候选含benchmark mismatch，35已覆盖/5missing；**actual全target基金/份额总数unknown，82仅已评估精确行**。

| 分类 | 数量 |
| --- | ---: |
| CURRENTLY_AVAILABLE / OFFICIAL_CURRENT_POSITIVE | 22 |
| CURRENTLY_AVAILABLE / NO_CURRENT_RESTRICTION_PUBLISHED | 0 |
| TEMPORARY_CURRENT_EXCLUSION | 22 |
| INELIGIBLE | 18 |
| UNRESOLVED | 20 |
| 独立missing vectors（不入82） | 5 |

五missing：`007721/018043/513110/019524/019736`；513110管理人华泰柏瑞、019524原A label保留，尚未伪造完整份额。22正面/22临时/18排除继承reviewed观察日期及逐份额证明，本轮并非22次当前刷新；总体重评截止09:31:46.415711Z不覆盖每行原检查截止。已知广发10月15日暂停为future_constraint，不提前改10月14日状态。

20未决的实际剩余：南方016452/016453/021000历史大陆个人自身直销及前五前提已闭合，但当前限制检查未完成；易方达8/国泰2保留既有身份/class/currency/benchmark，缺个人自身直销/当前限制链，不再强制重取最新法律或当前正面公告；嘉实5缺benchmark/target及个人直销/当前证据；摩根017642现钞表为空、019175币种/首笔追加门槛冲突保持。摩根限额公告签署/生效是2026-07-27，路径20260724不作公告日。逐代码七前提、hash/locator/date见[v10评估](SOURCE02-user-alignment-assessment-20261014.md)及[矩阵](SOURCE02-direct-sales-assessment-20261014-v10.json)。

完整性剩余只在固定快照内：target/隐名或反向feeder/所需siblings映射、20未决、5向量；不要求给全部14170非目标基金取得法律benchmark，不保留未来发布永久阻断。后续新基金/增类/更名/feeder在新manifest revision纳入，旧accepted/history不改。v10为ASSESSMENT，未替换accepted complete manifest。

Recurring **NOT_ADMITTED_NOT_IMPLEMENTED**。富国/摩根事前书面同意条款对私人周期raw/provenance复制/检索储存的适用及其他来源角色/端点/频率条款仍未闭合；未假称明示许可，不借SOURCE01/UDR005，缺许可也未泛化为全面私人事实观察禁止。条款不是唯一阻断：snapshot内精确关系/向量仍缺。SOURCE02 **NOT_PASS**；WU014/016未到实现、tests/code review/fresh backend/integration。

## SOURCE05 一次capture与独立安全分析

工具Work `767a7fc239c672325d14a2b556b8b59b3d10f1af`、main `d70e9f5262f69490d8e1bfc7784c922b4db96ba6`；最终工具review PASS0，65 full与9affected PASS/exit0。F1动态opaque键导出、F2阻塞DNS及prefix残余以普通补充提交修复，旧FAIL保留；全局K02/value规则不改。

唯一非退款机会，固定匿名URL/七字段/机构0002/quotationDate2026-10-14；一次resolver invocation、numeric TCP/POST/HTTP200、application/json/identity，269317完整bytes；SHA `b58bd5aeb4023af46a54c8a97f9e0bb7b72a8d8de4139c9a9bcb854d8d571a07`，无prefix冒充完整hash、无retry/其他机构/date-range/登录/client cookies/proxy/redirect。全DNS公网、peer前后/TLS验证、connect5/read10/wall30/host5秒/2MiB保持。运输开始10:44:27.539099、完成10:44:34.212489 UTC。

完整raw仍仅当前用户LOCALAPPDATA私有quarantine，owner-only目录/文件ACL、非reparse/hardlink、非配置sync/backup、not-content-indexed均复核；Git/DB/BodyStore/fixtures/logs/telemetry/chat无raw值。未触发销毁：完整scan/context未发现可建立的实际密码/OTP/session/auth/私有账户材料，不声称未知编码的形式安全保证。若以后实际禁止材料成立，精确hash文件exclusive handle覆盖/flush/delete/absence受审流程保持，不声称SSD/NTFS法证擦除。

全12211节点及218行后续内容检查，无K02早退。唯一真实触发`$.cashBondList[].issuerAcct`，218条11字符、letter+10digits、31distinct；与31公开发行主体组一一关联（106国债/15国开/18农发/9进出/70地方27组），支持机构发行人service reference的强上下文推论。**正式编码字典/账户类型/认证用途UNKNOWN；未提出或应用一般K02修正，旧不留存body不由新hash重构。** 18个bondFeatureEn高entropy均为公开英文分类短语；扩展全值敏感模式0hits。分析详见[G记录](SOURCE05-quarantine-evidence-20261014.md)和[独立上下文](SOURCE05-quarantine-context-review-20261014.json)。

真实issuerAcct字段名新的primary discovery2次工具/4查询无合格字典，只排除无关中债指数文档；internal web HTTP数不可观察，additional guarded quote/detail/GET0；不把搜不到当无合同、不借无关指数价格单位。

## 严格schema与H review

首版[S05-REAL-OBSERVED-STRICT-v1-NOT-ADMITTED](SOURCE05-real-strict-schema-20261014-v1.json)已定义exact结构、required/nullable/types/nesting/unknown政策，并完成fresh independent准确性/fixtures review；48合成cases PASS/exit0。顶层cashBondList/newIssueBondList均required non-null arrays；cash218OBJECT，newIssue仅empty已观察。cash row55required-observed，36NULL-only/17STRING/2INTEGER，optional0，无row内nested对象/数组。future未知field/type/null/nesting及非空newIssue均fail closed；max string length受限，观测min不是语义合同。

合成55字段正例仅STRUCTURE接受；overall security仍被issuerAcct K02阻断。known-shape内敏感正例仍在K02之后完整V01..V06检出；未知字段/敏感key/坏JSON负例拒绝。fixtures不包含real quote值、issuer标识或raw。该review PASS只证明候选与测试准确，**生产strict schema NOT_ADMITTED，BodyStore admission NO/写入0，accepted quotes0，新计算inputs0**。

## SOURCE05 业务语义与实施门槛

| 项目 | 实际状态 |
| --- | --- | --- |
| provider/机构selector/投资者方向/full-price展示 | 既有官方支持保留；不重开 |
| 价格分母/per100 | UNKNOWN / 阻断 |
| quote currency | UNKNOWN / 阻断 |
| 每返回行业务日期 | quotationDate/Str等218行均NULL，未提供已证明date |
| requested quotationDate binding | 未证明；请求意图不能代行业务日期 |
| curTimeStr | 8char time-only；精确事件/date/zone未闭合，TIME_ONLY_UNZONED |
| cash no-quote | 未观察完整cash空案例，合同UNKNOWN；newIssue空不可代用 |
| one-sided/suspension/stale | 未证明，lag NOT_EVALUATED，无FRESH合成 |
| 多个真实normal cycles | 合格0；一个不同payload不等于正常发布事件/date证明 |
| holiday/non-trading | UNKNOWN |

SOURCE05 **NOT_PASS**。WU017无implementation/test/full-backend/integration；未来仍accepted quote snapshot→bond_code→BOND002五类→WU018 generic enrichment→完整输入计算，不hardcode六bootstrap券。UDR005保留有界非商业用户风险接受/remaining terms uncertainty，非source明示许可。

## DAG / 前端 / 系统

WU013/015/018/019已集成，014/016/017未集成，因此020缺这三项，021..027/039..044后继未到达；44node DAG/依赖不改。当前技术前置已齐的unfinished仅014/017，均等source PASS，尚无额外可生产实施WU；允许继续必要官方证据工作，不启动scheduler。

tldraw业务语义USER CONFIRMED；范围目标/容忍带、投资现金与应急现金分离、Pending Allocation仍现金、风险/数据/目标路径分离、策略preview后新不可变版本保持。031..038仍HOLD正式Figma。未来availability UI区分“可申购 · 官网当前已确认”与“可申购 · 官网未见限购/暂停公告”，不曝内部SOURCE ID。016约束只影响执行，不改Strategy target，无自动购买/账户访问/自动基金替换。

Scheduler **DISABLED**；cleanup **DISABLED**；Release **NOT_PASSED**；Deployment **NOT_PASSED**；Gate8/Gate9 **UNCLAIMED**，server NOT_AUTHORIZED。后端树不变，无本轮fresh complete backend；1740PASS/exit0只属该exact unchanged tree历史。

## 精确现金报价row字段（无raw值）

| field | observed type | nullable observed | required observed |
| --- | --- | --- | --- |
| `bizNo` | NULL | YES | YES |
| `bizType` | NULL | YES | YES |
| `bondCode` | STRING | NO | YES |
| `bondFeature` | STRING | NO | YES |
| `bondFeatureCode` | NULL | YES | YES |
| `bondFeatureEn` | STRING | NO | YES |
| `bondMaturity` | STRING | NO | YES |
| `bondMaturityStr` | STRING | NO | YES |
| `bondMaturityStrEn` | STRING | NO | YES |
| `bondNameAbbr` | STRING | NO | YES |
| `buyBestTraderName` | NULL | YES | YES |
| `buyBestTraderNameEn` | NULL | YES | YES |
| `buyDirtyPrice` | STRING | NO | YES |
| `couponIntrstRate` | STRING | NO | YES |
| `curTime` | NULL | YES | YES |
| `curTimeStr` | STRING | NO | YES |
| `distEndDate` | NULL | YES | YES |
| `distEndDateStr` | NULL | YES | YES |
| `distStartDate` | NULL | YES | YES |
| `distStartDateStr` | NULL | YES | YES |
| `issueDate` | NULL | YES | YES |
| `issueDateStr` | NULL | YES | YES |
| `issueInfoStr` | NULL | YES | YES |
| `issueInfoStrEn` | NULL | YES | YES |
| `issueNo` | NULL | YES | YES |
| `issuePrice` | NULL | YES | YES |
| `issuerAcct` | STRING | NO | YES |
| `maturityUnitCode` | STRING | NO | YES |
| `optimalQuotationInst` | NULL | YES | YES |
| `optimalRepoIntrstRate` | NULL | YES | YES |
| `quotationDate` | NULL | YES | YES |
| `quotationDateStr` | NULL | YES | YES |
| `quotationInst` | NULL | YES | YES |
| `quotationTime` | NULL | YES | YES |
| `quotationTimeStr` | NULL | YES | YES |
| `remTerm` | STRING | NO | YES |
| `remTermByDay` | NULL | YES | YES |
| `remTermEn` | STRING | NO | YES |
| `repoCode` | NULL | YES | YES |
| `repoDirection` | NULL | YES | YES |
| `repoIntrstRate` | NULL | YES | YES |
| `repoNameAbbr` | NULL | YES | YES |
| `repoTerm` | NULL | YES | YES |
| `repoTermByDay` | NULL | YES | YES |
| `repoTermCode` | NULL | YES | YES |
| `repoTermDay` | INTEGER | NO | YES |
| `repoTermEn` | NULL | YES | YES |
| `repoTermYear` | INTEGER | NO | YES |
| `sellBestTraderName` | NULL | YES | YES |
| `sellBestTraderNameEn` | NULL | YES | YES |
| `sellDirtyPrice` | STRING | NO | YES |
| `termUnitCode` | NULL | YES | YES |
| `traderCode` | NULL | YES | YES |
| `traderNameAbbr` | STRING | NO | YES |
| `traderNameAbbrEn` | STRING | NO | YES |

审查收据original byte SHA、每阶段Work/publication/integration SHA、source2截止/来源、capture MIME/size/hash、全部门槛与测试日志hash均在机器包；仓库metadata镜像只按Git规范LF校验，official raw/外部作者原件仍按原字节。最终返回候选仍须fresh exact-SHA独立review零实质后普通集成；发布后seal核验最终main/remote/clean/frozen/backend及private marker/ACL/hash，不复制raw。
