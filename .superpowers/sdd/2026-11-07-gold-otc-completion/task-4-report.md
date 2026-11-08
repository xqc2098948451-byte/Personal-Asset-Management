# Task4 本地 operational package 交付报告

日期：2026-11-08。本报告仅记录 Task4 的**本地工具准备与新定向测试**，不是黄金已部署/已初采/Task4全部完成的报告。

## 当前状态

- **LOCAL_PREPARED**：`D:/Asset Manage/pam-gold-otc-20261107/publication/` 已提供具体 Linux HostAdapter、create-only source/UI/control staging、单次0036+scope+三定义准入、真实UTC初采、独立finalizer、七角色分相位图、实际Owner公开pool导出、本地真实TS decoder与外部TLS验证工具。
- **NOT_FROZEN / NOT_INDEPENDENTLY_APPROVED / NOT_STAGED**：没有填写或假定最终实际 authority时间、baseline哈希、控制包review或最终source身份；没有执行主机工具。
- **PENDING**：最终产品源码全分支审查及必要修复、实际Linux图、迁移/准入、真实来源、API→decoder、自然估值、下一合法自然采集、完整同月备份、最终仓库实施记录和实际集成独审。
- Root已独立完成原有STOP恢复；本子任务仅阅读其已有 metadata 快照，未参与该主机 mutation，也未把恢复当作黄金发布证据。新包继续硬拒绝 STOP、active BackupLease、其他controller和过期窗口。

准备起点是brief中的 `d469dbe`；期间Root只提交恢复/进度文档，local decoder编译smoke记录的HEAD为 `ca574e95d5dba48caa8f96ffdfcf5d6c98cdbe30`。它**不是最终黄金发布身份**。Root随后提示全分支审查可能涉及160719未分级报告身份的必要修复，本子任务未擅改产品源码，也未冻结该版本的实际plan。

## 新文件和实际行为

完整使用方法/字段/顺序见外部目录 `HOST_ADAPTER.md`。

