> **[现行架构同步说明 · v3.0.0（2026-12-05）]**：下方正文保留早期 `Architecture V2 / V15` 冻结原貌；当前 **`v3.0.0`** 实际生产与演练架构已统一为 **PostgreSQL 16**（取代早期 SQLite），新增 **多账号体系、`DailyAssetSnapshot`、公告人工复核覆写、强制复式记账、声明式 `CollectorEngine` / `JobRegistry` / `BundleDAG`、DRF SSOT 契约与 `@tanstack/vue-query 5.95.0`**。

# 系统架构

V15 governing candidate: [ACR-014](changes/ACR-014-linux-unified-source-infrastructure.md) fixes Linux production, Windows development-only, a shared GenericOfficialSourceTransport and equal-default/independent FundRefreshPolicy/BondRefreshPolicy. It prospectively supersedes Windows-only production mechanisms in ACR-011/012; platform-neutral network/time/persistence/schema safeguards continue under the exact replacement contract. Historical phase notes below retain their original time/scope. Only exact review + manifest publication + ordinary integration makes V15 effective. ProductV4/FrontendV3 remain unchanged; four old STOP roots remain immutable. New implementation is authorized only after that governance gate, with scheduler/cleanup disabled and deployment/Gates unclaimed.

Published baseline: `ARCHITECTURE_BASELINE_V1`（原 manifest / Git 引用不变）

Baseline: `ARCHITECTURE_BASELINE_V2`

Status: `FROZEN / READY FOR PUBLICATION`

本工作副本固定 [ACR-001](changes/ACR-001-market-data-rolling-retention.md) 已通过最终独立评审的 ARCHITECTURE_BASELINE_V2 冻结正文，等待单独 publication；未变更的 V1 正文按原 Git blob 继承到 V2。文中原冻结阶段/未实施记录仅代表当时阶段，本次无应用实现或部署授权。

Authority: `PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2`，产品发布 commit `0194b36d91b24b0e70b9e1a3d9638b469b930df4`。

<a id="as-01"></a>
## AS-01 授权、目的与范围

Requirement IDs: SYS-001、SYS-002、SYS-003、SYS-004、SYS-005、SYS-006、SYS-007、SYS-008、SYS-009、UI-007、OPS-007。

系统为 single-user、private、server-deployed、web-based 的个人资产状态、风险与再平衡检查系统。本轮仅授权已通过 ACR-001 最终独立评审正文的 Architecture V2 docs-only freeze work，供 GPT 验证冻结提交；不授权任何应用实现或 V2 publication。本轮只修改本目录内受影响文档，DEVELOPMENT_STATUS 与全部 manifest 保持不变。

[产品 manifest](../BASELINE_MANIFEST.md) 和五份冻结正文保持不变。冻结文档中的当时阶段说明按 [治理文档](../PROJECT_GOVERNANCE.md) 作为历史过程记录处理；新阶段授权来自本轮用户指令，不改写旧需求。

.gpt-codex 保留历史 bootstrap evidence，不作为当前门禁，不修改、不同步，不制造 Result/PRE/Instruction。研究目录是独立演进知识库，不是产品需求权威。架构与冻结需求冲突即停止；变更产品规则须独立 docs-only BCR、用户批准、GPT 复核与版本提升。

没有交易、金融账户登录/API、凭证存储、账户导入、主动通知、完整 transaction ledger、XIRR 或组合精确年化收益率模块。API 写操作仅保存人工事实、配置与历史更正，不能发送金融交易指令。

<a id="as-02"></a>
## AS-02 选择与替代方案

Requirement IDs: OPS-007、SYS-007、SYS-008、UI-001、UI-005。

选择 Python 模块化单体 + 静态 Vue SPA + 同源 JSON API + 独立 scheduler + 本机 SQLite。Python 域服务被 Web 和 scheduler 共用；不拆微服务，不引入队列服务器、容器平台或第三方账户服务。

