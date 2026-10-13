# SOURCE-01 — 六实际份额官方定日净值准入候选

冻结依据：Product/Frontend V2、Architecture V7、Plan V4，基线 `fde3e0d07078934c3a698eaa40ad316579f2a1ed`；本轮用户明确要求按“能否安全保存精确份额的官方定日净值”判定，不新增绝对最新版法律链或精确网页发布时间要求。

状态 `PASS_CANDIDATE / NOT_PROMOTED`。完整机器矩阵在 [SOURCE01-pass-candidate-20261014.json](SOURCE01-pass-candidate-20261014.json)：六基金各14项 required criteria，共84项，34份必需原件逐份SHA256核验。字段绑定包括精确代码/A份额/CNY、基金类型、benchmark/适用目标ETF、单位/累计净值分离、元/份、旧新业务日期、所选官方法律版本及规则、来源角色、私有非商业用途审核、URL/hash/parser/locator。没有未解决的定日NAV语义阻塞项；必须经新的独立最终审查，0 material findings，才可晋升并开始WU-013。

| A / CNY份额 | 旧日期 / 单位净值 | 新日期 / 单位净值 | 新累计净值 |
| --- | --- | --- | --- |
| 016452 | 2026-10-09 / 2.3765 | 2026-10-12 / 2.3598 | 2.3598 |
| 000307 | 2026-10-12 / 2.9585 | 2026-10-13 / 2.9621 | 2.9621 |
| 020602 | 2026-10-12 / 1.1110 | 2026-10-13 / 1.1054 | 1.2044 |
| 021707 | 2026-10-12 / 1.0798 | 2026-10-13 / 1.0751 | 1.1038 |
| 019172 | 2026-10-09 / 1.8179 | 2026-10-12 / 1.8053 | 1.8053 |
| 017641 | 2026-10-09 / 1.7251 | 2026-10-12 / 1.7237 | 1.7237 |

每份额有两个不同响应正文的一个真实业务日推进；不计同窗重复GET或响应内历史行为多个周期。富国单位来自已保全2026年第1号招募说明书的人民币元/份额净值定义；摩根来自精确当前产品页非美元份额人民币说明、活动XML加载链与官方JS字段映射。016452/019172/017641是直接指数基金，唯一目标ETF为NOT_APPLICABLE；另三只联接基金目标名称绑定，目标ETF实时行情不构成held NAV依赖。SOURCE-02直销资格与可选金价/T2不阻塞这里。

南方新增最小官方规则原件：`https://www.nffund.com/main/files/2024/03/18/437286911241.pdf`，SHA256 `36a05a921d53717f58a7ad9607b89da78ae98b8f873d37c118de24999dd530cf`，物理p8工作日、p16开放日、p79开放日各类单位/累计净值T+2内披露；与2025-09-22编制/2025-10-22送出A概要绑定。本轮未调用南方公告目录POST，现有PublicHTTP GET合同未变。所选规则不是全球完整修订链证明，不能据此虚构2026完整日历。

仍未解决而不阻塞定日事实的项目：精确wall-clock published_at、完整基金专属境内外日期集合、穷尽的法律修订链、肯定的来源授予许可，以及持续生产cadence/stability。所有published_at为UNKNOWN；calendar未准入，NAV可保存但保持STALE/CALENDAR_UNKNOWN，不用fetched_at替业务日期或推导FRESH。法律版本按观察到的精确文件/hash保存。

用途限制持续有效：用户授权个人资产管理、本地/私有/非商业、六实际基金；不转售、公共分发、外部feed/API、全市场抓取或批量历史收集。富国/摩根商业及公共使用限制、未覆盖条款及残余解释不确定性保留；robots不是许可，UDR-005不是基金管理人的授权。尚未发现明确禁止拟议有界私有用途的新权威条款；如出现则停止受影响来源。摩根共享host至少30秒，其他至少5秒；原晚间易方达0.460758秒的预算违规注记保留，该阶段不作为host-budget/stability PASS。未来必须共享host预算。

验证保护已实际落地在独立 `D:/Asset Manage/continuation-evidence/source01-closure-20261014/source01-validation.scratch.sqlite3`，没有改应用数据库：12条旧新真实NAV暂存向量、34份必需原件、58个SOURCE_VALIDATION pins。owner `source01-checkpoint-20261014` / reference `SOURCE01_CANDIDATE_TO_IMPLEMENTATION_AND_RC`，durable、无expiry、未释放。有效窗口从本轮审查前开始，持续至实现/RC所需证据明确退休且owner审计释放；不按TTL/进程退出/集成解除。

原暂存回执 `source01-validation-protection.json` 和追加的最终矩阵绑定 `source01-final-matrix-protection-binding.json` 位于同证据目录；后者核对12条规范化Decimal值、原件集合和数据库hash。规范化值可能去除尾零，原始文本/正文保留。它们是真实来源的隔离候选证据，production accepted observations仍为0、注册来源仍NOT_VALIDATED。本候选只改文档，backend blobs不变，不重跑全后端。调度/cleanup关闭；Gate3及Release/Deployment/Gate8/Gate9未宣称。
