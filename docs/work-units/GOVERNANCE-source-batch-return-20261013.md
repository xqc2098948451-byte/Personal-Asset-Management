# Governance + Source Execution Batch — 返回包

执行起点：`cdc64ac1d720b7e97e8fac09a89f42f64ad8ec26`；Repository `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`。按用户十二阶段指令及 standing authorization 执行普通 Git 治理。最终 main SHA 在本文件审查、提交和发布后，以外部封存记录 `D:/Asset Manage/continuation-evidence/batch-20261013-final-return.json` 及远端核验为准，避免文件自引用自己的提交 SHA。

## 治理决议和发布链

| 对象 | 普通提交 / 独立审查 / 发布结果 |
| --- | --- |
| UDR-005、UDR-006、GOLD-004解释 | Work `c8cac5d6c31333ff8125e5a9777cf40f0a93f501`，parent为执行起点；独立 PASS / 0 findings，已集成 |
| ACR-006 / Architecture V7 | Work `c19f745dced3933a83509fd830e1a3cebc62416f` 独立 PASS / 0 findings → metadata publication `8bdb7bcc976aab265e40258e5c32aff7620d914e` 独立 PASS / 0 findings，已集成；角色生效 |
| IPCR-003 / Plan V4 | Work `2b5b6c780f5911ba031fb29fcfd5064b5943c718` 独立 PASS / 0 findings → publication `392b31997d2f371624013915ab0d56e34a8a2760` 因状态页顶部版本未同步而独立 FAIL / 1 P2 →普通补充 `b726daae185986896a260edb10c4418f58d73edb` 独立 PASS / 0 findings，已集成 |

产品/前端 V2 的 BCR-001、Architecture V6 的 ACR-005、Plan V3 的 IPCR-002 已完成链保持不变。未创建新 BCR。当前冻结 authority 为 Product/Frontend V2、Architecture V7、Plan V4；三个 manifest 分别固定 6 / 29 / 11 正文。ACR仅4正文变更、1新增、24继承；IPCR仅3正文变更、1新增、7继承。44 WU、73 unique primary mapping、100 DAG edges及Gate1–9规则保持不变。`.gpt-codex` 继续是不可修改的档案。

UDR-005 精确状态为 **USER_ACCEPTED_BOUNDED_NONCOMMERCIAL_USE / RESIDUAL_TERMS_UNCERTAINTY**。仅个人、非商业、本地私用，限定实际持有/当前农行相关券及必要数据；不转售、公开再分发、外部API、全市场或批量历史收集。来源 terms 仍 UNRESOLVED，未变为 EXPLICIT_SOURCE_PERMISSION_GRANTED；以后明确禁止适用用法的条款优先并停止对应收集。

UDR-006 记录初始每日配置时区 `08:00–19:00` 含两端、每小时最多一机会、每适用source scope最多12次。保留更低来源预算/backoff、无突发补采/重试风暴、无无关券收集。未来记录 scheduled_at/fetched_at/可验证业务时间/原响应及业务字段hash/changed状态，并仅基于充分运行证据建议降频；增频另审查。**当前只有政策记录，production schedule DISABLED；metadata/runtime未在本批实现。** 来源、adapter及前置WU批准后才可开启。

GOLD-004 的必要性条件、MD-02 的 T1基金NAV/T2参考以及WU-015已允许黄金参考可选。解释经独立审查，**NO_BCR_REQUIRED**；000307精确份额官方NAV、日期/status、当前持仓估值和黄金配置/风险行为保留，不建设仅为核心估值使用的独立黄金行情collector。SOURCE-01准入要求不降低。

## SOURCE-05：角色生效，语义和生产准入待完成

ChinaBond为农行公开双边报价主候选；ABC官网在安全访问时 fallback/cross-check。provider与quote institution逐字段分开保留；SOURCE-06单独提供合同/conventions。原ACR-002/003/004的POST仍限于手工隔离assessment，不授权production transport、完整响应留存、adapter或轮询。将来生产合同变化仍须最小ACR及独立审查。

[语义报告](SOURCE05-semantics-batch-20261013.md)最终候选 `b9117bd522c37be1eeb59b64f26fdb88ef878654` 修正了原 `3b6d72c864712b003db33aad79bde1d4d92802e8` 中误用旧五券阶段的问题；更正后的ACR-004安全投影实际覆盖六券，2604103也有报价候选。精确独立审查和原失败回执保留。

