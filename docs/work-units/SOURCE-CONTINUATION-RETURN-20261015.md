# SOURCE continuation：A–L 回传包（2026-10-15）

结论：本轮仅将独立受审的治理及部分来源证据普通集成至 main。SOURCE-02、SOURCE-05 仍 NOT_PASS；新传输候选同时间授权根因第三次失败，STOPPED / NOT_ADMITTED / 未集成。WU-014/016/017/020 未实施，前端 WU-031..038 仍 HOLD。本文不把准确性 review PASS、定向测试或环境探针当作来源/生产准入 PASS。

用户原始 consolidated instruction SHA256：`c6bfbc211f96c6b6c686d2f776b197fec07240eecac21b07a7f30fd645caff23`；权威起点 main `81c7ea4a27189bfc3681ff63246d365ef3682160`。受审作者文件中的 candidate/pending 等描述保留各自时点；本回传包及独立回执给出其后实际接受范围。

## A. MAIN / 基线

- 本文构建前 main：`9ff2370d3bda4519d9aae3168e33611c11a0c436`；本文仍需 exact-SHA 准确性 review 与普通集成。**最终 main/远端实时一致/clean 以发布后外部 seal 为准**：`D:/Asset Manage/continuation-evidence/continuation-20261015-final-seal.json`。不能将构建前 SHA 冒充本文自身最终集成 SHA。
- Product/Frontend V3、Architecture V12、Implementation Plan V9，均 FROZEN / PUBLISHED；冻结正文57份（7+34+16），最终逐 blob/HEAD/worktree 核验结果写入 seal。
- main backend tree：`ccccfc77c8c7a7dc78e59707830e12bdd15d677d`，与起点完全相同；frontend/ops/.gpt-codex 也必须在 seal 中与起点逐树比较。.gpt-codex 为 ARCHIVED bootstrap evidence，未改。
- 既有 1946 PASS 仅适用于该 unchanged main backend，是先前封存结果。本轮 docs-only 未跑 fresh full；新候选不能继承1946。

## B. SOURCE-02 mapping

| 项目 | 已独立受审结果 | 边界 |
| --- | --- | --- |
| 既有目标/联接关系 | 13/13 | 新增016532→159501、019524→513110；不是全体反向联接集合证明 |
| 既有主码管理人 | 40/40 | 新增159501→嘉实基金管理有限公司；不是所有目标产品数 |
| 完整目标基金数 | UNKNOWN | 固定官方2026-06-30快照内的闭合筛选仍不足 |
| 完整所需份额数 | UNKNOWN | 主码/类别/币种/历史变更完整向量未齐 |
| 完整S&P500 / Nasdaq100池 | UNKNOWN / UNKNOWN | 不将307发现行、40名称主码、38 known候选当作完整范围 |

证据 Work `68c9d51ea58289bbcefd5797a181d2f8c10c336e`，准确性 review PASS/0 material（368/368机械核验），集成 `ed5cdfb1768b15031f472e937593594d633d006f`。见 [closure assessment](SOURCE02-closure-assessment-20261015.md)、配套 JSON/307矩阵/82行/40管理人 CSV。

补充 universe audit Work `697b4fa0b76b066b2599f10c0156628c88f98740`，独立准确性 review PASS/0 material，集成 `9ff2370d3bda4519d9aae3168e33611c11a0c436`。官方快照精确表头只有“序号/基金代码/基金简称/设立日期”，不含法律全称、类别或目标指数。复用原件将007896、012535、018475、159202新增为**排除候选**，与原096001不交叉；307行投影38 known / 5排除候选 / 264未法律筛定发现行。按简称给264行作的发现分组不能充当法律排除。最小完整性缺口是适用于该固定快照的权威分类/目标及联接覆盖依据；不要求证明快照后世界上再无新基金，也不要求无差别逐份检索所有合同。见 [universe audit](SOURCE02-universe-audit-20261015.md)。

## C. SOURCE-02 分类 / missing / terms

82行独立受审分类：OFFICIAL_CURRENT_POSITIVE **22**、NO_CURRENT_RESTRICTION_PUBLISHED **0**、TEMPORARY_CURRENT_EXCLUSION **26**、INELIGIBLE **18**、UNRESOLVED **16**。只将嘉实016532/016533/016534/016535在精确身份、币种、法律连续性及个人自身直销成立后，结合已受审当前全面暂停转为临时排除。新旧两种 available evidence_basis 仍分离；本轮未使用 absence 规则。