- `contract.py`：独立plan/review/raw-control闭包，真实UTC、≤3600s业务窗、≤300s metadata tail、原S/E、STOP、BackupLease、运行中活动、原父/池资源、expiry timer与coordination门禁。初采authority独立于plan SHA；typed activity只在worker真实开始时创建，复用000307上游、fees→returns→nav、EID≤133/SGE≤4/256MiB/79PDF/≤3000s；保留至少180s给业务窗内重启/读取核验。
- `admission.py`：真实SQLite BEGIN IMMEDIATE原子事务，最多60s，progress handler、严格SQL authorizer。只允许实际0036目标表/两索引/四不可变trigger、单migration record、一个gold setting和三个new definitions；拒绝旧表DML/DDL，旧settings和旧definitions/cursors全行不变，个人事实仅COUNT不读取金额。每个new cursor按实际插入时刻的下一未来合法槽计算。原disabled definition仍保留，actual结果必须16defs/15enabled。
- `collect_local_ddl.py` / `migration_ddl.py`：前者编译真实产品0036单迁移SQL，不执行迁移；后者在原生prospective完整MigrationLoader图上证明仅0036一项、重新编译并逐字/哈希匹配plan。不会调用 migrate all。
- `native_common.py` / `native_process.py`：新生成文件，仅文本提取旧已审查的private-file/read-only/drain/freeze primitives；`build_native_tools.py`不import或运行旧controller。
- `role_preflight.py`：每个角色都是新进程。prospective证明新gold config/setting/table真实缺席，只对新gold scope提供标记清楚的binding；旧scope file/setting仍真实验证。原native完整preflight严格要求schema equality，因此只在actual执行。prospective scheduler在`gold_scope.validation_scope(None)`下用原实装校验真实13/12旧行并构建旧handlers，再独立构建三个gold纯closure；不虚构ORM未来行。actual取消所有gold/unit虚拟，执行真实0036/16/15。backup角色只证明loader/model/projection contract，不跑crypto/manage。
- `controller.py` / `native_host.py` / `entry.py`：具体Linux适配层，不留抽象部署工作给Root。保存durable phase；暂停原普通timers、自然排空、原SIGSTOP线程确认与writer检查、TERM→CONT、自然lease过期、三core停止；只替换七角色source pins与Caddy UI root，核验原资源。迁移和初采均持有原scheduler ProcessLock。正常恢复原三core/五timer，不动expiry计划。
- `mutation_worker.py`：分离admit/initial/audit。初采在原`pam-trial-collection.slice`下，单512MiB/16tasks worker+已有1280MiB/120%池、2560MiB/160%父；真实start只捕获一次，typed setting/once claim不重开；使用原host/PDF/day机制。原scheduler lease generation必须保持已过期，未创建自然JobRun或延长期限。超时/异常停止只属于本plan Description的精确初采unit并回收后代。
- independent `entry.py ... finalizer`：不依赖业务窗仍未过期；核验本包与七角色/Caddy仍属该计划before/after identity。ARMED后未完整完成则创建/保留STOP、停止原core/普通timer及自有initialunit、始终处理本控制器冻结的原pid。无清STOP、无回滚、无自动重启core、无数据清理。
- `read_baseline.py` / `prepare_package.py` / `pack_reviewed.py` / `stage.py` / `stage_entry.py` / `launch_command.py`：真实只读baseline→Root明确参数冻结→独审后payload→create-only stage→生成精确systemd argv。所有工具没有SSH代码。创建部分失败保留文件，不能静默覆盖/重用相同roots。
- `probe_api.py`：只导出实际Owner独立公开基金池quarter/annual原始wire及SHA，不访问个人`/gold/`事实；明确标为process-local真实handler/DB读取，匿名实际HTTPS403由native/外部工具另查。
- `build_decoder.cjs` / `decode_actual.mjs`：编译实际pool.ts、decode.ts和精确原ApiError类AST、code-labels，输入/输出SHA闭合；本机Node按实际Owner wire解码并只返回公开覆盖计数，标签`LOCAL_NODE_ON_ACTUAL_OWNER_WIRE`。不在主机安装Node，不用Python仿写decoder。
- `verify_external.py`：Windows正常TLS信任链读取实际静态树、`/gold` route和匿名pool403，无Owner凭据或财务数据。

## 定向验证

固定Python：`D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe -X utf8`。cwd为外部publication目录。仅运行新`test_controls.py`，没有重跑Task1–3完成的测试或全套。

首次47项：45 passed、2 failed。真实SQLite authorizer拦截了CREATE INDEX内部触发的`SQLITE_REINDEX`；补充仅新`gold_data_latest`及新gold evidence索引的允许分支，其余旧表/索引写仍拒绝。随后47 passed。

加入真实产品0036编译测试时，最小Django配置缺少`pam.core`导致模型注册失败；修正该**本地编译器配置**为只安装`pam.core`，不改变产品。实际Migration SQL经该operational admission在内存SQLite落下，并验证Gold列和IMMUTABLE_RECORD trigger。实际产品`InitialActivity`43份/18父manifest roundtrip通过。

最后新增scope absent-only、payload字节闭包、systemd timeout仍回收、保护动作异常仍thaw以及实际`1.600000s`资源格式检查。最终命令：

```powershell
& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest 'D:/Asset Manage/pam-gold-otc-20261107/publication/test_controls.py' -q
```

最后结果与耗时以 `publication/controls-final.log` 为准；当前 **58 passed**。测试是功能执行/真实SQLite/故障注入，不是source grep。

所有publication Python文件逐个`compile(bytes,...,'exec')`做语法检查；Node24.22.1对两个JS脚本做`--check`，并成功编译实际TS decoder。smoke目录`decoder-local-smoke/`的frontend tree为`d220c01630e0cd524fa2102f20a00d595fcdeb98`，decoder SHA为`f9ac86a33fdd00feb542294bcddab9136fce6ec2c780b2524d47acf24ca85e6f`；这仅证明本地编译，没有任何真实Owner wire输入，所以实际decoder状态仍PENDING。

## 明确限制与Root必须执行的事项

