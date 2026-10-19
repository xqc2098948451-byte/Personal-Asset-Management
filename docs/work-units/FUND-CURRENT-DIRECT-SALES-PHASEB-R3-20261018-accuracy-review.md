# R3 Fresh Independent Accuracy Review

结论：**PASS**。审查人：`/root/r3_fresh_accuracy_review`，`fresh_independent=true`。这是研究证据和执行边界审查通过；SOURCE02 仍为 **PARTIAL / NOT_PASS**，29 条业务未决尚未闭合。

冻结输入：`FUND-CURRENT-DIRECT-SALES-PHASEB-R3-20261018-review-input-sha256.json`，SHA256 `b8458173ae0be2ee9486189280d78142c56aa69ee8e1d3c6d725fc92b172d891`；49 个文件逐一匹配。决策行 canonical SHA256 `986fc0f7415286cd5b5e2636d46c22df347fbf6c0881ff58a6b80f29acf95c7b`。初始48文件冻结经实现者修正HTTP方法元数据后已被替代，本签字仅适用于新冻结。

| 检查 | 结论 | 证据与判断 |
|---|---|---|
| 冻结输入与审查边界 | PASS | 独立核对新冻结清单49文件全部SHA256；清单自身SHA256=b8458173ae0be2ee9486189280d78142c56aa69ee8e1d3c6d725fc92b172d891。决策行canonical=986fc0f7415286cd5b5e2636d46c22df347fbf6c0881ff58a6b80f29acf95c7b。初始48文件版本也曾逐项核对；元数据修正后重新审查，未沿用旧签字。 |
| Git来源与main漂移 | PASS | 审查时HEAD为R2提交0ba1fc7e41e3cfa6b1fab8044363543bcc055ec8，分支符合指令。origin/main本地ref为f8755c497314995171a86ea1c009ebcef819b83c，其父为a949d88ca81d8994a033aa795a80c85876ac7181；diff仅9个docs/investment-framework路径。未将其引入研究分支。 |
| 只研究29未决+南方3范围 | PASS | 直接从R2 CSV重算29未决；南方范围目标精确为016452/016453/021000。15个新请求的share_codes_covered均在32目标内；其余47行JSON对象与R2完全相同，非目标没有新请求。 |
| 输入互斥原因 | PASS | R2逐码重算24访问失败、3直销资格、2状态绑定；SHARE_NOT_FOUND_ON_CURRENT_STATUS_PAGE仅别名映射为STATUS_BINDING_INSUFFICIENT，未制造业务状态变化。 |
| 24访问失败的5管理人有界替代 | PASS | 逐一对照path-audit、旧manifest、15个新manifest记录：每家1个保留主路径+2个选定替代路径，最多2个新URL。天弘官网旧raw明确引用cdn-thweb.tianhongjijin.com.cn脚本，发布链有旧raw支持；宝盈同站PDF/产品页、广发同站PDF/公告搜索、易方达公开电子直销两个精确母产品路径均为合理公开替代。华泰另见专项限制。穷尽仅指本轮协议上限，不代表全部可能的官网URL。 |
| 华泰替代B及apex失败的诚实披露 | PASS | A0171为监管网站托管、管理人署名的2026年10月招募说明书，完整旧raw/hash存在；正文确实给出www.huatai-pb.com。它是可复用的官方法律发布材料，不能称为管理人CDN或当前交易状态源。D0013 apex官网NON_PUBLIC_DNS；未找到manager-CDN的限制已在path-audit、主MD与process_limitations明确披露，保留3条未决。 |
| 请求纪律与登录边界 | PASS | 审阅capture源码、队列及manifest：公开域名与DNS/peer检查、TLS验证、trust_env=False、不跟随重定向、不使用cookie/账户/OTP。新请求均GET；广发405后切换另一个公开URL，没有同URL重试。零retry、零redirect、零financial_login，host间隔至少5.200秒；非公共DNS在连接前停止。 |
| 国泰D0011表格与历史直销 | PASS | 已目视D0011-page1.png并阅读完整两页抽取文本：公告日期2025-01-07，表格精确A人民币017028/C人民币017030，两类均调整；直销申购和定投1000元，单日每个基金账户、不同类别合并。内容与保存raw/text和R3E0001/R3E0002一致。此历史金额未填入任何当前limit。 |
| 3条DIRECT_SALES_ELIGIBILITY_NOT_PROVEN是否准确 | PASS | 017028/017030已取得历史exact manager-direct正面证据，但该公告未明确大陆个人适用范围，完整当前普通申购/后续公告检查也未完成。A0165的一般投资者定义/母基金销售机构、T0001公开页及B0055 forInstitution=false/buyDisabled标志提供背景但不构成充分的exact个人自身直销授权及当前许可。160213不在D0011表格中，不能借用同管理人或017028/017030证据；D0012技术失败不等于关闭。三条仍有资格前置未证，互斥主原因保留DIRECT_SALES_ELIGIBILITY_NOT_PROVEN合理；并不表示历史直销从未存在，也不表示INELIGIBLE。 |
| 万家019441/019442的状态与金额 | PASS | 核对D0010 raw中两个精确tr和申购动作URL：curStatus=0、动作标签申购和balance=1000缺乏当前普通申购语义；旧B0018/B0019的基金开放申购赎回位于display:none的新基金通用流程模板，不能当作当前状态。D0015目录第2页也非完整后续公告检查。保留2条STATUS_BINDING_INSUFFICIENT及null金额，未作错误正面或负面判断。 |
| BCR-002与技术失败不转业务负面 | PASS | 79行absence_rule_used均false；20条可购均OFFICIAL_CURRENT_POSITIVE，NO_CURRENT_RESTRICTION_PUBLISHED=0。全部R2 eligibility与R3相同，24技术失败只将未决原因更新为EXHAUSTED，未生成INELIGIBLE/TEMPORARY/CLOSED结论。 |
| 南方3条保持可购及精确范围 | PASS | 检查复用C0031/C0034正文、当前状态证据与R2继承字段：016452/016453各10 CNY、021000为200 CNY；当前业务日期未因目录抓取刷新。单账户/单日、各类分别计算、申购+定投+转入合计有明文；跨直销与代销累计没有明确规则，目录标题不替代条款。三条仍CURRENTLY_AVAILABLE、LIMIT_SCOPE_PARTIAL。 |
| 15请求/26定位/7新raw/62复用 | PASS | 独立重算15请求、5 HTTP200、10技术失败、0重试、0重定向；26条locator记录全部标为仅发现URL且未作业务证据。7份新完整响应raw包含2份405技术响应，不能误读为7份成功业务证据。旧实际引用/路径认证材料63个request ID合并为62个有效raw哈希；577条cache分类重新对照。 |
| URL与body去重 | PASS | 独立按normalized_url忽略HTTP方法比较全部旧有效raw，15新请求与旧有效URL无交集；7新raw body哈希与旧有效body哈希无交集。源码和manifest无重复新URL，duplicate raw downloads=0。 |
| 完整raw、引文、证据绑定 | PASS | verify实际遍历全部260条证据行、111个唯一claim，逐一核对raw/text哈希、官方有效raw、引文NFKC/空白规范化匹配、请求URL及covered code。R2证据行前缀严格原样继承；新增6个唯一claim、11个按share展开证据行。未使用search snippet、第三方代销或登录内容作业务依据。 |
| 79行守恒及分指数 | PASS | 独立重算79行79唯一代码，缺失/多余/重复均0；最终20/28/2/29。SP500=可购4/暂排8/不适格0/未决9；NASDAQ100=16/20/2/20。未声称没有可购SP500。 |
| 重建eligible和NAV exact-code join | PASS | eligible CSV与最终79行CURRENTLY_AVAILABLE筛选逐行相同，20行。NAV输入20个精确代码；SOURCE01总6合约，精确覆盖016452/017641/019172共3，仍需来源17，未借用同parent合约或开展adapter。 |
| 只更新3业务组及元数据 | PASS | R3矩阵237条授权组从最终结果建立；1171条其他组JSON/CSV与R2完全相同，2198条非业务gap行原字段和顺序相同。独立按evidence ID追溯HTTP verb，129 GET、8 GET / POST、8 UNKNOWN_RETAINED_METADATA、92 UNVERIFIED_CANDIDATE_GET；host由实际列出URL生成。修正后的DOC extraction method单列保存，不覆盖网络method；未知历史HTTP信息没有升级为200。 |
| 旧验证器适配可信边界 | PASS | 已阅读适配源码和原断言替换点。Phase B仅扩展获准R2/R3输出命名空间，并在独立证明direct-child docs-only漂移后替换origin/main常量；R2仅扩展R3输出命名空间。原业务/证据/R5断言未改；Phase B --no-write，R2 c.write仅内存收集。新冻结下实际执行verify及legacy均exit 0/PASS，legacy确认961个R5绑定文件未变。 |
| R2/R5/production边界 | PASS | R2清单、baseline输入、SOURCE01哈希均通过；审查时git diff R2 SHA无任何已跟踪文件变化。全部新文件属于授权R3研究artifact边界；R5、旧R2、backend/production adapter、scheduler、frontend、投资框架均未改。 |
| 最终状态与后续责任 | PASS | SOURCE02_BUSINESS_UNIVERSE_STATUS=PARTIAL，SOURCE02_STATUS=NOT_PASS。NEXT_ACTION准确返回Owner具体非技术证据缺口：国泰017028/017030/160213个人自身直销资格与当前状态，万家019441/019442普通申购状态，南方3条跨销售渠道累计规则；另由Owner决定24访问缺口政策。无自动R4。 |

