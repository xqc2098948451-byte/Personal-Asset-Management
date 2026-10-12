# WU-019 candidate evidence

Starting main / parent: `c5860df5aa049a77caa78900fd84eecda58eef81`。
Branch: `wu-019-scheduler-foundation`。此文件是实现审计记录，不是 Framework 授权对象，不修改冻结产品/架构/实施权威。

实现范围为独立内存触发、主机锁+DB CAS fencing、持久 slot/attempt、有限恢复/补做、heartbeat、版本绑定 checkpoint、已提交批次实际计数、明确维护事件与私有 health/log 基础。没有业务 handler 默认注册、公开 listener、collector、retention eligibility、真实 GC、Redis/Celery、通知或真实数据库 migration。

目标测试使用实际隔离磁盘 SQLite，每个 scheduler fixture 运行既有全部 migration，未删除/修改既有 immutable guards。子进程 fixture 单独放在 tests，不能当 live collector 证据。

## 测试与运行证据

- 初始 RED：`python -m pytest tests/integration/test_scheduler_lifecycle.py::test_scheduler_foundation_exists -q`，断言 `WU-019 scheduler foundation is absent`，1 failed，保留 `.venv/wu019-red.log`。
- 首轮基础 19 测试：19 passed / 58.15s，`.venv/wu019-green1.log`。该轮 Python 3.13.7 只作局部开发证据。
- 真实进程强杀/重启与新增 DB guard：2 passed / 9.59s，`.venv/wu019-guards-process.log`。worker 的已提交批次在 kill 后保留，实际 4 秒 lease TTL 后另一个 worker 恢复 attempt 2，原 attempt 为 FAILED/INTERRUPTED，batch one 不重放，累计 accepted 精确为 2。
- 首轮基础目标命令：`backend/.venv-current/Scripts/python.exe -m pytest tests/integration/test_scheduler_lifecycle.py -q`，27 passed / 67.71s，`.venv/wu019-green4.log`。Python 3.13.16，自身 worktree runtime，两个 requirements 均 `--require-hashes` 安装，`pip check` 无损坏依赖。
- `manage.py check`：0 issues；`manage.py makemigrations --check --dry-run`：No changes detected，使用本 worktree `.venv/wu019-check.scratch.sqlite3` 隔离路径。
- 首轮完整 backend `python -m pytest -q` 使用上述 3.13.16 runtime，输出 `.venv/wu019-full.log`，完成 exit code 写 `.venv/wu019-full.exit`。已发现既有 schema 精确集合缺少新 jobs 表，单独复现 1 failed / 3.90s，日志 `.venv/wu019-full-failure-probe.log`。仅给该集合追加 8 张新表，保留 set equality、原表全集、DELETE journal 和 FK 断言；修复后单例 1 passed / 3.23s，`.venv/wu019-schema-green.log`。本轮首次完整运行已加载旧断言，不能作为最终 PASS。
- 第一份完整运行与 `1800f6a` 待修版完整运行均按母任务要求定向停止本 WU 进程树，exit -1，保留 `.venv/wu019-full.log`、`.venv/wu019-full-final.log`、对应 stopped.json 和 exit 文件，仅作诊断，不能作为最终 PASS。未停止其他 WU/reviewer 的进程。
- 独立 review 两项修复后目标命令同上：35 passed / 102.82s，`.venv/wu019-review-target-green.log`。schema 与三个真实 Windows 开发入口：4 passed / 6.52s，`.venv/wu019-review-schema-runtime-green.log`；check/migration-check 再次通过。
- `ff073fa` 完整 backend 运行因独立复审新增额外绑定恢复 finding，按母任务要求仅定向停止 session 72023 的进程树，exit -1。精确核验 root pwsh PID 25716 的日志命令与创建时间，只停止子进程 27288/27240，随后三者均已结束；保留 `.venv/wu019-full-reviewed.log`、`.exit`、`.stopped.json`（18% 后停止，无 F），仅作诊断，不能作为最终 PASS。新 full 须待修复候选独立复审封口后启动。
- F1 额外绑定 RED：新两例 1 failed / 1 passed，5.67s，`.venv/wu019-extra-binding-red.log`；额外绑定有效时未调用 handler，变更时保持 failclosed。最小修复后 2 passed / 5.67s，`.venv/wu019-extra-binding-green.log`。独立脚本修复前连续 3 tick 仍 FAILED/IO_ERROR、policy:1、cursor1、attempt1、queue1/batch1/accepted1；修复后原 run SUCCEEDED/attempt2，随后 fresh slot SUCCEEDED，queue0/batch1/accepted1，原 attempt IO_ERROR 不变。完整输出 `.venv/wu019-extra-binding-review-repro-red.log` 与 `...-green.log`。
- F1 第 2 轮修复后全部 scheduler 目标：37 passed / 137.97s，exit 0，`.venv/wu019-extra-binding-target-green.log`；命令为自身 3.13.16 runtime 执行 `python -m pytest tests/integration/test_scheduler_lifecycle.py -q`。保留全部既有 fencing/双进程/断电恢复/磁盘满/lock/misfire/版本/真实计数断言。候选独立复审和完整 backend 尚未结束。