已有机构selector0002/逐行ABC_MATCH、页面投资者buy→sellDirtyPrice与sell→buyDirtyPrice、全价标签。剩余准入缺口：生产机构/方向契约、完整11字段、报价价格分母/face unit、币种、原始业务日期/时区、官方buy/sell YTM、正常周期/休市及稳定性、生产source-use/留存范围。`curTimeStr=15:20:35`仍 TIME_ONLY_UNZONED；quotationDate仅UI/请求参数，无官方语义证明绑定返回行日期，未建立日期绑定，lag NOT_EVALUATED，不能生成FRESH。

本批无ChinaBond新POST。单一新ABC规则PDF原客户端GET因non-public DNS在HTTP前拒绝，无response/status/body且无重试；web只作链接发现。SOURCE-05仍 NOT_VALIDATED，业务quote observations为0。

## SOURCE-02：未解决直销份额定向续查

仅按CSRC候选骨架→官方管理人/现行法律文件核对未解决份额，不找通用供应商、不要求第三方销售。最终[报告](SOURCE02-unresolved-followup-batch-20261013.md)、[v6份额表](SOURCE02-direct-sales-share-class-pool-20261013-v6.csv)、[v9候选表](SOURCE02-direct-sales-candidates-20261013-v9.csv)由原 `51880418aef90b4680c4800a7b7a61c3626dc9a6` →补充 `a998a00a4da7f778878d880a9751a5a1c53a534a`；原硬编码HTTP200 finding已关闭，最终独立 PASS0。

| 份额层 | eligible | temporary | 缺直销证据 | 身份未解决 | ETF排除 | 基准不符 | 总数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| S&P500 | 0 | 5 | 7 | 0 | 4 | 1 | 17 |
| Nasdaq100 | 2 | 5 | 22 | 4 | 11 | 0 | 44 |
| 合计 | 2 | 10 | 29 | 4 | 15 | 1 | 61 |

019547 A/CNY、019548 C/CNY保持eligible；未重复请求/重开其分类。博时两组十份额已有大陆个人管理人直销证据，但当前全面暂停，故仅temporary。原v5/v8旧列不覆盖，新增跟踪字段保留新证据。已有份额未解决33行；跨管理人的目录后新份额、更名/联接遗漏及两池完整当前覆盖尚未闭合。

40主候选：S&P500 11（0 eligible/1 temporary/4缺直销/1身份未解决/4ETF/1基准不符）；Nasdaq100 29（1 eligible/1 temporary/9缺直销/7身份未解决/11ETF）。主候选不能代替精确份额。

原批26 GET及2沿用产品只能支持原PublicHTTP成功2xx，精确status UNKNOWN。补充无新请求；42原文件/helper/log逐hash保留并追加correction。CSRC目录仍截至2026-06-30；博时769产品目录仅12目标相关已知代码，不证明跨管理人完整性。SOURCE-02 NOT_VALIDATED，未写入生产universe或source registry。

## SOURCE-01：六基金真实业务日期推进

[披露报告](SOURCE01-evening-disclosure-batch-20261013.md)在同日22:54对原5个精确官方目标各一次GET，覆盖六基金。实际transport observer记录5次200。与18:16左右原件比较：

| 精确基金 | 先前NAV日期→本次日期 | 本次单位NAV | 本次累计NAV |
| --- | --- | ---: | ---: |
| 016452 | 2026-10-09→2026-10-12 | 2.3598 | 2.3598 |
| 000307 | 2026-10-12→2026-10-13 | 2.9621 | 2.9621 |
| 020602 | 2026-10-12→2026-10-13 | 1.1054 | 1.2044 |
| 021707 | 2026-10-12→2026-10-13 | 1.0751 | 1.1038 |
| 019172 | 2026-10-09→2026-10-12 | 1.8053 | 1.8053 |
| 017641 | 2026-10-09→2026-10-12 | 1.7237 | 1.7237 |

