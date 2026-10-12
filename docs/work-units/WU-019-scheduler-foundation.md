# WU-019 candidate evidence

Starting main / parent: `c5860df5aa049a77caa78900fd84eecda58eef81`。
Branch: `wu-019-scheduler-foundation`。此文件是实现审计记录，不是 Framework 授权对象，不修改冻结产品/架构/实施权威。

实现范围为独立内存触发、主机锁+DB CAS fencing、持久 slot/attempt、有限恢复/补做、heartbeat、版本绑定 checkpoint、已提交批次实际计数、明确维护事件与私有 health/log 基础。没有业务 handler 默认注册、公开 listener、collector、retention eligibility、真实 GC、Redis/Celery、通知或真实数据库 migration。

目标测试使用实际隔离磁盘 SQLite，每个 scheduler fixture 运行既有全部 migration，未删除/修改既有 immutable guards。子进程 fixture 单独放在 tests，不能当 live collector 证据。

## 测试与运行证据

- 初始 RED：`python -m pytest tests/integration/test_scheduler_lifecycle.py::test_scheduler_foundation_exists -q`，断言 `WU-019 scheduler foundation is absent`，1 failed，保留 `.venv/wu019-red.log`。
- 首轮基础 19 测试：19 passed / 58.15s，`.venv/wu019-green1.log`。该轮 Python 3.13.7 只作局部开发证据。
- 真实进程强杀/重启与新增 DB guard：2 passed / 9.59s，`.venv/wu019-guards-process.log`。worker 的已提交批次在 kill 后保留，实际 4 秒 lease TTL 后另一个 worker 恢复 attempt 2，原 attempt 为 FAILED/INTERRUPTED，batch one 不重放，累计 accepted 精确为 2。
- 最终目标命令：`backend/.venv-current/Scripts/python.exe -m pytest tests/integration/test_scheduler_lifecycle.py -q`，27 passed / 67.71s，`.venv/wu019-green4.log`。Python 3.13.16，自身 worktree runtime，两个 requirements 均 `--require-hashes` 安装，`pip check` 无损坏依赖。
- `manage.py check`：0 issues；`manage.py makemigrations --check --dry-run`：No changes detected，使用本 worktree `.venv/wu019-check.scratch.sqlite3` 隔离路径。
- 首轮完整 backend `python -m pytest -q` 使用上述 3.13.16 runtime，输出 `.venv/wu019-full.log`，完成 exit code 写 `.venv/wu019-full.exit`。已发现既有 schema 精确集合缺少新 jobs 表，单独复现 1 failed / 3.90s，日志 `.venv/wu019-full-failure-probe.log`。仅给该集合追加 8 张新表，保留 set equality、原表全集、DELETE journal 和 FK 断言；修复后单例 1 passed / 3.23s，`.venv/wu019-schema-green.log`。本轮首次完整运行已加载旧断言，不能作为最终 PASS。
- 修复后的完整 backend 再运行输出 `.venv/wu019-full-final.log`，完成 exit code 写 `.venv/wu019-full-final.exit`。尚未读取最终结果前不声明 full PASS。

双进程用例分别验证 OS 锁拒绝和同一 DB live lease 拒绝。expired/replaced token 不能提交任何 publication side effect、batch 或成功状态。真实锁争用与 `max_page_count` 磁盘满均拒绝发布并暴露 DB_LOCKED/DISK_FULL，原 run 未误报成功。计数来自 mutation 的真实 DB 影响结果，与 batch/checkpoint 同事务提交；异常未提交 batch 无计数，已提交 batch 在 retry 不重计。

真实 fixture 日志包含 job_started/job_finished、run/job/attempt IDs，无余额/密码/session/exception 文本；日志 allowlist 测试显式输入秘密与 raw error 字符串，确认输出不包含这些值。维护记录仅显式调用建立；无记录为 unknown。公开 `/alive/` 仍只返回 alive。

## 诊断与修复记录

1. DB guard RED：历史/lease/config 尚可直接改写，新增 SQL 守卫。migration 初稿错误使用 `pam_jobs_*` 表名，隔离建库失败；核对 `JobRun._meta.db_table == jobs_jobrun` 后只修正表名，guards/process 目标通过。该根因一次修复，无第三次修复失败。
2. 正常 tick 错用启动 SKIP policy：新 RED 证明不能执行当前 slot；把 startup reconcile 与 live tick 区分后目标通过。一次修复。
3. 必需 policy/protection binding 可被显式空映射省略：新 RED 证明未拒绝；校验 definition 必需 binding 子集后目标通过。一次修复。
4. 新 slot 挤过 interrupted checkpoint：新 RED 对到期新 slot 证明错误优先级；优先恢复已有 checkpoint/INTERRUPTED run、过滤未来 slot 后目标通过。一次修复。
5. 既有全 schema 集合未接入 8 张 WU-019 表：追加明确表名后保持同样精确断言，单例通过。一次修复。

没有必须由用户决定的新增参数或 scope 冲突。WU-020 须在自己的 review 中提供各类版本/数据 generation/GC 资格与文件 intent 协调，不能把本 foundation 的 fixture PASS 解释成真实来源或 GC PASS。完整 source/release/deployment Gates 未运行，服务器未授权。