16未决：003718、003722、012860、012861、012870、012871、016452、016453、017028、017642、019175、021000、021838、160213、161125、161130。南方3行不重复历史直销证明，仅当前检查仍是空模板/失败；易方达历史人民币自身直销及个人外币未开通法律范围已有补证，但当前/连续性未充分；国泰160213补历史个人自身直销但完整类别/current仍缺；摩根017642 cash渠道、019175币种/首笔/追加冲突均保留。失败访问不是“未见限制”。

| 独立missing vector | 已证明部分 | 未闭合部分 |
| --- | --- | --- |
| 007721 | A007721/C007722/D022523，人民币；S&P500 FOF目标 | 完整连续性、个人自身直销/current |
| 018043 | A018043/C018044/D022525，人民币；Nasdaq100 | 完整连续性、精确个人范围/current |
| 513110 | 华泰柏瑞场内ETF目标，人民币/上交所 | 无需虚构OTC份额；其联接向量另行判断 |
| 019524 | A019524/C019525/I022664，人民币；目标513110 | 完整连续性、个人自身直销/current |
| 019736 | 官方索引/搜索保留线索 | 精确法律原件实际打开失败，仍未闭合 |

recurring-use=`NOT_ADMITTED_NOT_IMPLEMENTED`：发现、normalized fact留存、raw证据留存和周期生产检查分别判断，未声称来源明示许可。它尚非唯一 blocker，因此未将数据缺口伪装成仅待terms决策。**SOURCE-02=NOT_PASS**，accepted manifest/history未替换。

新增PCF原始公开响应74,145bytes，SHA256 `dd4c21f597050063e0af3357bf9f5b93c0765ad9a309df4eb1e3133797adedc9`。首次目录bootstrap/继承ACL问题、之后纠正时点、WEB_TEXT_ONLY法律摘录无PDF原始hash及跨文档摘录错误修正均保留在作者包及普通历史commit；不声称从创建起原子私有，也不伪造原PDF字节或视觉核验。

## D. WU-014

NOT_IMPLEMENTED / SOURCE-02前置未满足；implementation SHA、targeted、code review、fresh full、integration 均 NOT_REACHED。未发布部分 FundUniverseSnapshot，未覆盖最后完整manifest；未用 discovery 矩阵冒充 production manifest。

## E. WU-016

NOT_IMPLEMENTED / 等WU-014普通集成；implementation/tests/review/full/integration 均 NOT_REACHED。main backend tree与起点一致，StrategyVersion、allocation ranges、DCA战略目标未被本轮更改；没有自动替代/申购/订单或金融账户访问。不得把“无改动”写成已实现WU-016。

## F. 新传输治理

实现前已比较固定受保护application-state文件/SQLite与每用户registry等方案的重启、多进程、原子性、ACL、父命名空间替换、crash、身份一致、可测试性及Windows兼容性，选择固定每用户registry单一操作ledger。研究附件：`D:/Asset Manage/continuation-evidence/source05-new-budget-options-research-20261015.md`（SHA256 `e998b414c597932a0824ef2c9b32801a42bd1f1c1b9b22f1027811f5fd617390`）。

新架构将 network、source/host budget、response security/schema、BodyStore、quarantine 五责任分离。固定进程TokenUser SID的HKU 64bit路径 `Software/PersonalAssetManagement/SourceBudget/v1`；source固定 `SOURCE05-CHINABOND-ABC-v1`，canonical host固定 `www.chinabond.com.cn`。Global mutex按SID+host摘要共享，GET/POST共用host5秒/Retry-After，QUOTE_POST另有3600秒及08:00–19:00、每小时最多一次/每日最多12机会。role是记录/政策维度，不得生成第二套host mutex。DB/仓库/CWD/证据路径不参与身份。仅操作metadata，不含quote JSON/issuerAcct/价格/持仓。