这是各基金一个新业务日观察，不是六个独立每日运行周期；首次实际发布时间仍UNKNOWN，不以fetched_at代替。原/新body、日期/NAV定位及规范化业务字段hash保留。当前完整法律版本、source-use、单位/渠道绑定、日历、正常/休市和跨周期稳定性未完成；SOURCE-01 NOT_VALIDATED，已接受业务NAV observations仍0，历史42/6/32/4字段验收不回写。

本批helper各目标独立client导致两次eFund同host未共享5秒预算；已封闭阶段并追加真实operational annotation，不补发请求，不宣称rate-budget/stability PASS。离线初次分析列位置断言失败也保留，定位修正后完整分析exit0。后续helper必须共享host预算；本批原件不因操作限制而覆盖。

## SOURCE-06：实际六券字段组合

仅实际券，ChinaBond/ChinaMoney公开基础信息加针对性issuer/MOF资料填缺，不建全市场合同/惯例数据库。最终[报告](SOURCE06-contract-followup-batch-20261013.md)和[132行表](SOURCE06-contract-field-matrix-20261013-v2.csv)由 `120ed23906bf3a1351c2d8fec2f5b56b90d45a34` →更正历史文件数的补充 `9806fc5be4d02ddc156dfd4c619f5a0d005159b0` →明确本地CRLF/Git LF字节哈希区别的补充 `bfab58659ae707f741c5f230e488236c4e161248`；CSV内容和原证据保持不变。旧2604106负证据不覆盖；当前第六券2604103身份分别保留。

| 实际券 | ACCEPTED历史字段 | AVAILABLE_NOT_YET_VALIDATED | MISSING |
| --- | ---: | ---: | ---: |
| 250420 | 2 | 9 | 11 |
| 230407 | 0 | 1 | 21 |
| 250220 | 0 | 8 | 14 |
| 269953 | 5 | 6 | 11 |
| 2604103 | 0 | 8 | 14 |
| 260016 | 7 | 5 | 10 |
| 合计 | 14 | 37 | 81 |

ACCEPTED仅具日期的历史发行人/MOF显式事实，未接受当前完整BondInstrumentRevision。六券各22字段，current revisions / business quote observations /完整BondCalculationInput / QuantLib调用均0。缺complete schedule、具名day-count、settlement/evaluation、payment calendar、compounding、ex-coupon、结算日现金流和irregular-period applicability等均保持MISSING，依赖指标NOT_EVALUATED；不猜“通常中国债券惯例”、不把票息频率当复利、发行价当本金。

五类别接受规则保持：实际六券只涵盖国债/国开/农发三类，地方债/进出口行暂无实际selector，不能以三类替代五类checkpoint。新增11 GET=9次原client成功2xx（精确status未保留）+2次HTTP前DNS guard拒绝，0POST。旧503/412/downgrade/404不重试，冻结安全合同不弱化。SOURCE-06 NOT_VALIDATED，WU-018未完成。

## SOURCE-03、FX、EID/AMAC与未关闭边界

S&P500/Nasdaq100及独立黄金T2参考可明确 NOT_EVALUATED / UNAVAILABLE_AS_ALLOWED，不阻止身份、直销池、官方基金NAV或基于NAV的估值。SOURCE-03未升级，也未新增主动参考collector。

FX仅对真实非CNY估值暴露启用。已识别实际基金CNY身份不等于完整持仓暴露清单；本批没有导入持仓/数量或假定全资产CNY，没有新增不必要的active FX dependency，也从不假设FX=1。SOURCE-02中的USD候选份额不等于用户实际美元持仓；若未来真实非CNY暴露出现，另验证适用FX source/dated semantics。

EID仍为高价值集中披露候选，default TLS阻断保持，未重试/降低TLS或采用历史HTTP入口。AMAC仅用于manager identity/官网映射/行业sanity，不能当逐基金universe manifest。

开放边界为各SOURCE的许可/当前版本/业务时间/单位/周期稳定性/完整池覆盖、债券精确conventions及当前合同revision，以及生产POST/证据合同。若新认证/付费/信任边界、安全弱化、明确禁止terms、重要身份冲突或实际冻结scope必须变化，应单独停止对应操作并审查；本批未跨越这些边界。生产adapter/scheduler未实施、cleanup DISABLED，SOURCE/release/deployment/Gate8/Gate9未晋升，server NOT_AUTHORIZED。