双进程用例分别验证 OS 锁拒绝和同一 DB live lease 拒绝。expired/replaced token 不能提交任何 publication side effect、batch 或成功状态。真实锁争用与 `max_page_count` 磁盘满均拒绝发布并暴露 DB_LOCKED/DISK_FULL，原 run 未误报成功。计数来自 mutation 的真实 DB 影响结果，与 batch/checkpoint 同事务提交；异常未提交 batch 无计数，已提交 batch 在 retry 不重计。

真实 fixture 日志包含 job_started/job_finished、run/job/attempt IDs，无余额/密码/session/exception 文本；日志 allowlist 测试显式输入秘密与 raw error 字符串，确认输出不包含这些值。维护记录仅显式调用建立；无记录为 unknown。公开 `/alive/` 仍只返回 alive。

## 诊断与修复记录

1. DB guard RED：历史/lease/config 尚可直接改写，新增 SQL 守卫。migration 初稿错误使用 `pam_jobs_*` 表名，隔离建库失败；核对 `JobRun._meta.db_table == jobs_jobrun` 后只修正表名，guards/process 目标通过。该根因一次修复，无第三次修复失败。
2. 正常 tick 错用启动 SKIP policy：新 RED 证明不能执行当前 slot；把 startup reconcile 与 live tick 区分后目标通过。一次修复。
3. 必需 policy/protection binding 可被显式空映射省略：新 RED 证明未拒绝；校验 definition 必需 binding 子集后目标通过。一次修复。
4. 新 slot 挤过 interrupted checkpoint：新 RED 对到期新 slot 证明错误优先级；优先恢复已有 checkpoint/INTERRUPTED run、过滤未来 slot 后目标通过。一次修复。
5. 既有全 schema 集合未接入 8 张 WU-019 表：追加明确表名后保持同样精确断言，单例通过。一次修复。
6. 独立 review F1：旧 FAILED/checkpoint 在 policy/config 更新后长期优先并导致 startup VersionChanged 退出。reviewer 原隔离 SQLite 脚本和 3 个 policy/config/不可用旧版本用例先 RED；保留原 binding/checkpoint/批次/attempt，run 明确 VERSION_CHANGED，不再进入自动候选，新版本独立 slot 可执行。一次修复，3 passed / 9.55s；原复现修复后新 v2 SUCCEEDED，旧 v1 FAILED/checkpoint 保留。证据 `.venv/wu019-review-repro-red.log`、`wu019-review-repro-green.log`、`wu019-version-review-green.log`。
7. 独立 review F2：已有 20 分钟前的 QUEUED 绕过 SKIP/grace。SKIP/LATEST 两例先 RED；第一轮 pending 整理使直接案例通过，并确认实际提交空 cursor 不误 skip（3 passed / 7.10s）。随后新增超过 100 条旧记录和选择后真实延迟 2.1 秒的 RED 暴露同一轮有界整理覆盖之外的路径；第二轮修复在查询和 start 短事务补时限检查，35 个目标全部通过。该根因共两轮修复，无第三次修复失败。证据 `.venv/wu019-review-red.log`、`wu019-grace-review-green.log`、`wu019-grace-bounded-red.log`、`wu019-grace-delay-red.log`、`wu019-review-target-green.log`。未弱化任何既有断言。
8. F1 首轮修复后的独立复审失败 1 次：合法额外 binding 未列入 definition，`reconcile_pending` 认可其有效，但 `_execute_pending` 未给 `begin_run` 传原持久 binding，误用 definition 空绑定，旧 checkpoint 每 tick 被拒并优先阻塞 fresh slot。第 2 轮修复只增加 `versions=run.version_bindings`，原 definition 必需子集与当前 SystemSetting 版本检查不变，不重绑定 checkpoint；先 RED 后 GREEN 同时覆盖有效额外绑定恢复、旧额外版本变更拒绝、批次重复不重计、原 attempt 失败证据不变、新 slot 继续执行。当前 F1 为第 2 轮修复，修复后失败累计 1 次，未达到第三次修复失败停止线；独立复审与 full 尚未完成，不声明最终通过。

没有必须由用户决定的新增参数或 scope 冲突。WU-020 须在自己的 review 中提供各类版本/数据 generation/GC 资格与文件 intent 协调，不能把本 foundation 的 fixture PASS 解释成真实来源或 GC PASS。完整 source/release/deployment Gates 未运行，服务器未授权。