1. 完成当前产品全分支审查和集中必要修复；新HEAD变化后重建source/UI/decoder provenance。未把可能的160719问题当已解决。
2. 本地串行coordination重新claim，读取新鲜实际baseline（现有恢复后的01:40:15快照仅供结构参考，不能当未来发布的新鲜时间）。本包主机只能验证sealed coordination snapshot+实际controller singleton；Root启动前必须实核Windows coordination仍属同一claim。
3. 选择真实effective boundary、business/audit deadlines和独立authority；冻结完整可review包，取得精确独审。未生成任何实际review.json或批准声明。
4. Root实际stage与launch，持续追踪controller/ExecStopPost、七角色原生图、父池cgroup与进程回收；本机测试不能替代Linux行为。若native SQL或source/model图不匹配，工具会拒绝，需集中修复后重新review，不能绕过。
5. 读取实际source结果/typed receipt，取得公开Owner pool wire并执行本地实际decoder及外部TLS。`publication completed`只表示代码/准入流程完成，不提升来源可用覆盖，也不自动证明全量金数据取得。
6. 分别取得自然新输入估值、下一合法自然采集、完整同月备份证据；不存在时PENDING。不会为本任务主动触发新备份/crypto。
7. Root更新正式实施文档/状态/覆盖缺项/ledger，并完成独立实际集成审查。正式40/44/WU042、个人事实、原S/E和权限保持原样。

未执行：SSH、网络/来源HTTP、主机mutation、实际迁移/初采、crypto、真实恢复、清理、Windows/Linux关机。未修改backend/frontend产品代码或原工具文件。所有新文件只在授权publication目录及本报告路径。

## Ops fix round 1 — O1 / O2（2026-11-08）

已逐项阅读 `task-4-ops-review-report.md` 两项 Important。以下是本地实现交接，**尚未取得 ops 限定复审/精确冻结执行批准**。此前段落保留为初交付记录；随后另行授权的 SOURCE 集中修复已提交 `607bd91d371ff669c4eb1c91a87e77c53845372a`，详见 whole-source-fix-report.md，Root 已告知其独立复审 PASS。该 SOURCE HEAD 本轮 ops 未再修改/提交。

### O1：短暂准入停服与初采服务隔离分开

- `controller.py` 在 actual 七角色验证及 stopped gate 后持久化 WEB_STARTING，调用 concrete `NativeHost.start_web_and_verify`；新 web/Caddy 的真实 PID/起始身份/cmdline、source/manifest/config、原 MemoryMax/CPU/Tasks、实际静态树 SHA 和匿名403 全部通过后才进入 INITIAL。
- `contract.live_gate` 新增明确 serving 模式：恰好 web/Caddy 活跃，scheduler 与其余角色停止，原 lease 已过期、无其他工作、STOPfalse、原 S/E/资源/ownership 门禁均仍满足；不能把 stopped、serving、resumed 混用。WEB_STARTING 属于 armed failure/finalizer 保护阶段。
- 初采每次来源/写入 guard 使用 serving 模式，原 ProcessLock/generation/预算不变。初采与有界审计结束后只启动 scheduler、验证新 generation，再恢复原 timers。保持原 3000s、3600s/300s窗口和至少180s恢复余量；不延长停机授权。web768MiB/80%、Caddy128MiB/10%、controller512MiB/20%、initial512MiB/16tasks仍受原父2560MiB/160%和pool1280MiB/120%约束，均不改unit资源。
- 新 `initial_dml.py` 在 fresh -I 初采子进程、native/Django setup前安装 SQLite authorizer，覆盖所有该进程的后来连接：仅 public `market_*` DML 与 `jobs_systemsetting` INSERT；拒绝个人表、scheduler/definitions/backup、DDL/ATTACH和危险PRAGMA。包括 trigger 内写入。此限制不进入 web 进程，不新增中间件。
- 初采文件回执携带 process_dml（kind/连接数/拒绝次数/公开表名），audit核对计划身份与actual activity、要求无拒绝并验证policy；保留单事务准入旧表拒绝/COUNT证据。初采后不再比较全局个人表COUNT，因此Owner并发合法个人写入不会被错误归为初采违规或导致停服。没有读取个人金额。
- `prepare_package.py` 将新 `initial_dml.py` 纳入实际冻结控制字节闭包；不让Root另实现adapter。

