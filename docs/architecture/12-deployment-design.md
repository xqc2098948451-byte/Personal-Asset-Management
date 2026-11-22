> 2026-11-22 正式发布交付范围已确认。正式服务器只接收运行所需的程序和产物，测试与历史演练留在隔离验收环境或归档位置。上传前核对实际包的成员清单。[正式发布的交付范围](../implementation/ROLE-RELEASE-WORKFLOW.md#正式发布的交付范围)

# 2026-10-29 WU042 分阶段试运行 V2（治理候选，待独审发布）

[UDR-013](../decisions/UDR-013-wu042-staged-trial-admission.md) 前瞻替代旧WU042全验收先于起月的冲突条款；目标Product12/Architecture26/Plan23，Frontend4不变。个人备份/最新市场替换按UDR012；正式Gate5/8/9不变。当前40/44、WU042未完成、S/E=null。

部署：新冻结政策发布不等于实际部署。仅精确受审RC/配置/操作及最小实际准入通过后记录S；S前旧11月4日期限有效，S后以Asia/Shanghai加一日历月得到E。新schema必要变更先在新目录副本演练；运行环境仅按固定受审停写/备份/迁移清单处理，禁止自动迁移或覆盖恢复。

本段不证明已发布或已部署；下方旧正文完整保留其原时点。

---

## 2026-10-28 一个日历月非生产试运行准入候选 — 未发布

[UDR-011](../decisions/UDR-011-one-month-nonproduction-trial.md) / [BCR-011](../changes/BCR-011-one-month-nonproduction-trial.md) / [ACR-024](changes/ACR-024-one-month-nonproduction-trial.md) / [IPCR-021](../implementation/changes/IPCR-021-one-month-nonproduction-trial.md)根据Owner明确选择，为WU041/WU042建立独立trial验收序列及 `INTEGRATED_COMPLETE_TRIAL_PROFILE`，与正式Gate1–9严格区分。两WU分别实际验收/审查/集成后才可按profile记40/44、41/44；当前仍39/44。TRIAL_G5_LOCAL仅同机真实加密/新目录恢复，formalGate5仍BLOCKED_INDEPENDENT_COPY，WU039整体和WU043/044未完成。

Owner预先授权在两trial验收后真实记录S并开始一个日历月，期末逐项落实独立备份、用户验收和生产授权；替换原两个月复审等待及七日profile对本轮明确月profile的限制，不改旧七日profile或正式生产门槛。月末无问题不自动完成其余WU。仅有界合成资料/既有准入来源/操作清单、现IP/ACL/资源/费用范围，实际能力/日期/多周期/故障和所有停止保护必须验证，不能靠新名称绕过缺工程。

下方正文保留其原时点；新目标ProductV11/ArchV25/PlanV22仅在精确独立审查和普通集成、manifest发布后生效。79需求/primary、44WU、100边不变，FrontendV4及业务规则不变。

---

## 2026-10-28 WU040 Phase1完成准入候选 — 未发布

[UDR-010](../decisions/UDR-010-wu040-phase1-completion.md) / [BCR-010](../changes/BCR-010-wu040-phase1-completion.md) / [ACR-023](changes/ACR-023-wu040-phase1-completion.md) / [IPCR-020](../implementation/changes/IPCR-020-wu040-phase1-completion.md)仅前瞻修订WU039→WU040边：WU039 Phase1代码已受审并集成main，可以满足WU040前置；WU040自身完整验收、审查和普通集成仍必须完成。治理发布不计完成，正式完成后集合只能为WU001–038加WU040，39/44；WU039整体仍未完成。

WU041完整RC/完整冻结功能与前置、79需求/A–T及原Gate条件不变，不自动开始或通过WU041。Gate5仍阻断、独立副本和真实取回未交付，Gate8/9及生产/MMA-PREDEPLOY原门槛不变；无来源、scheduler、业务清理、真实备份恢复、额外费用或期限扩展授权。79需求、primary归属、44WU、100直接边保持。以下旧正文均保留原出版时点，只有新manifest发布后本候选生效。

# 本地优先运行与未来部署

2026-10-26 **ACR-022 / BCR-009 分阶段候选（未发布）**：`tencent-pam` 可在后续单独授权下承载 PAM 的**非生产受限观察**与本地过渡备份，不能由本候选推导正式服务部署。WU039 Phase 1 本地恢复不满足独立副本或 Gate5；Gate5 继续阻断后续正式 Gate6–9，WU044 正式生产仍须完整独立副本、同 RC Gate1–8、MMA-PREDEPLOY 与独立 Gate9。`ACTUAL_OPERATIONAL_START` 必须由后续真实运行记录与 Owner 确认，两个月期满仅触发决策复审，不自动购买、清理、迁移。见 [UDR-002](../decisions/UDR-002-phased-local-backup.md)、[ACR-022](changes/ACR-022-phased-local-backup-recovery.md)。下方已发布 V22 合同保留至正式集成。

2026-10-26 prospective V22 candidate: [ACR-021](changes/ACR-021-linux-server-first-testing.md) / [BCR-008](../changes/BCR-008-linux-server-first-acceptance.md) 将下述旧本地拓扑和 Gate2–7 执行地点前瞻改为隔离 Linux 测试环境；Windows 仅开发可选。九 Gate 标识与顺序不变，LOCAL 是历史机器名。隔离测试部署授权、真实来源、scheduler、备份恢复、破坏性故障操作授权和正式生产 Gate9 各自独立；本候选未发布、未部署、无 Gate PASS。

V15 governing candidate: [ACR-014](changes/ACR-014-linux-unified-source-infrastructure.md) fixes Linux production, Windows development-only, a shared GenericOfficialSourceTransport and equal-default/independent FundRefreshPolicy/BondRefreshPolicy. It prospectively supersedes Windows-only production mechanisms in ACR-011/012; platform-neutral network/time/persistence/schema safeguards continue under the exact replacement contract. Historical phase notes below retain their original time/scope. Only exact review + manifest publication + ordinary integration makes V15 effective. ProductV4/FrontendV3 remain unchanged; four old STOP roots remain immutable. New implementation is authorized only after that governance gate, with scheduler/cleanup disabled and deployment/Gates unclaimed.

Published baseline: `ARCHITECTURE_BASELINE_V1`（原 manifest / Git 引用不变）

Baseline: `ARCHITECTURE_BASELINE_V2`

Status: `FROZEN / READY FOR PUBLICATION`

本工作副本固定 [ACR-001](changes/ACR-001-market-data-rolling-retention.md) 已通过最终独立评审的 ARCHITECTURE_BASELINE_V2 冻结正文，等待单独 publication；未变更的 V1 正文按原 Git blob 继承到 V2。文中原冻结阶段/未实施记录仅代表当时阶段，本次无应用实现或部署授权。

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1`，产品发布 commit `15f1875d262234c2c550d40d114c54c40b546dd8`。

<a id="deploy-01"></a>
## DEPLOY-01 用户选择与 Linux 测试拓扑

Requirement IDs: OPS-007、OPS-DEPLOY-001、SYS-007、UI-007。

Owner 当前决定以 Linux 服务作为主要运行、集成测试与用户验收环境，原生 Python/Node、本地密码继续；Windows 本地生产式运行不再作为发布前置。不要求 Docker Desktop/Compose/WSL2/Redis，本候选不安装软件、购买资源或创建服务。Native packaging见 [ADR-006](adr/ADR-006-native-runtime.md)。

| 隔离 Linux 测试组件 | 运行形态 | Gate2 真实验证 |
| --- | --- | --- |
| Frontend | Node24 LTS构建Vue静态产物，由Caddy2 serve | 使用build产物，非Vite dev/mocks |
| Backend/API | Python3.13 venv，Django5.2 LTS / 维护中且兼容 Django5.2 与 Python3.13 的 DRF3.x / Waitress3，loopback | DEBUG=False、登录/CSRF、实际API |
| Database | 专用 Linux SQLite 文件、rollback DELETE、相同 schema，独立于生产库 | 真磁盘、重启保存、完整性/权限 |
| Scheduler | 同venv独立APScheduler单实例 | 实际job/lease/heartbeat/恢复 |
| Collectors | 同scheduler/域适配器访问批准匿名公开sources | 真实NAV/QDII/ABC/contract，不把fixtures当live |
| Reverse proxy/TLS | 原生 Caddy；受控 HTTPS 入口、后端 127.0.0.1 | Owner 批准入口与可信 TLS、安全场景；公网默认关闭 |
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

Node 只参与 build，运行时前端静态服务与 Python 独立，不需要 Node 守护进程。Python/DRF/Node/Caddy/age 精确版本及文件 hash 在实施开始、兼容/安全核验后锁定；开发与 Linux 测试使用相同应用依赖/算法/产物协议，平台 binary 分别验证，不误称不同 OS 的 binary hash 相同。

Linux 测试启动/停止/状态管理是未来原生 operator 入口：web、scheduler 与 Caddy 分别受 systemd 管理，scheduler 默认禁用，只有单独授权才运行作业；日志各自受限保存，失败明确返回。运行与服务进程都不能依赖 Codex Desktop 是否打开，不把 Codex 终端生命期当守护服务。Windows 开发脚本不作为发布门槛。

<a id="deploy-02"></a>
## DEPLOY-02 配置一致性与持久数据

Requirement IDs: OPS-007、OPS-001、HIST-003、OPS-DEPLOY-001。

环境共享同模块/DB逻辑/params schema/来源适配/算法：Windows 或其他开发环境仅用于迭代与隔离自动测试；isolated-linux-test 用完整真实系统完成 Gate2–8；production-linux 在独立 Gate9 后使用已核准 release 与生产配置。差异只限 host/path、TLS trust、独立 secret、service manager、网络资源；所有差异进入 config manifest 并测试，测试 DB/密钥/非生产数据与生产隔离。

未来release package含source commit、dependency locks/hashes、frontend dist hash、calculator/schema/source-adapter版本、配置schema与手动部署记录。用户账户DB、retained市场证据metadata/body、pins/lifecycle、retention配置、backup、日志和secret放独立data根，禁止覆盖代码release时删除data。retention是版本化运维配置，不是投资策略；分别配置observation/body/universe期限、batch size/cadence/预算与可选维护阈值，本ACR不确定最终天数。路径来源受限，不接受浏览器任意文件路径。

生产启动不得自动执行未授权migration/改写DB；后续schema变更在独立review、备份、restore与明确维护授权后执行。当前阶段没有schema或migration文件。

未获受控 Linux 测试 TLS 信任决定时 loopback HTTP 仅用于开发 debug，不把它等同 HTTPS 安全验收；这不阻止本轮设计候选，但阻止未来相应 Gate 声称通过。

<a id="deploy-03"></a>
## DEPLOY-03 Linux 测试服务与未来正式发布

Requirement IDs: SYS-006、SYS-007、OPS-007、OPS-DEPLOY-001。

隔离 Linux 测试候选与未来生产候选均为 Owner 明确授权的主机范围：Caddy2 静态/HTTPS 受控入口；Waitress Web 与 APScheduler 独立 systemd units，scheduler 默认关闭；专用非 root 身份使用各环境独立 SQLite/evidence 目录；age 备份按批准路径输出。测试独立数据库、独立密钥、非生产数据、最小权限、默认关闭公网，并设置资源/费用/期限上限。DB/scheduler/backend 不直接公网监听；无容器平台、DB开放端口、交易/账户连接/Push服务。测试部署不产生生产主机或服务授权。

Choice适合单用户小规模，代价是手动维护OS/runtime和服务定义；以后若容量/多用户需要其他DB或queue，应先技术架构review并验证迁移。主机规格、provider、public/private入口、域名/证书和费用尚未由用户授权，不承诺“零服务器成本”，本轮无server access。

未来正式手动发布操作顺序：锁定 release 与配置→完成 Gate1–8、MMA-PREDEPLOY→取得该生产 release/主机/入口/费用/范围的独立 Gate9→维护窗口与 pre-release backup→stage release→经批准 schema 维护（若有）→切换 web/scheduler→health/安全/来源 date/关键 UI 核对→记录 release/last maintenance。测试部署许可和日志不可充作 Gate9。发生异常优先代码/配置回退；若 schema 已变，按获批 restore/forward 修复方案处理，不直接降级库导致数据损坏。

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

V22 candidate effective interpretation: Gate1 是完整自动化测试；Gate2–7 在隔离 Linux 测试环境对同一 RC 真实执行；Gate8 由用户本人经受控 HTTPS 入口操作并签署；Gate9 只批准正式生产部署。上述 LOCAL 标识为保留的历史机器名称。测试部署须先有单独 Owner 授权，且不授真实来源请求、scheduler 激活、GC/retention cleanup、backup/restore 或破坏性故障演练权限；各操作还须分别满足 ACR-021 §3 的审批与安全门槛。

第8项只能由用户本人实际使用隔离 Linux 测试系统后确认，Codex/GPT/E2E不能代替；第9项是针对正式生产部署的独立明确授权，不能从测试部署、架构review或用户选择原生环境推导。门槛证据规格见 [TEST-03](10-testing-strategy.md#test-03)，冻结authority见 [Product Boundaries](../PRODUCT_BOUNDARIES.md#server-deployment-hard-gate)。

当前所有部署Gate为NOT RUN / NOT AUTHORIZED，本轮只完成架构文档；没有启动Frontend/Backend/Database/Scheduler/Collector，也没有访问服务器。

<a id="deploy-05"></a>
## DEPLOY-05 用户决策与退出条件

Requirement IDs: SYS-001、SYS-004、OPS-DEPLOY-001。

需要用户决定的内容见 [架构索引](README.md#arch-user-decisions)：隔离 Linux 测试 TLS/受控入口与 host/资源费用边界、backup key/介质和恢复目标、未来正式生产 host/入口/费用，必要付费 data source 仅条件事项。测试部署授权与正式生产 Gate9 分开。框架/library/数据库等由Codex/GPT技术判断，不将普通技术选项转给用户。

本次Architecture V2 freeze work提交仅推送feature branch后停止，返回GPT验证冻结提交；不发布manifest，不合并main，不开始WU-010。架构评审通过及正文冻结不自动授予实现或server access；后续publication/Implementation Plan amendment/Work Unit均需另行授权。

<a id="deploy-06"></a>
## DEPLOY-06 Retention operational maintenance

Requirement IDs: UI-007、OPS-001、OPS-007、HIST-003、HIST-004、OPS-DEPLOY-001。

开发环境、隔离 Linux 测试与未来正式 Linux 共享 policy/schema 和 GC 保护语义，路径/权限/磁盘测量按平台验证。未配置或冲突不删保护数据，System Health 记录 maintenance warning；retention schedule 依附单 scheduler，激活需独立操作授权，无新守护依赖或部署权限。backup/restore 携带 policy/pins/lifecycle，代码发布和日志轮转不能替代 retention 删除边界。

SQLite row delete释放可重用页，不保证文件立即缩小。可选VACUUM/物理压缩独立于每轮GC，只有明确健康/磁盘阈值、可恢复backup与integrity前置条件、维护窗口/写入协调、足够临时磁盘和失败回退时才可执行；不改DELETE journal/WAL/DB线，不自动执行压缩或migration。见 [DB-05](03-database-design.md#db-05)、[ACR-09](changes/ACR-001-market-data-rolling-retention.md#acr-09-sqlite迁移备份与回退)。本轮仅文档，无维护命令、配置文件或service实现。

<a id="deploy-07"></a>
## DEPLOY-07 Machine Maintenance Architecture部署前硬门槛

Requirement ID: OPS-DEPLOY-002。Machine artifacts为[人读版](MACHINE-MAINTENANCE-ARCHITECTURE.md)与[机器版](MACHINE-MAINTENANCE-ARCHITECTURE.yaml)。本轮允许将未完成runtime/主机拓扑明确记PLANNED/TBD，不因此宣称部署readiness。

在任何server deployment之前，必须针对最终integrated main重新生成/核对地图：exact main、runtime component trees/相关版本、代码路径与publicinterfaces、source-adapter registry/current admission、scheduler/job/config/safety ceilings、DB/immutable/mutable/raw/evidence/retention/backup、reverse proxy/frontend/backend/worker/DB/persistentpaths/logs/health拓扑。当前图与目标main有差异时，必须确定差异是否影响地图；任何material差异或未完成关键拓扑/安全项均拒绝通过，不能以旧freeze/未来期望路径代替当前代码。

核对记录绑定exact integrated main与reviewed artifact blob。仅后续metadata-only publication/其纯合并导致commit SHA变化且不改变runtime、拓扑、配置、map正文时，可用明确ancestor/tree/blob等价seal补足最终main绑定，不能自引用未来SHA、不能把runtime差异当metadata差异。fresh独立architecture/security/maintainability review零实质→FROZEN/PUBLISHED及真实核对证据，是WU044中部署前必要条件。WU040维护生成/拓扑核对材料，WU041确定性检查，WU044执行前再次验其final-main有效性；不新增循环DAG边。

此条件是既有Gate1→9之外的附加维护门槛，不更名/合并/代替任一Gate。Gate8仅用户真实验收；Gate9仍须独立明确具体release/host/entry/cost/scope的server部署授权。当前Release/Deployment NOT_PASSED、Gate8/9UNCLAIMED、serverNOT_AUTHORIZED，未创建ops/server或任何服务。