国泰专项判断：D0011-page1.png 已目视核验，017028/017030 与历史直销1000元精确绑定；完整两页未明确大陆个人适用。母基金一般投资者/直销机构说明、公开目录标志和历史公告的组合仍不足以完成本轮严格的当前个人自身直销前置；160213不在公告表中。保留三条 `DIRECT_SALES_ELIGIBILITY_NOT_PROVEN` 合理，且没有把历史正面证据抹去。无须为本轮没有新增AVAILABLE而要求改变保守结论。

华泰专项判断：监管托管的管理人法律PDF是有限的官方静态替代材料，不等于管理人CDN或当前交易状态源；apex域名DNS预检失败和未发现manager-CDN均已披露。本轮EXHAUSTED只表示选定的有界协议终止，不应扩大为所有官方路径均不存在或产品不可购。

必须修改项：无。发现项F001/F002/F004均为已保留的业务或证据限制；F003初始矩阵HTTP方法来源问题已在最终冻结前修复并验证。

独立执行验证：R3 `-verify.py` 与 `-legacy-regression.py` 均 exit 0 / PASS；另外独立重算冻结哈希、范围、逐行回归、最终分类、分指数统计、eligible/NAV精确join、受保护矩阵/gap、缓存分类、旧有效URL及body去重、方法来源。旧验证器仅调整已证明的main文档漂移及输出命名空间，业务断言保持；961个R5绑定文件未变。