### O2：STOP持久化失败仍完成所有保护尝试

- `NativeHost.protect_without_cleanup` 将STOP创建纳入错误收集，随后独立尝试停止core/timers、回收精确plan Description的initial unit、TERM/CONT本包冻结PID。任何前一步失败都不跳过后一步。
- ENOSPC/EIO等以 `PROTECTION_FAILURES` 汇总保留，绝不报告STOP已成功持久化；controller回执可写时另记protection_error。并发O_EXCL冲突只在STOP确已出现时保留其原字节。独立ExecStopPost finalizer使用同一保护实现。

### 定向RED / GREEN（没有重跑58项全套）

cwd：`D:/Asset Manage/pam-gold-otc-20261107/publication`。所有下列日志均保留原始输出，测试无主机I/O。

```powershell
& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest test_ops_fix1.py -q --tb=short
# ops-fix1-red.log: 10 failed, 3 passed in 0.16s

& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest test_ops_fix1.py test_controls.py -k 'initial_begins or serving_ or stop_write_fault or protection_collects or initial_process_dml or armed_faults or pre_arm_fault or resumed_natural' -q --tb=short
# ops-fix1-green1.log: 24 passed, 47 deselected in 0.19s

& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest test_ops_fix1.py test_controls.py -k 'initial_begins or serving_ or stop_write_fault or protection_collects or initial_process or native_web or controller_receipt or armed_faults or pre_arm_fault or resumed_natural or protection_thaws or initial_transport_timeout' -q --tb=short
# ops-fix1-green-final.log: 33 passed, 45 deselected in 0.21s

& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest test_ops_fix1.py::test_fresh_django_connection_initializes_under_process_fence -q --tb=short
# ops-fix1-django-smoke.log: 1 failed in 0.51s (see below; not success evidence)

& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest test_ops_fix1.py -k 'initial_process or fresh_django' -q --tb=short
# ops-fix1-django-green.log: 3 passed, 18 deselected in 0.49s
```

新增真实 fresh Django/SQLite smoke 发现 Django 用 `connect(database=...)` 而非位置参数；将封装参数名从target改为database，并仅重跑该连接/个人DML/trigger三项，通过。另删除 native setup前的 connections.close_all，避免提前解析尚未安装的sealed Django settings；本入口是全新-I进程，原控制bootstrap在此之前没有打开DB。该smoke使用真实Django BEGIN IMMEDIATE/journal_modeDELETE/recursive_triggersON初始化和public DML，不是source grep。

最终证据覆盖34个不同用例（33项集合+新增Django smoke，后3项含2项受改动影响的重复验证），涵盖 web先于initial、scheduler后于audit、serving phase拒绝错误core/role、真实native web PID/封签/资源门禁、ENOSPC/EIO/EEXIST直接和finalizer路径、多保护同时失败仍thaw、Owner另进程写允许、initial个人表/trigger写拒绝。旧58项结果仍仅引用 `controls-final.log`，不冒称本轮重跑。

### 新manifest与精确文件差异

- `publication/local-controls-manifest.json`：27文件，23个Python AST语法检查通过；SHA256 `a787c84bd2cc2cc50536c7c14f15752475cdceb1bd3113c296808502f5928f19`。状态仍LOCAL_PREPARED_NOT_APPROVED_NOT_DEPLOYED。
- `publication/local-controls-manifest-before-fix1.json` 保留原25文件manifest原字节，SHA256 `8e5bcc904b423ebf48248b1fc2050686ee702f8119fc87e1f1091e2c6462c92d`。
- `publication/ops-fix1-file-delta.json` 精确列出9个变化文件的before/after size/SHA，新增文件before为null；SHA256 `5d179696bc6d9e954595531533b49d49482ee8a9bb875c6b5e966b910e8eca0b`。
- 9个文件：HOST_ADAPTER.md、contract.py、controller.py、initial_dml.py（新）、mutation_worker.py、native_host.py、prepare_package.py、test_controls.py、test_ops_fix1.py（新）。其余原声明文件字节不变。报告自身在SDD，未提交，不改变源码HEAD。

