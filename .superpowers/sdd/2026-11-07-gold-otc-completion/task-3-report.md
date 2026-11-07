# Task3 黄金运行/计算/备份接入报告

日期：2026-11-07。基线：70b3ec3a04823bee6f7dc327bb6fb1d4e22a0cdd。范围仅 Task3；未进行主机操作、网络采集、加密、真实恢复、清理或发布，没有修改 Personal-Asset-Management 工作树。

## 实际变更

- 三个 gold job 接到现有独立 scheduler：gold-nav-refresh→gold-nav，gold-fee-refresh→gold-fees，gold-return-refresh→gold-returns。黄金 scope 的 effective_from_utc 由发布者显式给定，job UUID 稳定，next_slot 必须选启用后的真实未来合法槽。普通900秒，重任务3000秒；既有 E、小时槽底和22:50截止不扩大。
- 旧 calendar_collection_policy.expected_manifest 的 heavy_lanes 四项保持原字节语义；黄金窗口单独读取前向 gold scope。原 collection BASE_KEYS、前序定义、profile/RC/S/E 不重写。未装 gold scope 时13定义/12启用/16监控通道，安装后增加3。共享父/池资源限制、同源5.1秒、30秒HTTP和PDF进程锁仍沿原机制。
- 正常费用五槽只监测已归档版本信号；无新版本时，仅交易日18点处理月度缺口。成功月内跳过，失败保留债务并在后续交易日18点补缺；新的当前月原文版本可重新进入，但不重置已有父级每日一次机会。版本机会本身持久化，不能把同一失败新版本反复当新信号。独立初采仍受原日机会限制。
- 捕获估值输入时，仅增加真实未归档 gold Holding 的42个新代码对应合同；000307保留原合同。43池数据不会生成个人持仓。新捕获取精确NAV；旧 InputCapture 保持旧ID/manifest，不读取当前池值重算。黄金QDII未具逐基金开放安排时返回明确 UNKNOWN，并阻止任意频率自动模拟扣款。
- 健康聚合从实际检查终态和黄金池覆盖读取，区分来源失败与缺覆盖，不捏造NAV披露期限。基础监控仅在已启用黄金范围时将读取上限扩至16作业，不增加虚假UNKNOWN行。
- 新 backup/gold_data.py 纳入GoldFundDataRevision所有历史、失败/未完成尝试、原文和两个Au99.99端点。NAV归档要求闭合精确CNY SHARE_IDENTITY；BENCHMARK逻辑base_evidence_id用归档对象解析，禁止回退查询实时ORM。v1行与A→B→A event-v2行均重放原文，原hash/FK不改。
- split schema仍使用既有v2可选迁移前缀，增加0036末尾；旧无gold表包、早期实际数据库迁移前缀仍兼容。离线新库导入维持本地FK/不可变触发器，个人表不改。没有新增加密/真实恢复资格。

## 稳定接口与 Task4 七角色交接

```python
# 在候选代码哈希核验、包路径覆盖之后，任何gold catalog/scope访问之前：
from pam.market.gold_runtime import install_resources, load_scope
install_resources(candidate_root / 'market' / 'data')

from pam.market import gold_scope
manifest = gold_scope.expected_manifest(effective_from_utc)  # 显式实际启用边界，ISO UTC字符串
# Root受审原子安装：config/gold-otc-v1.json、SystemSetting(key='gold-otc-v1',version=1,value=manifest)
# job_rows生成值就是manifest['jobs']；仅安装三个新行，原行不改。
gold_scope.install_scope(manifest)  # prepared隔离图可用
rows = gold_scope.job_rows()
load_scope(config_root, manifest, database=None)  # 真实角色校验配置文件；可传sqlite3连接校验setting
# 如分开校验：gold_scope.require_setting(database)
```

原生loader参考只读查看了 `D:/Asset Manage/pam-unified-fund-pool-20261107/candidate-r2/release/runtime.py` 的verify/install/resources/entry片段。仅改 `pam.market.__path__` 无法改变基础包importlib.resources loader；新增gold_runtime明确绑定gold_catalog专用数据目录，不动旧资源消费者。真实前向runtime必须在文件闭包/manifest中纳入gold_scope字段、上述显式安装调用，并在所有七角色（web/scheduler/storage/monitor/backup/restore/intraday的实际入口名以Root运行图为准）执行同一资源及scope核验。不能只依赖源码import或旧已缓存profile wrapper；源码fund_product_summary_entry也已补optional gold load，但外层显式hook仍是发布要求。

必须打入候选的新文件：`market/gold_initial.py`, `market/gold_runtime.py`, `jobs/gold.py`, `backup/gold_data.py`；以及Task1的全部gold模块、`market/data/gold-otc-scope-v1.json`、`market/migrations/0036_gold_fund_data_revisions.py`，Task2 API/holdings文件。Task3自有修改清单见实现commit的 `git show --stat`，特别包含config/trial_monitor.py、两条HTTP传输边界、fund_product_summary_entry、collection/backup闭包文件；不能漏掉它们只打gold新文件。

### 一次初采

```python
from pam.market.gold_initial import InitialActivity, run_initial, from_manifest, KEY
activity = InitialActivity(start, deadline, tuple(sorted(exact_codes)),
    eid_requests, benchmark_requests, max_bytes, max_pdfs, authority_sha256)
# KEY='gold-initial-v1'；受审manifest绑定为version=1 SystemSetting，不创建job或timer。
value = activity.manifest()
# Root持久安装该值并验证控制包权限/hash，然后：
result = run_initial(activity, store=body_store, owners=owner_registry,
    guard=bounded_live_authority_stop_guard, write_guard=fenced_short_write_guard)
```

