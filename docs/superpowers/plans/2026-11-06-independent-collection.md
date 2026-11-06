# Independent Collection and Change Monitoring Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 使已确认来源独立调度，按确认时段检查，变化才发布，农行保留报价→库存→补齐串行链。

**Architecture:** 单一受管调度管理器监督各独立执行器，每通道最多一个实例。采集器和连接按运行隔离，共享有界同源发送准入和短事务发布；所有新行为通过前向版本切换接入。

**Tech Stack:** 现有Python/Django、SQLite、APScheduler、Linux user systemd、Vue/TypeScript。

**Spec:** [已确认设计](../specs/2026-11-06-independent-collection-design.md)。Task1—5实现及定向验证完成，Task6原生证明/实际切换/启动热修完成；完整自然来源覆盖仍PENDING。[实际记录](../../implementation/INDEPENDENT-COLLECTION-20261106.md)优先于下方设计阶段估算与未勾选清单。

## Global Constraints

- 基金每日18、19、20、21、22点；农行柜台交易日09:30至17:30每小时，共9轮。
- 每轮截止`min(slot+15分钟,E)`；四参考行情保留180秒及各交易窗；曲线保留17:15—19:00有效窗口/每日一批。
- 失败等下轮、不重叠、不补历史漏槽；监测也计预算。无可靠更新标识则获取正常响应比较，变化复用原响应。
- 58人民币份额、农行0002及当前已确认端点；同域至少5秒、Retry-After优先。旧耗额/失败不清除。
- 保留原S/E、资源、备份及正式状态；不全量重测，不执行新crypto/清理/关机/生产或延期。

## Review Focus

- 同一采集器可变字段或数据库连接跨运行共享，导致证据串批：Task2必须复现并隔离。
- 分进程后原线程锁失效、429退避不共享：Task2用两个真实隔离worker和假传输证明。
- 正常响应内容未变化但日期/HTML变动，或同日净值修正：Task3覆盖变化和未变化两类。
- 末轮启动/重启/租约失效/原E到期，遗留子进程继续HTTP：Task1/2/6验证硬截止及无重放。
- 报价成功、补齐失败及旧schema备份兼容：Task4/6分别证明，不能用整体成功掩盖阶段失败。

## File map

以下为拟实现边界，不表示这些文件已经存在。保留既有模块职责，实施时如精确清单变更须同步修订此计划。

- 新建`backend/pam/jobs/collection_schedule.py`：纯计划槽/窗口/截止计算。
- 新建`backend/pam/jobs/collection_dispatch.py`及`collection_worker.py`：独立执行身份、单实例、租约及受管子进程。
- 新建`backend/pam/market/source_check.py`：响应比较、检查结果与业务变化决策；配套模型/迁移仅在Task3确定所需最小结构。
- 新建`backend/pam/market/host_admission.py`：跨执行器公平准入、共享退避。
- 修改`jobs/scheduler.py`、`trial_runtime.py`、`calculation_closure.py`及原生launcher：去除全局业务串行、小时整点和08—19点硬编码；不破坏旧历史回读。
- 修改`market/eid_transport.py`、`fund_live_collectors.py`、`collection_reports.py`、`fund_fee_runtime.py`、`confirmed_bonds.py`、`bond_reference_job.py`、`yield_runtime.py`、`intraday_reference_worker.py`及`intraday_reference_runtime.py`：接入通道和检查语义。
- 修改现有system health/API/前端合同及backup可信schema库存：只增加必要状态，不暴露技术原文或个人数额。

### Task 1: 前向计划槽与预算

**Interfaces:** `collection_schedule.slots(lane: str, day: date) -> tuple[datetime,...]`返回UTC计划槽；`deadline(lane: str, slot: datetime, E: datetime) -> datetime`；`eligible(lane: str, slot: datetime, now: datetime) -> bool`。持久化唯一身份包含lane、scope版本和slot；旧预算债务不能因前向版本免费恢复。

