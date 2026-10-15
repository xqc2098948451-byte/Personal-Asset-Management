# 本地优先运行与未来部署

V15 governing candidate: [ACR-014](changes/ACR-014-linux-unified-source-infrastructure.md) fixes Linux production, Windows development-only, a shared GenericOfficialSourceTransport and equal-default/independent FundRefreshPolicy/BondRefreshPolicy. It prospectively supersedes Windows-only production mechanisms in ACR-011/012; platform-neutral network/time/persistence/schema safeguards continue under the exact replacement contract. Historical phase notes below retain their original time/scope. Only exact review + manifest publication + ordinary integration makes V15 effective. ProductV4/FrontendV3 remain unchanged; four old STOP roots remain immutable. New implementation is authorized only after that governance gate, with scheduler/cleanup disabled and deployment/Gates unclaimed.

Published baseline: `ARCHITECTURE_BASELINE_V1`（原 manifest / Git 引用不变）

Baseline: `ARCHITECTURE_BASELINE_V2`

Status: `FROZEN / READY FOR PUBLICATION`

本工作副本固定 [ACR-001](changes/ACR-001-market-data-rolling-retention.md) 已通过最终独立评审的 ARCHITECTURE_BASELINE_V2 冻结正文，等待单独 publication；未变更的 V1 正文按原 Git blob 继承到 V2。文中原冻结阶段/未实施记录仅代表当时阶段，本次无应用实现或部署授权。

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1`，产品发布 commit `15f1875d262234c2c550d40d114c54c40b546dd8`。

<a id="deploy-01"></a>
## DEPLOY-01 用户选择与本地拓扑

Requirement IDs: OPS-007、OPS-DEPLOY-001、SYS-007、UI-007。

本轮用户已明确选择原生Python/Node、本地密码及未来Linux服务。选择不要求Docker Desktop/Compose/WSL2/Redis，当前不安装任何软件或创建服务。Native packaging见 [ADR-006](adr/ADR-006-native-runtime.md)。

| 本地完整组件 | 未来运行形态 | production-like验证 |
| --- | --- | --- |
| Frontend | Node24 LTS构建Vue静态产物，由Caddy2 serve | 使用build产物，非Vite dev/mocks |
| Backend/API | Python3.13 venv，Django5.2 LTS / 维护中且兼容 Django5.2 与 Python3.13 的 DRF3.x / Waitress3，loopback | DEBUG=False、登录/CSRF、实际API |
| Database | 本地SQLite文件、rollback DELETE、相同schema | 真磁盘、重启保存、完整性/权限 |
| Scheduler | 同venv独立APScheduler单实例 | 实际job/lease/heartbeat/恢复 |
| Collectors | 同scheduler/域适配器访问批准匿名公开sources | 真实NAV/QDII/ABC/contract，不把fixtures当live |
| Reverse proxy/TLS | 原生Caddy；推荐https localhost:8443、后端127.0.0.1 | user-approved本地CA/可信certificate、安全场景 |
| Backup/restore | Online Backup + evidence/config + age独立副本 | 新目录真实restore |

后端依赖采用 [ADR-001](adr/ADR-001-backend.md) 的维护与兼容策略，本地和未来 Linux 使用相同已验证 lock，不把 DRF 评审参考版本当作永久唯一选择：

```text
Django 5.2 LTS
+
current maintained DRF 3.x compatible with Django 5.2 / Python 3.13

Review-time reference: DRF 3.18.x