- start/deadline必须真实UTC，deadline≤原E，总窗≤3000秒，不重新给予三个collector各50分钟；codes为43目录内有序唯一精确代码，父代码/固定两个来源由manifest派生并闭合。authority_sha256绑定Root控制包，Root guard负责核实其实际授权/STOP/环境/隔离父池；helper不会赋予主机权限。
- 单独 `gold-initial/once` 原子持久claim。成功、失败、预算停止、意外异常或杀进程后均不可重开；缺终态仍是已耗机会。每次调用先检查已耗情况。设置/代码/hash/窗口/预算不符在第一请求前失败。初采不伪造自然JobRun，所有子attempt slot_at均是真实start。
- 顺序 **fees→returns→nav**。报告精确CNY身份能补概要身份缺口；SGE来源失败只保留本源退避，独立EID NAV继续。总上限EID133、SGE4、256MiB、79 PDF；Root可收窄。网络流字节包含失败前已读块，归档缓存/版本读取也进入同一预算，同body缓存不重复收费；实际传输读取块至多64KiB，超限当块立即停止，不继续下载或解析。
- 使用同一collection_context共享host/PDF锁；Root需要把实际初采进程放在既有受审资源树并实施总deadline回收，helper本身不创建systemd服务/cgroup。成功/异常清理仍须Root控制器核对。最终budget/count结果记录于 `gold-initial-v1/receipt`；无资格重试。
- 原正常slot校验和日机会保留。归档验证从配对PERSONAL中的gold scope/initial设置读取初采时间，不使用当前全局scope/ORM。该接口不等于初采已执行。

## 验证证据

固定Python：`D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe -X utf8`；cwd `D:/PAMDIV/backend`。所有命令仅指定新/直接受影响文件，从未全量重跑。

RED：
- `-m pytest tests/unit/test_gold_operations.py -q`（随后重命名为test_gold_schedule.py避免pytest同名冲突）：3 failed，缺gold槽/有效边界/resource hook。
- `-m pytest tests/integration/test_gold_operations.py -q` 初版：2 failed，projection缺gold表、0036前置旧schema不再被信任。
- 同文件 `-k 'initial or scheduled' -q`：2 failed，缺初采入口及次日19点错误重试。
- unit文件 `-k qdii -q`：1 failed，未知QDII日历的DAILY模拟仍准入。
- integration文件 `-k monitor -q`：1 failed，16定义只读到13。
- `task-3-currency-closure-red.log`：1 failed，移除所有share身份后黄金NAV归档未被拒绝；已补闭包验证。

中间有限批次：98 passed；随后黄金+旧红利/日历备份30 passed。包含实际本地PDF提取、两个精确NAV、REPORT/PROFILE/v1-eventv2/SGE两端、离线新库原生导入与旧库前缀。

`task-3-focused.log`命令：
```powershell
& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest tests/unit/test_gold_schedule.py tests/integration/test_gold_operations.py tests/integration/test_gold_data.py tests/unit/test_collection_schedule.py tests/unit/test_collection_scope.py tests/unit/test_collection_resource_admission.py tests/unit/test_collection_pdf_admission.py tests/unit/test_collection_http_deadlines.py tests/integration/test_archive_calendar_collection_policy.py tests/integration/test_dividend_data_backup.py tests/backup/test_calendar_data.py tests/integration/test_trial_dispatcher.py tests/integration/test_product_summary_scope_loading.py tests/api/test_collection_lane_health.py tests/api/test_dividend_lane_health.py -q
```
该批163 passed、13 failed、3 skipped；13失败全部在既有calendar备份测试，真实原因是模块导入时固定cutoff+1分钟被长测试批次后的真实pin默认时间超过。修复仅冻结该文件测试pin时钟，保留所有生产验证。随后 `task-3-final-delta.log`：`-m pytest tests/unit/test_gold_schedule.py tests/integration/test_gold_operations.py tests/backup/test_calendar_data.py -q` →30 passed。没有掩盖上述失败或修改生产cutoff规则。

三项平台skip：Windows临时symlink权限两项、Linux flock描述符继承一项。实际Linux图/父池进程预算由Task4验证。

最终 `task-3-final-gold.log`：`-m pytest tests/unit/test_gold_schedule.py tests/integration/test_gold_operations.py tests/integration/test_dividend_data_backup.py -q` → **22 passed in 29.36s**。这是补充精确CNY归档闭包后的最终定向结果；最后生产修改之后未再改变源码。`git diff --check`通过。实现提交：`42dd13e`（feat(gold): integrate bounded lanes capture and archive closure）。

## 自审与尚未验证边界

- 本地scope关闭/打开、费率版本失败债务、父日锁、季度报告20点周检、未知QDII日历、初采真实UTC/单次额度/SGE独立失败、持有份额唯一NAV/旧capture、raw-only失败与长于900秒初采尝试归档、丢失CNY身份/基准首端拒绝均有结果断言。
- 未实际执行候选七角色Linux图、systemd预算、自然轮次、HTTP来源、线上Owner UI，未宣称上述通过；Root Task4需独立运行精确发布包。
- 完整同月真实备份仍PENDING；旧backup UNKNOWN/daily FAILED/restore OVERDUE等开放项不因本地恢复测试转PASS。
- 真实Au99.99旧历史入口403研究记录保持；没有网络请求、替代行情或绕过策略。
- 黄金QDII开放依据目前明确UNKNOWN；未新增开放安排采集或擅自套用美股日历。