- [ ] 新建`tests/unit/test_collection_schedule.py`：基金五槽、农行九槽及原柜台日历、17:45/22:15、UTC转换、E更早、旧小时00约束不误拒绝30分；维护原四行情DST/假期测试。
- [ ] 运行`python -m pytest tests/unit/test_collection_schedule.py -q`，确认缺失接口导致失败。
- [ ] 实现以上三个纯函数；修改准入检查和预算为计划槽身份，监测包含在每槽额度内。
- [ ] 同一槽竞争只有一个机会；10:30:08不因9:30:10实际领取时刻误跳槽；旧Retry-After仍阻止发送。
- [ ] 切换日旧额度继续计数、耗尽不重置；旧派发与新派发互斥，首个完整日覆盖与切换日部分覆盖分别验收。
- [ ] 运行本任务及`tests/jobs/test_trial_source_batch_scope.py`、`tests/integration/test_trial_source_window.py`，只提交本任务代码和真实测试结果。

### Task 2: 独立执行和同源准入

**Interfaces:** `collection_dispatch.dispatch_due(now: datetime) -> tuple[str,...]`仅启动合法新槽；`collection_worker.run(lane: str, slot: datetime, run_id: str, generation: int) -> int`运行独立实例；`host_admission.acquire(host: str, request_key: str, deadline: datetime) -> bool`仅在持久化配额/退避允许时授权一次发送。

- [ ] 新建`tests/integration/test_collection_lanes.py`和`test_host_admission.py`：一个阻塞通道不阻塞另一个；同通道不能重入；两个进程发送至少间隔5秒，共享429等待；过期/撤销身份不能发布。
- [ ] 运行上述测试，确认当前全局单线程或不存在入口的失败。
- [ ] 实现受管worker、退出/取消/子进程回收，给每个运行构造独立采集实例及连接；统一host准入不持有长业务锁或SQLite事务。
- [ ] 加`_batch_started/_requests/detail_cache`隔离测试：两个基金任务交错运行，证据仅归属自己的run_id。
- [ ] 重启只接下一合法槽，原历史run和失败保持；既有STOP/E必须停止全部新执行器。
- [ ] 运行本任务及原scheduler生命周期相关回归，提交通过的最小改动。

### Task 3: 变化监测及基金接入

**Interfaces:** `source_check.compare(previous: dict|None, response: object, parse: Callable) -> CheckDecision`；decision限定`CHANGED/UNCHANGED/FAILED/UNKNOWN`，携带检查时间、源日期、指纹及本次响应引用。只有CHANGED进入现有证据归档/业务发布路径；未变化摘要按计划槽有界。

- [ ] 新建`tests/unit/test_source_check.py`及`tests/integration/test_fund_change_monitoring.py`：304有/无匹配基线、原文相同、HTML变化业务相同、同日净值修正、来源日期倒退、新公告/修订公告、定时生效、断网不是UNCHANGED。
- [ ] 运行确认失败；实现比较接口及必要的最小追加检查账本，保留不可变证据和旧来源历史。
- [ ] 仅对已有准入端点验证可靠条件请求能力；不支持则正常响应比较，不另发第二个GET。
- [ ] 基金NAV、资料、申购链和费率各通道接入；原正文20篇/分页界限不扩大。状态和限额仍由同一次公告解析生成。
- [ ] 费率每份额每槽最多一检查、五槽最多290个既有GET/日；移除阻止后续监测的当日快照跳过、两次上限和12份额轮次截断，保留原失败/未知债务，不产生额外轮次。
- [ ] 运行本任务及现有fund_live/fund_fee相关回归，确认未变化不新增完整业务快照、不触发估值；提交。

### Task 4: 农行串行链与其他独立通道

**Interfaces:** `collection_worker.run('abc-bond',...)`按报价→完整库存→缺失补齐执行，报价及补齐分别保留结果。四参考行情分别通过其feed key执行，复用原半小时预付机会，不允许旧单worker和新worker重复采集。