Root下一步：限定复审O1/O2和新initial DML fence、核对新manifest；随后读取新鲜baseline/coordination，冻结source607bd91与真实时间/authority/plan/review，并执行原任务已授权的实际步骤。真实Linux行为/实际初采/实际wire解码/TLS/自然估值/下一自然采集/完整同月备份仍未由本agent执行，全部维持既有PENDING边界。未执行SSH、网络、主机服务或数据库动作、来源HTTP、backup/crypto、清理或关机。

## Ops fix round 2 — N1 原共享host状态写集（2026-11-08）

已逐字阅读 `task-4-ops-fix1-review-report.md`。该报告确认O1/O2均ADDRESSED，本轮没有重做它们。仅修复新N1：initial DML fence误拒绝原host_admission对已有SystemSetting的UPDATE。本轮实现/定向验证完成，**仍待Root唯一限定复审与实际精确执行批准**。

### 最小变更

- `initial_dml.py` 的authorizer只为 `jobs_systemsetting` 直接UPDATE增加 `version` / `value` / `updated_at` 三列；来自其他SQL trigger的此类UPDATE仍拒绝。
- 每个初采SQLite连接在启用authorizer前安装连接私有TEMP trigger，强制被更新行的key只能是 `collection-host:eid.csrc.gov.cn` 或 `collection-host:www.sge.com.cn`，NEW.key必须等于OLD.key，NEW.version必须恰为OLD.version+1。行/版本失败计入原denied计数并由SQLite中止语句。TEMP trigger不进入持久schema，DDL仍被authorizer拒绝，其他Owner进程/连接不受影响。
- 原产品 `host_admission.acquire/release/defer/_save` 完全未改、未包装、未替换；保持原FIFO、5.1秒next、until最长退避、原version与机会记录。无来源绕行或网络调用。
- 其余scope/typed initial行更新、其他host、key列、额外列、host DELETE、个人/definitions/backup写、DROP保护trigger及其他DDL均拒绝。
- 只改4个已声明/新增文件：`initial_dml.py`、`HOST_ADAPTER.md`、`test_ops_fix1.py`（负例补入真实存在的无关setting行，确保测试的是行拒绝而非零行UPDATE）、`test_ops_fix2.py`（新）。无产品代码/HEAD或其他controller流程变更。

### 真实依赖RED / GREEN

测试使用独立子进程、真实Django、真实SystemSetting表和磁盘SQLite BEGIN IMMEDIATE；调用未经修改的实际 `pam.market.host_admission.acquire/release/defer`，不是只测 `_save` 或market INSERT。两个host都预置version7、已有prior FIFO、next=+10s、until=+20s，验证新ticket排在旧ticket后、release只移除自己、退避前不发放、到时发放后next=+5.1s、后续较短defer不缩短既有+60s退避、最终version14且旧机会/退避保留。全部时钟为本地合成测试输入，未冻结实际计划时间。

cwd：`D:/Asset Manage/pam-gold-otc-20261107/publication`。

```powershell
& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest test_ops_fix2.py -q --tb=short
# 修复前 ops-fix2-red.log: 2 failed in 1.03s，两个真实acquire均DatabaseError:not authorized。
# 修复后 ops-fix2-green1.log: 2 passed in 1.01s。

& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest test_ops_fix2.py test_ops_fix1.py -k 'existing_host or host_exception or host_guard_is or initial_process_dml or initial_process_positive' -q --tb=short
# ops-fix2-green-final.log: 17 passed, 19 deselected in 1.60s。
```

最终17项仅为N1新增15项及直接相关个人DML/trigger拒绝2项：包含上述真实两个host、12个越界负例、每连接TEMP guard/只读连接/主schema不变/Owner连接无TEMP guard，以及原个人写拒绝与trigger不能间接写个人表。旧58、33/3与来源套件未重跑。24个声明Python文件AST检查通过；28个manifest文件size/SHA闭合通过。未声称实际Linux/来源取得已验证。