| 治理 | Work / fresh security review | 发布 | 普通main集成 |
| --- | --- | --- | --- |
| [ACR-011](../architecture/changes/ACR-011-source05-layered-transport-source-budget.md) / ArchitectureV12 | `b46056f39fdf8ec0dba327f56ebfef9d07682be7` / PASS0 | `4f42b1e4e89727cc644ad350d4fde9f924474193` | `a2069cc4510447069ef141991956cf00b2c5e661` |
| [IPCR-008](../implementation/changes/IPCR-008-source05-layered-transport-source-budget.md) / PlanV9 | `c366e83a0c1a691c958f094762ce1570df190a52` / PASS0 | `16dea4547645c860045499c732882205a4ba562e` | `585324dbf87fe19d44f1a41375065dc2cf7fdbf6` |

旧Wave8 `5f8547d6d54b743bb164ecb1a5de19e25d1a572c` / backend `2194f8c46140472b7552e62fabbcba27c402584c` 同F5三失败永久STOP，branch未修复/重试/集成。新实现从治理集成后独立branch启动，不复用该STOP分支。新治理PASS不自动承诺新实现通过。

## G. 新传输实现 / 失败与测试

隔离branch `source05-layered-transport-20261015`，最终候选 `54e0525616dfc895d0c43043b8a8b128fe154601`，backend `271c4da22065576c5385d65070438329ff3c1682`；ordinary commit/push保留全部原失败。**STOPPED / NOT_ADMITTED / NOT_INTEGRATED**，main未含这些runtime，不再patch/retry/merge。

固定POST七字段/0002、public DNS全部地址检查、数字IP连接/TLS前后peer、显式系统信任TLS、拒proxy/auth/cookie/redirect/retry、DNS5s/connect5s/read10s/total30s、header/body/完整性界限、2MiB限制独立实现；response纯校验仅strict v1及既有exact issuerAcct例外，globalK02未弱化，AcceptedResponse不发布业务行或source date/time，不写BodyStore/quarantine。GET经同ledger且发送trace验证，无测试字串绕过。

| 证据/门槛 | 实际结果与限制 |
| --- | --- |
| 当前fresh协调targeted | **360 PASS / 0 fail/error/skip / exit0**，`source05-new-completion-debt-green-20261015.log/xml`；含policy与原网络/response/schema/K02/GET/既有合同，非full |
| 当前strict budget/native | **48 PASS / 1 FAIL / 0 error/skip / exit1**，`source05-new-budget-post-debt-strict-20261015.log/xml`；唯一FAIL是真实symlink Win1314，未skip/xfail |
| path/DB/parent | ordinary/extended、不同operator DB、调用方父目录替换的真实合成文件测试PASS；身份固定registry不依赖文件名 |
| ACL/link/multiprocess/restart | 真实restricted token SET/DELETE/rename拒绝、REG_LINK、mutex squatting/abandoned、hardlink、junction/reparse、双进程/重启/crash及双钟测试PASS；restricted token不是另一真实用户登录；symlink未完成不能由junction替代 |
| 第一次fresh code/security review | exact `628155708cbe9a5fb9f2e39d1787a4980a5acc02` **FAIL，两P1**；321targetedPASS/strict47PASS1FAIL/补充2FAIL，不能叫reviewPASS |
| GET trace修复候选 | exact `f810856ed9ee353365c2c37f3309b88a8b619562` 324targetedPASS，但独立延迟probe4FAIL2PASS；构造6秒旧反例已闭合，guard成功持久化耗时仍可使wire gap0–4.75秒；F2同根第二失败 |
| 当前F2深层修复/复审 | 持久化确认后锚定债务，完成wired请求时保守重置host5/quote3600下界；独立受影响5秒/3600秒间隔PASS；但整点及19:00跨flush后仍错误授权，完整合成POST确认2FAIL。最终独立根因审计归入同一时间授权根第3失败→STOP，不做第四修复 |
| F1 completion不确定性 | **仍未闭合**：free Set成功→Flush失败→补偿poison Set失败，健康子进程等真实约5.005秒仍能grant；违反pending/blocked合同。它不是提前越过3600或重放quote的证据，但仍是实质P1 |
| F1修复可行性探针 | CreateTransaction成功，RegOpenKeyTransactedW返回6801/ERROR_RM_NOT_ACTIVE；合成key清理，pending不变。未实现未验证的TxR fallback、未启动系统RM/改服务权限；无法证明该原子完成路径在本环境可用 |
| fresh完整backend | **NOT_RUN**；严格native与整体安全review未PASS，不能跳过前置跑full包装准入；1946不可继承 |
| 普通runtime集成 | **NOT_PERFORMED** |