| 指标 | 结果 |
|---|---|
| 79行终态（可购/暂排/不适格/未决） | 20 / 28 / 2 / 29 |
| 未决原因（访问穷尽/资格未证/状态绑定） | 24 / 3 / 2 |
| SP500（可购/暂排/不适格/未决） | 4 / 8 / 0 / 9 |
| NASDAQ100（可购/暂排/不适格/未决） | 16 / 20 / 2 / 20 |
| 南方3范围 | 可购不变，10 / 10 / 200 CNY，跨渠道PARTIAL |
| 请求（总数/HTTP成功/失败/重试） | 15 / 5 / 10 / 0 |
| 定位查询/新raw/复用有效raw/重复下载 | 26 / 7 / 62 / 0 |
| SOURCE01合约/精确覆盖可购/需NAV来源 | 6 / 3 / 17 |
| 其他矩阵记录/非业务gap严格继承 | 1171 / 2198 |

局限：

- 审查依授权完全离线，不发起任何官网、搜索或git fetch请求；网络事实以保存的请求日志、raw、响应头和源码为依据。origin/main结论针对已提供的本地fetched ref，不能证明审查后远端没有变化。
- 26定位查询次数能与冻结locator记录逐项核对，但未重新执行搜索；搜索结果摘要不被接纳为业务证据。
- 本轮是最终有界补证协议的穷尽，并非互联网或全部官方路径的穷尽。24访问失败、3资格、2状态绑定及南方3跨渠道范围仍未解决。
- 47条终态只做完整对象/旧字段、身份守恒及原证据hash/引文回归，没有重新进行当前网络研究或把审查时间替代业务日期。
- 主JSON/MD的最终RESULT/review摘要盖章、完整SHA256清单和后续本地提交在本审查之后完成；该最终化必须继续保持49冻结文件及决策canonical不变。

Owner后续：决定24条残余访问缺口政策；取得国泰017028/017030/160213明确个人自身直销资格及当前状态、万家019441/019442精确普通申购状态、南方016452/016453/021000跨销售渠道累计规则。返回 `RETURN_TO_OWNER_WITH_SPECIFIC_NONTECHNICAL_EVIDENCE_GAPS`；不自动开始R4。