| 方案 | 优点 | 代价 / 结论 |
| --- | --- | --- |
| Django + Vue + SQLite + 单 scheduler | Django 提供认证/ORM/事务，前端表单与图表独立，原生本机可运行 | 有前后端两个构建工具链；本架构采用 |
| Django templates + HTMX | 构建链更少、同源认证直接 | 多页面状态与复杂策略预览需更多页面局部协议；未选 |
| FastAPI + React + PostgreSQL + Celery | API 与高并发扩展空间大 | 需另组装认证/ORM/任务平台，本单用户需求收益不足；未选 |

用户已明确选择“本机 Python / Node，未来用 Linux 服务部署”及“本地密码登录”。技术细节和迁移代价见 [ADR](README.md#arch-adr)。

<a id="as-03"></a>
## AS-03 运行拓扑与十二层

Requirement IDs: UI-004、SYS-008、RISK-001、HIST-003、OPS-001、OPS-007、OPS-DEPLOY-001。

```mermaid
flowchart LR
    U[用户浏览器] --> P[Caddy 同源入口 / 静态 Vue]
    P --> W[Django / DRF / Waitress]
    W --> D[账户 / 策略 / 计算 / 风险 / 报告域服务]
    J[独立 APScheduler] --> C[公开数据适配器]
    C --> E[不可变原始公开证据]
    C --> M[规范化 Market Facts]
    J --> D
    D --> DB[(SQLite)]
    M --> DB
    J --> B[一致性备份与恢复验证]
    DB --> B
    E --> B
    J --> R[Retention service / 显式保护与短批次 GC]
    D --> RP[输入保护 / required-history 声明]
    B --> RP
    RP --> R
    R --> DB
    R --> E
    R --> H[System Health / Maintenance]
```

| 层 / 组件 | 职责与边界 | 对外契约 / 依赖 |
| --- | --- | --- |
| A Web Frontend | 九项固定导航、展示、手填表单、变更预览 | API；不独立计算金融风险 |
| B Backend/API | 认证、输入验证、查询 DTO、命令事务 | 调用域服务，不联网查询账户 |
| C Domain / Calculation | Decimal 估值、配置、目标、债券适配 | 显式输入事实及策略版本，无隐藏外网 |
| D Database | 三类事实分离、不可变版本、审计、任务状态 | Django ORM，单机短事务 |
| E Public Data Collection | 仅匿名公开数据、解析/校验/证据归档 | 源 allowlist；不能改账户事实 |
| F Scheduler | 单实例调度、幂等、恢复与 heartbeat | 域服务、数据适配、JobRun |
| G Risk Engine | 目标区间+容忍带、风险与数据状态分离 | 事实 manifest、strategy_version_id |
| H Snapshot / Report | 月度、半年、年度不可变历史 | 绑定策略、算法、输入事实与 amendment |
| I Backup / Restore | DB、一致性证据、配置、完整性演练 | 不通过浏览器上传备份替换运行库 |
| J Authentication | 单 owner 密码、会话、CSRF、登录限速 | Django Auth，禁止公开注册 |
| K Configuration / Secrets | 可配置策略与运维配置分层 | OS 权限文件；无金融凭证 |
| L Observability / Health | DB/jobs/source/备份/维护状态及本地日志 | 仅登录用户可见详细健康信息 |

前端是构建后的静态应用；Node 只参与构建。完整本地运行必须同时有静态入口、Web、数据库、scheduler、真实 collectors，不能用 Vite dev server + mock 数据宣称 production-like PASS。未来 Linux 运行相同 Python 服务与前端产物，systemd 负责进程生命周期；Codex Desktop 不是任何运行依赖。

<a id="as-04"></a>
## AS-04 模块边界与一致性

Requirement IDs: EQ-001、BOND-001、GOLD-001、CASH-001、UI-005、RISK-004、HIST-001、OPS-003。

Overview 聚合四资产、目标、风险/数据状态和趋势；Equity 负责三战略桶、当前基金/定投、S&P 500/Nasdaq 100 官方直销当前可申购场外份额池与执行约束；Bond 负责持仓（含开户行匹配）、六家银行柜台报价、现金流与利率指标；Gold 只覆盖实际投资基金；Cash 管理三类人工确认现金；Strategy 保存不可变参数版本；Risk 保存规则评估与解除历史；History 保存快照和报告；System Settings 展示运行健康、数据源与维护信息。

Manual Input 是各资产页面共享流程，不增设“数据记录”导航。Public Data、Jobs、Backup 是后台能力，不增加产品导航或主动通知。

所有查询使用同一 valuation run / input manifest，禁止在一次总览响应中拼接两个策略版本或不一致的账户确认。变化提交后增加 data_generation；计算先读取短事务输入快照，事务外计算，保存时核对 generation，变化则丢弃旧计算重试。响应携带 run_id、strategy_version_id、input dates；客户端发生写入后刷新相关查询。scheduler 不在 Web worker 内启动。

<a id="as-05"></a>
## AS-05 验证与待办边界

Requirement IDs: SYS-004、OPS-002、OPS-DEPLOY-001。

架构 review 检查 73/73 映射、事实来源、公式/单位、缺失行为、历史不可变性及九门槛；具体测试见 [测试策略](10-testing-strategy.md)。当前不创建依赖文件、项目脚手架、数据库、迁移、API endpoint、collector、系统服务或 Docker 文件。

未知公开源稳定性、目标主机与恢复指标由文档明确记录，不能当成已验证事实；数据验证未通过将阻止未来验收和部署，不能删掉冻结的 v1 数据范围以绕过。

<a id="as-06"></a>
## AS-06 市场 retention 与 maintenance 边界

Requirement IDs: SYS-003、SYS-004、SYS-008、SYS-010、UI-007、OPS-001、OPS-007、RISK-001、RISK-003、HIST-003、HIST-004、OPS-DEPLOY-001。

retention service 属于 Public Data/Jobs 的后台维护边界，由单 scheduler 调用，是滚动公开数据唯一 GC 入口；无普通 API/UI/collector 删除能力，不增加产品导航/通知。计算/快照发布登记 current inputs 与 required-history，backup 登记一致性 lease，来源验证和 durable 原件依赖登记 pins；GC 完整解析并在短事务重查，未知保护不删。

历史 payload/manifest 保持自足、原策略/算法/日期/source/hash 绑定，账户/策略/审计/历史不在市场 GC 范围。cleanup 失败是 System Health 的维护/存储问题，不直接成为投资风险或改写 Data Status。精确合同见 [ACR-001](changes/ACR-001-market-data-rolling-retention.md)，本图和边界描述冻结架构，无 service/job 实现。

<a id="as-07"></a>
## AS-07 当前用途、可维护边界与项目权限

Requirement IDs: SYS-011、OPS-008、OPS-009、OPS-010、EQ-010、OPS-DEPLOY-002。

当前V1只要求在当前已知条件下满足有界用途，不要求承诺来源永久可用。外部来源进入Source Adapter，经transport/access、schema/content validation、normalization、staged candidate、atomic versioned snapshot publication后才供业务服务使用。Strategy/Risk/Rebalance/holdings消费规范化领域模型，不直接依赖EID/ChinaBond URL、selector、页面或源JSON字段。统一合同见[MD-09](05-market-data-architecture.md#md-09)；这是依赖边界，不要求本轮增加实现或重复现有模型。

正常运行由配置化scheduler/job自动刷新，manual/operator工具仅维护/测试可选；人工账户确认仍由用户完成。cadence、来源freshness和StrategyVersion是三类不同概念，调运维频率不改战略意图或历史报告。

项目权限以[PROJECT_GOVERNANCE](../PROJECT_GOVERNANCE.md)三分类及exact-scope规则为准；当前明确用户授权可启动受保护项目规则的变更流程，不覆盖历史事实、平台/安全/法律、review/testing或Gate8/9。机器维护架构是版本化维护地图，不能自行创造产品需求或授予实现/部署权限。

部署前必须落实[DEPLOY-07](12-deployment-design.md#deploy-07)，不能以本轮机器图冻结替代未来最终代码/主机核对。
