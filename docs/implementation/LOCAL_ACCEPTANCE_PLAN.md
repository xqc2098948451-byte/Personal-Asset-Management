# Compatibility、Source Checkpoints & Local Acceptance

Plan: `IMPLEMENTATION_PLAN_V1`

Status: `READY_FOR_REVIEW`

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1` / `ARCHITECTURE_BASELINE_V1`

本文件仅为规划；所有WU尚未开始、未获执行授权，所有兼容/source/deployment检查当前NOT RUN，服务器NOT AUTHORIZED。

## 早期compatibility spikes（未来WU-001内，不在本轮执行）

| ID | 内容与通过证据 | 失败分支 |
| --- | --- | --- |
| COMPAT-01 | 原生Windows Python3.13/architecture、Django5.2 import/start、维护中兼容DRF3.x/Argon2/HTTPX/APScheduler import；官方支持/security notes与精确锁/hash | 不降主要技术线，报GPT；必要架构变更先ACR |
| COMPAT-02 | QuantLib目标Python/Windows可用binary、import及显式evaluation date smoke，记录平台artifact/hash；WU-010再独立金融向量 | 找不到binary或兼容不成立STOP，不偷偷换库或算假指标 |
| COMPAT-03 | Node24 LTS、Vue/TS/Vite/Element Plus/ECharts build smoke，Vitest/Playwright基础可启动 | build不兼容在001解决，不延到最后 |
| COMPAT-04 | Python bundled SQLite真实版本/DELETE/foreign_keys、scaled读写、两连接短写锁等待、有界timeout、Online Backup scratch副本 | 不改WAL/换DB绕过；有架构冲突报告GPT |
| COMPAT-05 | Waitress3原生loopback启动、Django/DRF真实HTTP/停止；路径含空格 | 不用devserver当production-like证明 |
| COMPAT-06 | 测试runner可运行：pytest/pytest-django、Vitest/Vue Test Utils、Playwright；空骨架与零业务路由检查 | 不生成业务schema/全系统测试来扩大001 |
| COMPAT-07 | Caddy2/age目标Windowsbinary版本/hash与最小validate/version smoke；原生路径/权限；Linuxartifact可获得性列出，真实Linux运行只在未来授权阶段 | 不安装CA/系统服务、不访问server；未跑平台不声称PASS |

此时的SQLite/binary/import均为隔离烟雾，不是业务schema、债券正确性或部署Gate。未来WU-001授权后才允许安装/venv/node_modules/锁及测试实现。本轮全部NOT RUN，不锁精确版本、不创建临时运行环境。

## Source Validation Checkpoints

| ID | 所属WU / 适用性 | 必须核对 | 完成条件 / 不满足处理 |
| --- | --- | --- | --- |
| SOURCE-00 | WU-012，全源协议 | 官方匿名host/条款/许可/rate limit/大小；identity/date/unit/evidence/adapter/fallback/critical scope，fixtures出处 | registry与检查规格可review；fixture PASS仍NOT_VALIDATED |
| SOURCE-01 | WU-013，当前基金官方NAV与QDII | 实际code/share class/currency、unit NAV不是cumulative、官方nav_date、各基金境内外calendar/disclosure cycle、原始hash/同日期修订；低波红利/黄金只当前持有 | 授权后真实多个披露周期官网对照，失败保留旧date并报GPT，不补造NAV |
| SOURCE-02 | WU-014，两个场外全市场池 | S&P500/Nasdaq100分别官方全量目录对照、benchmark/大陆场外/联接份额/币种资格、eligible/excluded证据、去重/覆盖/缺口，分批manifest原子发布 | 目录局部或名称搜索不能PASS完整性；coverage缺失阻止对应Gate3，不缩成只持仓 |
| SOURCE-03 | WU-015，T2指数/benchmark/黄金参考及条件T1 FX | index identity/price或total-return variant/原指数日期/许可；低波红利实际benchmark；FX参考单位/币种/date，不能假定rate1 | T2无可靠源按架构明确不可用；实际非CNY缺可靠FX相关总额NE并阻止相应条件T1验收；不改变资产类别 |
| SOURCE-04 | WU-016，QDII申购状态/限额 | 官方份额/渠道/限额scope/公告生效日、暂停/恢复、当前DCA与全市场池覆盖 | unknown不伪造可申购，不改战略/替代基金/下单；核心不足报GPT |
| SOURCE-05 | WU-017，农行债市宝 | 全11字段：code/name/type/coupon/maturity/remaining maturity/buy price/buy YTM/sell price/sell YTM/quote date；用户侧向、匿名访问稳定性、净全价/面额单位、单侧availability、多个报价周期 | 缺/不稳显示degraded；无口径不能可信估值；不交换侧或换未知源；T1不完整不能Gate3 PASS |
| SOURCE-06 | WU-018，五类债基础资料 | 官方发行/付息公告、face/coupon/起息/到期/schedule/day-count/compounding/calendar/settlement/ex-coupon及修订、原始evidence与手工现金流核对 | 缺conventions对应YTM/duration/DV01/cashflow NE，保留原quote/持仓；不得猜统一惯例 |
| SOURCE-07 | WU-020集成，再由WU-042针对完整RC正式复核 | 全T1/实际适用条件T1的跨周期实际采集、周末/休市/QDII滞后、冲突、断网、重复旧数据，accepted date/coverage不因HTTP200改变 | 早期逐源通过仍不是Gate3；RC/version/registry/config绑定后取得真实Gate3 evidence |

所有checkpoint目前NOT RUN / NOT VALIDATED。逐source WU未来在实际source checkpoint失败时停止受影响提交/依赖，不以fixtures绿宣称真实能力完成；不受影响的已授权WU可独立进行。保存请求信息/公开响应hash/date、parser/adapter版本、访问许可与人工官网核对。某Tier1不稳定先报告GPT；不得静默换未知scraping/金融账户/付费源。改变产品能力走BCR；同等合法可靠technical source替换也须Architecture Change review/ACR，现有冻结输入不顺手修改。

## 本地真实验收顺序

前置：WU-040完整原生RC、WU-041统一Gate1证据有效；UDR-001/002已作相关决定；来源检查点可审阅；用户通过已实现UI人工输入实际或获准私有形状数据，测试故障/restore在隔离目录。每条Gate证据绑定同RC、锁、schema/rule/adapter/config与source/date/hash。

| 顺序 | 操作 | 要保存的实际证据 / PASS条件 |
| --- | --- | --- |
| Gate2 | approved HTTPS静态build、Caddy+Waitress/Django、真SQLite、独立scheduler/collectors；原生监督start/stop/status；关闭Codex后继续运行及重启 | 进程/版本/config/端口、production settings/TLS/session/CSRF、安全目录、浏览器真实访问；不用Vite+mocks |
| Gate3 | 逐T1/条件T1执行SOURCE-01至07并观察多个正常披露周期 | 实际官方evidence、人工核对、全市场coverage/11报价字段/NAV/QDII/合同/许可；源不可得则失败，不买付费绕过 |
| Gate4 | UI保存四模块确认/策略/audit/history后关闭并重启实际服务 | 相同金额/revisions/确认日期/version/原snapshot/amendment与hash仍在；foreign_keys/immutable约束，非in-memory重建 |
| Gate5 | 实际一致性备份+已批准独立介质加密副本，在全新隔离目录解密restore | package/file hash、integrity/FK/counts、策略/原件/更正链/风险同version重现、原证据/配置、重启/UI、耗时；损坏/缺证据/无key/版本不支持明确拒绝 |
| Gate6 | 九页完整操作：登录、人工确认/carry-forward、摘要/高影响、归档、策略版本、风险/goal、历史原件/更正、系统健康 | 每个冻结sections/fields和状态/日期/权限存在，人工完整记录，自动E2E仅辅助 |
| Gate7 | 隔离制造断网/429/parse/partial/conflict/stale/calendar缺失/DB lock/disk/job/lease/backup错误 | 真实旧date不改、新确认不自动；null/单项NE；可靠RED+unknown仍RED并披露coverage；无RED未知总体NE；原历史不变，无推送 |

任何失败停在该Gate并回报实际缺口，修复回所属WU后发布新RC，按TEST_GATES重验受影响证据。源窗口可能跨多个交易/披露日，不能以一次请求或自行假定观察时间结束。不能用备用非可靠来源/缩范围/绕用户决策求PASS。

Gate2–7通过后仅进入WU-043材料与用户本人实际验收；Gate8后仍server NOT AUTHORIZED。WU-044只在同RC Gate1–8有效且独立Gate9明确授权后可签发执行授权。
