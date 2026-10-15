# SOURCE-05 post-freeze：业务语义官方证据（2026-10-15）

本包新增闭合 **0**，作者保留 **10 REQUIRED_BLOCKING**、合格真实正常发布周期 **0**，SOURCE-05 为 **NOT_PASS**。R04 新增人民币组合证明候选，**PROPOSED / NOT YET INDEPENDENTLY ACCEPTED**；本包不修改 accepted currency，仍为 UNKNOWN。独立 exact-SHA 审查由主协调 lane 安排。

起点 `a84d0eb37ae382cdd591f26d487cf7ef8a29acd6`；专用分支 `postfreeze-business-20261015`，worktree `D:/Asset Manage/PAM-postfreeze-business-20261015`。权威为已发布 Product V4 / Frontend V3 / Architecture V14 / Plan V11；正文中的旧阶段文字按 manifest 解释。已读当前来源合同、WU-017 前置、维护图 ownership/source registry/invariants/failure/config/test 规则与用户完整本波指令。只追加此 Markdown 和 paired JSON；不改冻结正文、历史证据、runtime、DEVELOPMENT_STATUS 或暂停的 `.gpt-codex`。

本轮 4 次官方定向 search / 16 条查询、3 次 open / 12 个目标、1 次 find / 5 个目标、1 次 PDF screenshot / 3 页目标的工具返回字符串，均保留请求与调用前后 UTC 时钟。ChinaBond 精确 endpoint/字段/格式规范及状态查询未取得新接口合同；搜索未命中不证明文档不存在。对农行规则仅执行 1 次本地公开静态 GET 机会；DNS 得到 `198.18.0.35`，既有 integrated PublicHTTP 在 HTTP 前拒绝，未重试。web 服务实际 HTTP 次数、缓存、TLS/peer、代理和重试不可观察，不能据此宣称生产 transport 通过。未执行 quote/detail POST、其他业务 API、历史日期探测、quarantine 读取/迁移或生产 BodyStore 写入；这些零次为作者操作声明，不是独立完整事件审计。