根因计数最终独立审计：completion持久化同根 **2次失败周期**；pre-wire temporal authorization staleness **3次失败周期，永久STOP该新实现**。628在client构造前授时；f810在阻塞guard持久化前授时；54虽闭合最小间隔，但整点及19:00时段授权仍基于阻塞write前wall，合成2秒flush后仍错误授权。不同时间predicate不是重置计数的理由。初始54回执曾按F3新predicate拆根，后续独立计数审计明确撤销该归属，全部原回执保留。没有第四修复。重复参数反例/RED复现不另起周期；fixture错误、Win1314和TxR6801逐项保留但非实施根因次数。旧Wave8历史3次STOP不清零、不挪到新根。局部间隔PASS、360targetedPASS均不改变STOP，不能称独立零实质问题或准入。

旧日期固定fixture在实际日期跨日后于unchanged main可复现2FAIL；候选仅把test_bond_contracts的默认event clock绑回场景NOW加微秒序列，断言及生产SOURCE06不改。最初大body pytest ID导致Windows命令环境长度、Mock handler返回None、REG_LINK合成cleanup/DELETE常量、restart reason fixture等失败日志均保留。不能将这些修正隐去或算生产SOURCE05业务证据。各lane零真实quote/private read/BodyStore写为作者操作声明，除具体文件/命令可复核部分外，不声称有完整独立absence审计。

## H. BodyStore

**NOT_ADMITTED / NOT_IMPLEMENTED_NEW_CONTRACT**。transport未准入；独立pre-write contract尚未实现/受审：accepted transport、exact schema、sensitive validation、hash、profile、request semantic identity、capture、retention owner及validation/current/history/pin保护缺一即拒写。候选AcceptedResponse只承载部分验证产物，不授予存储许可；无“transport测试通过即BodyStore通过”的继承。未把quarantine搬入生产。tests/review/full/integration均NOT_REACHED。

## I. SOURCE-05业务十项

Work `96cef25c6a8e45c72fb3acadf0db8a4aff8a4fe0` fresh准确性review PASS0，集成 `6068337a76175101a2fdfd7e0806fd0819e6933c`。新增业务闭合0，既有provider/ABC0002/投资者buy=sellDirtyPrice、sell=buyDirtyPrice/全价/per100/curTimeStr事件含义不重开；issuerAcct正式角色UNKNOWN且禁业务使用。

| 必需项 | 状态 |
| --- | --- |
| quote currency | UNKNOWN；农行2026-1人民币现券规则尚未精确绑定ChinaBond cash字段/版本 |
| row business date | UNKNOWN_NULL_ONLY_OBSERVED；quotationDate/quotationDateStr真实NULL不能填请求日 |
| requested date→row binding | NOT_PROVEN |
| curTimeStr timezone | TIME_ONLY_UNZONED；不构造datetime |
| empty/no quote | UNKNOWN |
| one-sided | UNKNOWN |
| suspension/unavailable | UNKNOWN |
| stale/previous | UNKNOWN |
| genuine normal cycles | **0**；hash/fetched_at变化不能单独计周期 |
| holiday/non-trading | UNKNOWN |

**10 REQUIRED_BLOCKING**。4次web工具/14查询是作者记录，非完整工具审计；8份既有公开原件hash校验，不重取私有报价。见 [business assessment](SOURCE05-business-assessment-20261015.md)、[官方问题草稿](SOURCE05-business-official-questions-20261015.md)及[观察准入提案](SOURCE05-business-observation-decision-20261015.md)。问题未对外发送；N1/N2/H1最多3次仅待审候选，未排期/执行/授权抓取，必须先transport/BodyStore等精确准入及具体机会审查。没有用synthetic fixtures证明上游语义。

## J. SOURCE-05 / WU-017

SOURCE-05 **NOT_PASS**：transport/BodyStore安全准入及10项业务都未齐。WU-017 **NOT_IMPLEMENTED**；implementation SHA、tests、code review、fresh full、integration均NOT_REACHED。没有六旧券码硬编码发布或默认日期/币种/时区；五类政府/政策银行范围、credit排除、issuerAcct禁identity/display/join/calculation/enrichment规则保持。