## 实际验证和后续独立可执行工作

完整backend命令使用 main 自己的Python3.13.16：`backend/.venv-current/Scripts/python.exe -m pytest -q --junitxml=.../batch-20261013-main-full-backend.xml`，cwd为 main/backend，运行SHA `8bdb7bcc976aab265e40258e5c32aff7620d914e`；2026-10-13T15:14:45Z开始，15:37:21Z完成，**1600 passed，0failed/0error/0skipped，exit0，1354.51s**。运行前后main、clean状态和backend tree `6647b8c5efa6bd8bf3998804188fbde43c3c2d75`相同，最终docs集成也保持该树和ops不变。

封存 `D:/Asset Manage/continuation-evidence/batch-20261013-main-full-backend.seal.json`，SHA256 `727cc9e74ad14cb92310c9dc6c69d56f5f9629cdc2b364aedd929276e80b2290`，包含XML/log/preflight/completion/exit各hash。main运行入口 targeted tests此前3passed/4.28s/exit0。较早将main runtime用于另一worktree的完整运行仍 **1598pass/2fail/exit1**（两个default/relative dev入口找不到该工作树runtime）；未改代码，经正确cwd/runtime的新完整运行验证。更早历史中断保持 **INTERRUPTED / NOT PASS**。没有把这些原记录改写成PASS。

已实际执行各来源离线body/hash/locator/日期/列保真/计数核验、git diff check和三个manifest逐blob核验；backend/frontend/ops/研究/档案树不变。独立review具体receipt及hash由外部最终返回记录汇总，包括FAIL和普通修正链。前端代码未变化，未额外声称前端测试运行。backend PASS仅是回归证据，不替代source/release/deployment验收。

下一步技术前置已完成的仍只有 **WU-013 / WU-014 / WU-015 / WU-017 / WU-018**：分别继续当前法律/NAV自然披露证据、未解决直销份额与完整性、T2可选/真实FX条件、报价业务时间/单位契约、实际券精确合同/conventions。停止的是已封闭失败目标或具体未审生产边界，SOURCE-06不阻塞其余四WU。下一自然披露窗口前不重复同窗GET；不重试DNS/Clash、EID TLS及原503/412/downgrade路径。WU-020及后继仍待SOURCE adapters/前置WU，不能因本批回归PASS提前开启。

## 精确候选独立回执

下列最终回执均为PASS / 0 findings；此前FAIL/备注及普通补充链仍保留。回执在 `D:/Asset Manage/continuation-evidence/`，最终返回JSON记录全部文件hash。

| 对象 | Receipt文件 | SHA256 |
| --- | --- | --- |
| Decisions | `independent-decisions-c8cac5d-review-20261013.json` | `b228c6047716e3dd702d1655e7425c3027e18e7fc9e42751f74fbd41616d12bf` |
| ACR-006 work | `independent-acr006-c19f745-review-20261013.json` | `de9312d31355dcd8396b2c3d1b05af4ade584a6b6381e151bb29c714d831967b` |
| ACR-006 publication | `independent-acr006-publication-8bdb7bc-review-20261013.json` | `93bc391a3357e1d020813c15fbcbb75e569a033f35206146be18604a4c893a6c` |
| IPCR-003 work | `independent-ipcr003-2b5b6c7-review-20261013.json` | `daaffcea75bc894f1aacce1f8d1ac9d6e2e9c82204710bb67f13e0005306597e` |
| IPCR-003 corrected publication | `independent-ipcr003-publication-b726daa-review-20261013.json` | `efaf0042bd749c3ebd94223260383c4a4e2f6c76e7e9b73457fe749a8df92672` |
| SOURCE-01/05 final | `independent-source01-source05-b9117bd-review-20261013.json` | `70bfa90093fe5feb80884a1e6c6e912bc5a18c2b60eb1b592e9ffaf6a73c5d1f` |
| SOURCE-02 final | `independent-source02-a998a00-review-20261013.json` | `29056b39a74d66a524570dc9a72b7e541c7dd3317d3212d2a90914aea404efa0` |
| SOURCE-06 final | `independent-source06-bfab586-review-20261013.json` | `974853483aa867c95126c850486220b8681c317b0114422c56d28f18c89602de` |