### 新身份与交接

- `publication/local-controls-manifest.json`：28文件，fix_round=2，SHA256 `a7212e5667fd3f19b9473028af12bc6e651d94ff97023453b46e1d1ef66e8d05`，状态仍LOCAL_PREPARED_NOT_APPROVED_NOT_DEPLOYED。
- `publication/local-controls-manifest-before-fix2.json`：保留fix1 manifest原字节，SHA256 `a787c84bd2cc2cc50536c7c14f15752475cdceb1bd3113c296808502f5928f19`。
- `publication/ops-fix2-file-delta.json`：仅4文件的before/after size/SHA（新增test before=null），SHA256 `c20f8c41fe84d5f530fba71ed4becbe3894ad32235eba5b2a77f58549304069a`。
- `git rev-parse HEAD`仍为 `607bd91d371ff669c4eb1c91a87e77c53845372a`，工作区clean；SDD追加报告未提交。源包/UI/decoder/DDL由Root已准备的607候选继续绑定，需仅用新controls重新冻结审核。

Root需完成N1限定复审、使用新鲜实际baseline/coordination及精确plan/review执行。此前Root的FRESH_BASELINE拒绝没有输出包/实际stage；本轮未放宽任何时间合同。无SSH、HTTP、主机服务/数据库动作、crypto、清理或关机。实际采集、覆盖与wire/TLS、自然估值/下一自然采集/完整备份仍按原独立证据状态处理。

## Ops fix round 3 — 首次实际PREFLIGHT冷导入失败（2026-11-08）

### 实际失败与根因

依据Root提供的 `publication/actual-607bd91-r2/actual-readback-20261108T022934Z.json`：607-r2已实际stage/launch，但prospective scheduler loader在PREFLIGHT失败，错误为 `trial_v2.load_profile → trial_sources.validate_source_decision(old.RUNNING_RELEASE): Exact Owner confirmed-source decision differs.`。state/admission/initial均null，finalizer action NONE；原3core仍active、STOPfalse、schema0035、13defs/12enabled；未暂停、未迁移、未来源HTTP、未消耗initial once。旧stage根/失败unit必须保留，不能重放或覆盖。

按系统化调试先读取实际错误与原native runtime.install顺序，再用真实607候选模块复现，未先跳过校验。`ops-fix3-cold-rootcause.log`显示：gold_binding返回时 `sys.modules` 中**尚没有** pam.config.trial*；它先把candidate/config插入pam.config.__path__，导致原runtime.install随后的首次trial_profile导入来自overlay，而非BASE。实际本地输出：

```text
BEFORE_NATIVE_IMPORT {}
profile_file = .../publication/source-607bd91-r2/release/config/trial_profile.py
RUNNING_RELEASE = .../publication
expected_base = D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028
```

因此准确根因是**提前改变包搜索路径，破坏原BASE-before-overlay导入顺序**，不是gold_scope已经缓存了trial_profile，也不是trial_sources字节/来源决定常量变化。该首个诊断的末尾因测试SQLite句柄未显式close，出现Windows临时目录自动清理PermissionError；保留原日志，不把它当GREEN。本轮正式测试显式close并使用pytest保留的独立临时目录。

### 最小修复

- `native_common_extra.txt` 新增 `prepare_base_profile(runtime)`；`gold_binding`在任何config/market/jobs overlay路径插入之前调用它。先从BASE/backend真实导入trial_profile，要求模块__file__精确等于BASE/backend/pam/config/trial_profile.py且RUNNING_RELEASE==BASE；使用原 `validate_code_seal(BASE, 原rc-manifest字节, version=2)`；再核对trial_v2真实文件来自同一BASE且其old引用就是同一个trial_profile模块。
- 然后才执行原gold资源/absent-only prospective或actual scope绑定与原runtime.install。原install自身的verify、RC、来源决定、authority及其余校验均保留；没有改RUNNING_RELEASE/常量、替换原validator、清sys.modules或忽略异常。
- 独立intraday原先同样调用gold_binding，自动使用同一个前置顺序；在calendar policy读取与原intraday prefix前已正确缓存BASE模块，保持risk冷导入条件。
- 通过原本地AST提取器重新生成 `native_common.py`，未导入/执行旧controller。`test_controls.py`的既有scope-only单元fixture显式隔离新base-seal步骤；真实冷模块/RC/来源决定校验由新增 `test_ops_fix3.py` 执行。
- 仅5文件变化：HOST_ADAPTER.md、native_common.py、native_common_extra.txt、test_controls.py、test_ops_fix3.py（新）。产品源码、O1/O2/N1实现、预算、原S/E、host/PDF/day锁和机会记录未改。