## K. DAG

WU-020 eligible **NO** / NOT_IMPLEMENTED。WU-013/015/018/019已集成，但014/016/017缺失，无法汇聚；WU-021及后续022/024/025/023/026/027尚无新生产实施资格。下一步是精确SOURCE02数据/terms闭合和SOURCE05传输/存储/业务闭合，不将证据作者工作叫完成WU。当前新transport实现已经第三同根失败，禁止继续修补/复试/集成；如需继续transport，必须由用户另行决定真正的新实现根及其最小治理变化，不能改名重试。F1原子完成、symlink资格及TxR环境缺口仍须在该未来决定中解决；不能以默认降级跳过安全门槛。SOURCE02精确官方补证、SOURCE05官方语义合同可独立继续，但当前有界路径已用尽或访问失败，不重复盲搜/轮询。

## L. Frontend / System

formal Figma=`PENDING_FORMAL_CONFIRMATION`，业务语义USER_CONFIRMED / FrontendV3权威；WU-031..038 **HOLD**。Customer evidence_basis文案仍为“可申购 · 官网当前已确认”和“可申购 · 官网未见限购/暂停公告”。本轮没有前端实现。

Scheduler collection=DISABLED；destructive cleanup=DISABLED；Release=NOT_PASSED；Deployment=NOT_PASSED；Gate8=UNCLAIMED；Gate9=UNCLAIMED；server deployment=NOT_AUTHORIZED。08:00–19:00、最多每小时一次/每日12机会是上限不是目标，未激活采集或cleanup，没有automation。

## 独立回执与外部证据

以下文件均在 `D:/Asset Manage/continuation-evidence/`；hash固定本文所用回执版本。review PASS仅按各自scope，整体transport/source无PASS。本文自己的review、最后docs integration及最终main/remote/clean/frozen在发布后seal固定，避免自引用SHA循环。

| 回执/探针 | SHA256 |
| --- | --- |
| `independent-acr011-security-review-20261015.json` | `ff2ed4cabd733395d684fc8007a8843c1be4e329548e361a7c9ed5ade9869c79` |
| `independent-ipcr008-security-review-20261015.json` | `06e603cb298508753c4479c78785fbc525871ec5a6e22c9db42e1844e3715d11` |
| `independent-source02-closure-review-20261015.json` | `09c5199d4cda789ef844c1d32eafbf409e5c115ae0676cb2fac1489c7485fc4f` |
| `independent-source05-business-review-20261015.json` | `a57e2b54dc17b1a56d1227df0376a6c772a9bb03be188a403f396fb1f256e5d2` |
| `independent-source05-new-transport-security-review-20261015.json` | `de311307ccd8e25ae5e194b1f35cd15adbb9d5281234bd6c19ff65d3299bfb83` |
| `independent-source05-new-transport-security-rereview-f810856-20261015.json` | `c6ac4bbe233c4414b29ef195f5f55259a825977ebdfec47298ecd6e1ed3c5d63` |
| `independent-source02-universe-audit-review-20261015.json` | `a8295d458bb4aaba25a66930e88ace0634c7dde8f17cf866dcf7c0a1ae57e586` |
| `independent-source02-universe-audit-review-final-20261015.json` | `a36812a50a8f3d479b9fe219239bbcd6d190d55031a1e605a6dd174298464fb9` |
| `independent-source05-new-transport-security-rereview-54e0525-20261015.json` | `c34c10be0fa45bbbd44b14aa01a0e10738720608c3c8b2bfba8b85da117019d1` |
| `independent-source05-new-transport-stop-root-audit-54e0525-20261015.json` | `b450e9faecdbcecaa9ff4640cddba53ac00ddb5ddf13033374ef7597d12c230d` |
| `independent-source05-root-failure-counter-audit-20261015.json` | `688fb7eae92e88ff9180b4673ec7db756206da3a89da597031e85c2382685907` |
| `source05-new-budget-task1-evidence-20261015.json` | `54d2318e8660ca3f8f7595ab634135311718f6f07e1a49aa8c9c041878490500` |
| `source05-ktm-feasibility-probe-20261015.json` | `5e2dfd0eded6bef5ff4bb1e1796fb05d9c8d8928293287371e8fa978b7471690` |