- [ ] 新建`tests/integration/test_abc_bond_lane.py`：09:30首次和17:30末轮、报价完成后才库存、全库存核验完才HTTP、同银行去重/跨银行不串、缓存命中不请求、资料失败不撤销报价、截止留待办。
- [ ] 运行确认失败，接入新窗口并保留每代码有界重试和共享来源退避；报价失败仅处理原合法待办，不创建虚构新报价代码。
- [ ] `yield_runtime`从reference回调拆出独立通道，维持原有效窗口和每日一批；四参考行情隔离feed执行，来源/交易窗/30分钟频率保持。
- [ ] 估值独立每300秒检查，只有业务输入变化触发有效计算；参考行情纯显示保持。
- [ ] 运行本任务、原bond_reference缓存/重试、yield及intraday相关回归，提交。

### Task 5: 监控与前端状态

- [ ] 补`tests/api/test_collection_lane_health.py`和前端settings定向测试：每通道槽/检查时间/源业务日/变化/失败独立，原有效资料在监测失败时继续展示且有明确提示。
- [ ] 运行确认失败；扩展最小健康DTO及严格前端解码，不以worker active/检查成功代替业务数据更新，不重新展示已要求隐藏的技术细节。
- [ ] 单源普通失败不触发全站STOP；已有真正存储/完整性保护保持。页面60秒GET不触发外部源请求。
- [ ] 运行相关前端测试、类型检查与构建，记录既有警告，提交。

### Task 6: 有限验证与可审核部署准备

- [ ] 新元数据若迁移，先补旧备份/当前MARKET投影兼容测试，运行`tests/integration/test_all_source_market_backup.py`及对应新增检查账本测试；不启动crypto或恢复。
- [ ] 使用离线假传输验证并发资源、截止/杀子进程、旧失败和债务保留；源HTTP0、不触碰运行库。原2vCPU/约4GB主机、父slice2560MiB/160%不扩容。
- [ ] 固定候选commit、manifest、scope、新旧unit图、持久化写集/请求预算及唯一恢复方案，做独立代码与精确操作审查；不得复用旧控制器或旧封签。
- [ ] 在Owner后续明确开始实施/部署的范围内才执行真实切换；原S/E、备份触发、STOP历史、来源及正式进度保持。
- [ ] 实际检查新旧执行器互斥、所有新unit受原到期路径控制，观察原计划槽并验证入库、监控和前端；未发生的自然周期继续PENDING。
- [ ] 更新项目状态为真实阶段。仅全部实际完成项记PASS，缺口分别保留；发布仓库实际结果，不全量重测。

## 本次自检

2026-11-06实施进展：独立调度、共享host准入、0031槽元数据、官方EID资料/费率通道、债券串行补齐、四参考行情隔离及健康DTO已实现。前端48项、类型/构建及后端分组定向回归已通过，未全量测试。官方EID产品概要已于设计后独立上线，费率采用该既有官方通道，不恢复已停用的东方财富费率生产器；旧290 GET估算由原EID已准入目录/正文/PDF界限替代。

独审修复并验证：共享时钟在锁后重取；Linux每运行独立systemd cgroup、原scheduler依赖及剩余槽硬截止，解决Chromium自建session逃逸。拟新增worker子slice1280MiB/120%/160tasks，父slice2560MiB/160%保持；参考行情512MiB/40%/48tasks。精确原生动作审查/内存迁移和备份投影/实际杀全树证明、服务器切换和自然周期仍待现场证据。下方未勾选项不得据此视为现场PASS。

设计业务选择已覆盖Task1—5；来源轻量能力、实际资源容量和真实自然周期只能在实施/现场阶段证明，当前不得标PASS。Task6中的实际主机动作尚未进行，评估阶段不因本计划而启动来源、备份、迁移、worker或定时器。