Exact dependency versions / hashes are locked at implementation start
after compatibility/security verification.
```

Node只参与build，运行时前端静态服务与Python独立，不需要Node守护进程。Python/DRF/Node/Caddy/age精确版本及文件hash在实施开始、兼容/安全核验后锁定，Win/Linux使用相同应用依赖/算法/产物协议，平台binary分别验证；不要误称不同OS的binary hash相同。

本地启动/停止/状态管理是未来原生operator入口：一次启动backend、scheduler与Caddy，日志各自保存，失败明确返回；Windows可使用用户批准的Task Scheduler/原生服务管理常驻与restart。未来Linux采用systemd。运行与服务进程都不能依赖Codex Desktop是否打开，不把Codex终端生命期当守护服务。

<a id="deploy-02"></a>
## DEPLOY-02 配置一致性与持久数据

Requirement IDs: OPS-007、OPS-001、HIST-003、OPS-DEPLOY-001。

三类环境共享同模块/DB逻辑/params schema/来源适配/算法：development仅用于迭代；local-production-like用真实完整系统；future-server用相同build与生产应用设置。差异只限host/path、TLS trust、secret、service manager、网络资源；所有差异进入config manifest并测试。

未来release package含source commit、dependency locks/hashes、frontend dist hash、calculator/schema/source-adapter版本、配置schema与手动部署记录。用户账户DB、retained市场证据metadata/body、pins/lifecycle、retention配置、backup、日志和secret放独立data根，禁止覆盖代码release时删除data。retention是版本化运维配置，不是投资策略；分别配置observation/body/universe期限、batch size/cadence/预算与可选维护阈值，本ACR不确定最终天数。路径来源受限，不接受浏览器任意文件路径。

生产启动不得自动执行未授权migration/改写DB；后续schema变更在独立review、备份、restore与明确维护授权后执行。当前阶段没有schema或migration文件。

未获本地CA信任决定时loopback HTTP仅用于debug，不把它等同HTTPS安全验收；这不阻止本轮设计冻结，但阻止未来相应Gate声称通过。

<a id="deploy-03"></a>
## DEPLOY-03 未来Linux服务与发布

Requirement IDs: SYS-006、SYS-007、OPS-007、OPS-DEPLOY-001。

未来部署候选为单台用户授权Linux主机：Caddy2静态/HTTPS入口；Waitress Web和APScheduler独立systemd units；同一专用service owner使用本地SQLite/evidence目录；age备份按批准路径输出。DB/scheduler/backend不得直接公网监听；无容器平台、DB开放端口、交易/账户连接/Push服务。

Choice适合单用户小规模，代价是手动维护OS/runtime和服务定义；以后若容量/多用户需要其他DB或queue，应先技术架构review并验证迁移。主机规格、provider、public/private入口、域名/证书和费用尚未由用户授权，不承诺“零服务器成本”，本轮无server access。

未来手动发布操作顺序：锁定release与配置→完成九Gate→取得该release/主机范围明确授权→维护窗口与pre-release backup→stage release→经批准schema维护（若有）→切换web/scheduler→health/安全/来源date/关键UI核对→记录release/last maintenance。发生异常优先代码/配置回退；若schema已变，按获批restore/forward修复方案处理，不直接降级库导致数据损坏。

本设计不设push-to-main自动部署、未经人确认的CI/CD发布或“tests绿即上线”流程。部署前任一Gate/用户决策未满足，或release/关键配置/依赖变更使证据失效，必须重新验证受影响Gate，不能复用不对应的PASS。

<a id="deploy-04"></a>
## DEPLOY-04 SERVER DEPLOYMENT HARD GATE

Requirement IDs: OPS-DEPLOY-001。

必须按如下顺序取得全部真实证据：

1. AUTOMATED_TESTS_PASS
2. LOCAL_PRODUCTION_LIKE_ENVIRONMENT_PASS
3. REAL_PUBLIC_DATA_COLLECTION_VALIDATION_PASS
4. LOCAL_DATABASE_PERSISTENCE_PASS
5. BACKUP_RESTORE_PASS
6. FULL_UI_WORKFLOW_ACCEPTANCE_PASS
7. FAILURE_AND_DEGRADED_DATA_BEHAVIOR_PASS
8. USER_ACCEPTANCE_PASS
9. EXPLICIT_SERVER_DEPLOYMENT_AUTHORIZATION

Automated tests alone must never authorize server deployment.

第8项只能由用户本人实际使用本地系统后确认，Codex/GPT/E2E不能代替；第9项是针对服务器部署的独立明确授权，不能从架构review或用户选择原生环境推导。门槛证据规格见 [TEST-03](10-testing-strategy.md#test-03)，冻结authority见 [Product Boundaries](../PRODUCT_BOUNDARIES.md#server-deployment-hard-gate)。

当前所有部署Gate为NOT RUN / NOT AUTHORIZED，本轮只完成架构文档；没有启动Frontend/Backend/Database/Scheduler/Collector，也没有访问服务器。

<a id="deploy-05"></a>
## DEPLOY-05 用户决策与退出条件

Requirement IDs: SYS-001、SYS-004、OPS-DEPLOY-001。

需要用户决定的内容见 [架构索引](README.md#arch-user-decisions)：本机TLS trust、backup key/介质和恢复目标、未来host/入口/费用，必要付费data source仅条件事项。框架/library/数据库等由Codex/GPT技术判断，不将普通技术选项转给用户。

本次Architecture V2 freeze work提交仅推送feature branch后停止，返回GPT验证冻结提交；不发布manifest，不合并main，不开始WU-010。架构评审通过及正文冻结不自动授予实现或server access；后续publication/Implementation Plan amendment/Work Unit均需另行授权。

<a id="deploy-06"></a>
## DEPLOY-06 Retention operational maintenance

Requirement IDs: UI-007、OPS-001、OPS-007、HIST-003、HIST-004、OPS-DEPLOY-001。

Win/local与future Linux共享policy/schema和GC保护语义，路径/权限/磁盘测量按平台验证。未配置或冲突不删保护数据，System Health记录maintenance warning；retention schedule依附单scheduler，无新守护依赖或部署权限。backup/restore携带policy/pins/lifecycle，代码发布和日志轮转不能替代retention删除边界。

SQLite row delete释放可重用页，不保证文件立即缩小。可选VACUUM/物理压缩独立于每轮GC，只有明确健康/磁盘阈值、可恢复backup与integrity前置条件、维护窗口/写入协调、足够临时磁盘和失败回退时才可执行；不改DELETE journal/WAL/DB线，不自动执行压缩或migration。见 [DB-05](03-database-design.md#db-05)、[ACR-09](changes/ACR-001-market-data-rolling-retention.md#acr-09-sqlite迁移备份与回退)。本轮仅文档，无维护命令、配置文件或service实现。

<a id="deploy-07"></a>
## DEPLOY-07 Machine Maintenance Architecture部署前硬门槛

Requirement ID: OPS-DEPLOY-002。Machine artifacts为[人读版](MACHINE-MAINTENANCE-ARCHITECTURE.md)与[机器版](MACHINE-MAINTENANCE-ARCHITECTURE.yaml)。本轮允许将未完成runtime/主机拓扑明确记PLANNED/TBD，不因此宣称部署readiness。

在任何server deployment之前，必须针对最终integrated main重新生成/核对地图：exact main、runtime component trees/相关版本、代码路径与publicinterfaces、source-adapter registry/current admission、scheduler/job/config/safety ceilings、DB/immutable/mutable/raw/evidence/retention/backup、reverse proxy/frontend/backend/worker/DB/persistentpaths/logs/health拓扑。当前图与目标main有差异时，必须确定差异是否影响地图；任何material差异或未完成关键拓扑/安全项均拒绝通过，不能以旧freeze/未来期望路径代替当前代码。

核对记录绑定exact integrated main与reviewed artifact blob。仅后续metadata-only publication/其纯合并导致commit SHA变化且不改变runtime、拓扑、配置、map正文时，可用明确ancestor/tree/blob等价seal补足最终main绑定，不能自引用未来SHA、不能把runtime差异当metadata差异。fresh独立architecture/security/maintainability review零实质→FROZEN/PUBLISHED及真实核对证据，是WU044中部署前必要条件。WU040维护生成/拓扑核对材料，WU041确定性检查，WU044执行前再次验其final-main有效性；不新增循环DAG边。

此条件是既有Gate1→9之外的附加维护门槛，不更名/合并/代替任一Gate。Gate8仅用户真实验收；Gate9仍须独立明确具体release/host/entry/cost/scope的server部署授权。当前Release/Deployment NOT_PASSED、Gate8/9UNCLAIMED、serverNOT_AUTHORIZED，未创建ops/server或任何服务。