### 目标RED / GREEN与证明限度

新增测试复制真实产品BASE模块到隔离本地树，使用原RC validator校验完整fixture文件清单；来源决定文件使用Git607原始blob，调用原 `validate_source_decision`，未修改SHA/size常量。该fixture seal是测试身份，不冒称Linux实际RC；Windows私有UID读取适配仅在测试内替换为本地Path.read_bytes。

1. 修复前4个RED：scheduler/intraday_reference × prospective/actual，全部发现trial_profile路径和RUNNING_RELEASE错误；不是缺失模块/假模型失败。
2. 修复后相同4个用例GREEN，原RC与来源决定校验通过，intraday校验risk仍未提前导入。
3. 增加7个实际 `role_preflight.execute` dispatch用例，覆盖web、scheduler、storage_guard、monitor、backup_supervisor、backup_worker、intraday_reference：均走真实gold_binding/base步骤，到native-install或intraday-prefix边界后以本地sentinel停下。这证明各入口的前置顺序，**不等于完成七个完整Linux native graph**，Root仍须实际重验。
4. foreign已缓存trial_profile与损坏RC分别被拒绝；没有清除/替换污染模块来掩盖问题。原scope absent-only检查直接相关1项保留通过。

cwd：`D:/Asset Manage/pam-gold-otc-20261107/publication`。

```powershell
& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest test_ops_fix3.py -q --tb=short
# ops-fix3-red.log: 4 failed in 3.35s

& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 build_native_tools.py
& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest test_ops_fix3.py -q --tb=short
# ops-fix3-green1.log: 4 passed in 4.41s

& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest test_ops_fix3.py test_controls.py::test_prospective_gold_binding_proves_absence_and_only_patches_new_scope -q --tb=short
# ops-fix3-green-final.log: 14 passed in 8.22s
```

未重跑58/33/17或来源测试套件。25个声明Python文件AST通过；29个manifest文件size/SHA闭合通过。本agent无SSH、HTTP、实际主机动作、crypto或关机；未修改或清理旧stage/失败unit/原始失败证据。

### 新manifest与Root交接

- `local-controls-manifest.json`：29文件，fix_round=3，SHA256 `4bc2c0703b41d18b41a75ea6b912b32037a48a633a81bdbf8218ec05407e21c7`，状态仍LOCAL_PREPARED_NOT_APPROVED_NOT_DEPLOYED。
- `local-controls-manifest-before-fix3.json`保留fix2原manifest字节，SHA256 `a7212e5667fd3f19b9473028af12bc6e651d94ff97023453b46e1d1ef66e8d05`。
- `ops-fix3-file-delta.json`列上述5文件before/after size/SHA，SHA256 `b6e03ece67768a6d913281c344f20bcde3ae999f3677a9672c4c9578ea8add62`。
- 当前HEAD是Root仅文档提交的 `2e5bc3c6fbe19c05fa0aeea12d9eb9764f5f9707`；本agent未提交追加报告/改HEAD。测试使用此前607候选真实产品模块，Root确认两HEAD产品树一致；最终新source/plan/controls须按新身份重新独审、create-only创建新根。

待Root执行：限定冷导入修复复审；冻结新鲜baseline/authority/coordination/计划并精确审核；使用全新source身份和新根stage/launch，实际验证完整七角色后才能继续schema0036/三定义/typed初采。旧607这次失败不消耗初采once，但其控制保留记录不可重放。实际初采/wire/TLS与自然估值/下一自然采集/完整备份仍须独立证据，不由本地14项测试推定PASS。