| 官方来源 | 本轮实际状态、定位与支持范围 |
| --- | --- |
| [ChinaBond 现券报价页面](https://www.chinabond.com.cn/xxwsy/gtyw/gtyw_ltszq/ltszq_xqbj/) | 新 web open 返回 text/html 文本 L0–17；现券买卖区域/表头 L13–14。原公开 HTML `45067cf0…d2f6` 离线复核，L170–183 为固定 endpoint/profile，L289–303 为 cash 全价渲染，L582–587 为银行 selector，L649–666 为现券区域。这里只复用已闭合映射，不重新裁定机构、侧向或分母。 |
| [ChinaBond 柜台交易常见问题](https://www.chinabond.com.cn/sczy/sczy_ywzy/ywzy_gtscfw_ath/202307/t20230716_852972564.html) | 新 web open 不可访问；使用已保全公开 HTML `d0e596e3…7265`，26056 bytes，原获取 2026-10-14T12:58:37.999591+00:00 至 12:58:38.535727+00:00。L319–322 定义按银行/交易类型查询，并说明银行发布的两侧全价等与银行网点挂牌数据相同。页面主文发布日期为 2008-10-14，不能拿 URL 年月当生效日。 |
| [农行 2026-1 业务规则](https://www.abchina.com.cn/cn/PersonalServices/SvcBulletin/202602/W020260202599391741745.pdf) | 官方 web 元数据 17 页/609 行，随后实际读取文本：P1–2 / L48–81 为客户、渠道和时段；P6（印刷第7页）/ L232–246 为现券买卖、交易币种和双边报价。仅 tool-text，无本地 PDF 原件。另一官方 `www.abchina.com` URL web timeout；本地 `.com.cn` DNS guard 拒绝后停。 |
| [2026-02-02 规则更新公告](https://www.abchina.com/cn/PersonalServices/SvcBulletin/202602/t20260202_2550366.htm) | 官方 web 正文 L169–194，L175 为新规则 2026-02-05 生效，L185 为规则附件，L188–190 列个人/对公协议。仅 tool-text，无本地 HTML 原件。 |
| [2026 年休市公告](https://www.abchina.com.cn/cn/PersonalServices/SvcBulletin/202512/t20251225_2525089.htm) | 官方 search 返回公告正文和 2025-12-25 落款；open 只取得 text/html/242 行元数据，后续定位 open 工具错误。支持银行有专用休市/周末调休安排；不能作为 dbiw 返回行为或 accepted calendar。 |
| [农行个人协议 ABC(2023)7004-1](https://www.abchina.com/cn/PersonalServices/zcxy221101/tzlcdl221101/202301/t20230111_2228287.htm) | 官方 web 实际正文 L157–211、L316–340。第3.2.7限制客户未经书面授权使用业务信息；第1.1、第8条描述签约业务和生效方式。仅 tool-text；适用性分析见下文。 |

R04 组合证明候选的推导链如下，属于**待独立接受的推论**，不把中国市场惯例当币种依据：

1. 既有受审页面映射将固定接口的 `cashBondList.buyDirtyPrice/sellDirtyPrice` 绑定到农业银行现券买卖全价区域；对应公开 HTML 的原字节、行号、byte-range/hash 已重新核对。
2. 同产品 FAQ 第四项谈的是柜台报价数据，包括买入全价、卖出全价，原文短句为“与各承办银行营业网点柜台的挂牌报价数据相同”。该句是网站报价与承办行网点报价的明确联系，比“都是债券”更窄；同时保留技术不一致时以网点为准的限定。([FAQ](https://www.chinabond.com.cn/sczy/sczy_ywzy/ywzy_gtscfw_ath/202307/t20230716_852972564.html))
3. 农行 2026-1 第二条（五）适用于已上市流通现券，明确“现券买卖的交易币种为人民币”，并把双边报价列为该现券业务报价方式。客户覆盖个人及非个人投资者，办理渠道含网点和银行电子渠道；并非仅分销期、单一示例券或仅面值单位。([规则第7页](https://www.abchina.com.cn/cn/PersonalServices/SvcBulletin/202602/W020260202599391741745.pdf))
4. 2026-02-02 更新公告将此版本与 2026-02-05 生效日联系起来；本轮未发现足以否定该版本的证据，但未以有限搜索宣称绝无后续修订。([生效公告](https://www.abchina.com/cn/PersonalServices/SvcBulletin/202602/t20260202_2550366.htm))

由此可提出：同一农行现券双边报价经 ChinaBond 发布时，人民币交易币种应传递到这两个全价字段。**本作者仍不接受为已闭合**：银行正文目前只有精确 tool-text，local raw 获取失败；旧 FAQ 与当前 API 的同产品适用链是否足够、公开信息是否存在例外/变换，应由 fresh 独立审查裁定。不机械要求银行文档点名 JSON 字段，但也不只凭页面同名传播币种。未把其他产品网页的人民币标签、净价单位或结算资金条款单独用作证明。

| 准则 | 作者当前状态 | 本轮实质进展与精确剩余缺口 |
| --- | --- | --- |
| S05-R04 quote currency | UNKNOWN；RMB_COMPOSITE_CANDIDATE_PROPOSED | 上述同产品/同网点/现券双边报价链已备妥；等待独立证明力/适用性接受。当前 accepted currency 不变。 |
| S05-R05A row business date | UNKNOWN_NULL_ONLY_OBSERVED | 继承日期 NULL 的受审结构摘要，未读私有 body；仍无每行日期定义。银行同日发价义务不是当前行日期。 |
| S05-R05B request-date binding | NOT_PROVEN | 页面筛选日、FAQ 当日查询均不保证每行属于请求日，也未定义跨日/无新值 fallback。 |
| S05-R06B curTimeStr timezone | TIME_ONLY_UNZONED | 银行营业时段不等于字段时区；未取得 offset/date binding。禁止拼 zoned datetime。 |
| S05-R07A empty/no quote | UNKNOWN | 未取得空 cash/no-match/未发价/源故障的可区分响应合同；UI 空表文案不解释成因。 |
| S05-R07B one-sided | UNKNOWN | 规则双边报价及另一种请求报价方式不定义本接口单侧 null/空串/零/sentinel，也不能补另一侧。 |
| S05-R07C suspension/unavailable | UNKNOWN | 银行协议承认调整时段/暂停交易的可能；未定义单券/单侧/机构/服务在本接口中的编码和恢复。 |
| S05-R07D stale/previous | UNKNOWN | 无服务端保留/替换/撤回/expiry/前日 fallback 合同；请求报价的客户指令过期规则不适用于公开 cash 报价。 |
| S05-R08 genuine normal cycles | QUALIFIED_CYCLES_0 | 无已准入 quote 采集/真实新发布事件；工具重读、不同 fetched_at/hash 和官方规则文字均不计周期。 |
| S05-R09 holiday/non-trading | UNKNOWN | 银行 2026 休市通知可防止简单周末推断，未说明 dbiw 非交易日返回空/旧/错误的行为；无历史日期扫探。 |

SOURCE 使用条款分析不新发许可。个人协议第3.2.7是实际存在的信息使用限制；第1.1和第8条把甲方与银行签约业务、生效方式联系起来。该文本不能单独证明任意匿名 ChinaBond 浏览者已成为甲方，也不能证明本用户不受已签协议约束。本包未读取客户协议/账户信息、不推断签约事实、不作法律豁免；保留为精确官方合同线索。既有 [UDR-005](../decisions/UDR-005-chinabond-bounded-use.md) / [ACR-006](../architecture/changes/ACR-006-chinabond-abc-source-role.md) 对重复自动使用、长期派生保留和第三方再使用的 `UNRESOLVED / residual terms uncertainty` 不变；本轮未取得针对匿名 ChinaBond 固定接口的新增直接禁止/许可认定。后续如证明直接适用的明确禁止，必须停止受影响采集，用户风险接受不得覆盖。([协议第1.1/3.2.7/8条](https://www.abchina.com/cn/PersonalServices/zcxy221101/tzlcdl221101/202301/t20230111_2228287.htm))

外部证据目录为 `D:/Asset Manage/postfreeze-development-evidence-20261015/business/`。主清单 `evidence-manifest.json`：11698 bytes / SHA256 `43b2ae63d7adde08c55bad269a52d4a3c5bcf162d17af1b3f972ae2465c26f7c`；完整工具字符串 `web-tool-returns.json`：154508 bytes / `4cbabff11089ac9a4e47166b47892e390606916f0ecab3012b37b6a0b8120325`。它们的 hash 只绑定本地工具输出/元数据，**不是官方 HTTP raw hash**。8 份既有公开原件 hash/大小均匹配；6 组新精确 source locator 的行号、byte-range/hash 在 `public-original-locators.json`，原件未移动或重写。各次工具抓取窗口与逐返回字符串 UTF-8 hash 均见主清单。

工具 find 对随后 open 能读取的人民币原文也返回过 no match，故不把 find 负结果当字段不存在。PDF screenshot 返回中第7页 timeout，第2/3页仅有来源标记，functions 可见返回无图像字节，不能声称视觉核验通过。

验证：64 份冻结正文 manifest/HEAD/worktree blob 一致、mismatch=0；backend tree 仍 `ccccfc77c8c7a7dc78e59707830e12bdd15d677d`。docs-only 不运行无关 full backend，未继承新回归 PASS。currency/timezone UNKNOWN、lag NOT_EVALUATED、无 FRESH；transport/BodyStore 均不由此包准入，WU-017 仍未实施。三条历史 STOP root 未修改/重试/复活。scheduler/cleanup DISABLED；Release/Deployment NOT_PASSED，Gate8/9 UNCLAIMED，server NOT_AUTHORIZED。后续最小动作是对本 exact SHA 及 R04 组合证据进行非作者独立审查；其余观察须待合格 transport/evidence 路径与获准机会。
