# PostgreSQL 本机迁移演练

## 服务器隔离部署与日志

同一台 Ubuntu 服务器已部署校验过的 PostgreSQL 16.15 用户态运行包及候选后端。在原试运行 cgroup 下启动临时隔离实例，数据库只监听本机回环，演练使用合成数据。原站点、调度和备份仍指向 SQLite。对原库只读核对了迁移历史、135 张应用及迁移表和 684 条保护触发器的定义，均与合成迁移输入一致。详见[服务器演练回执](../evidence/postgresql-server-rehearsal-20261113.json)。

按 `operation_id` 可串起启动、自检、导出、加密、恢复和回退各阶段。采集还可按 `run_id` 查。写入日志区分数据库连接、等待写锁、事务执行、提交和整段耗时。失败记录包含 SQLSTATE 和分类，采集诊断查询也可返回 SQLSTATE。子进程错误仅记录退出码或超时类别。成功写入只记录超过 250 毫秒的慢阶段，避免为每次正常写入制造日志。日志在写事务结束后发出。

服务器隔离日志为 `/home/pamtest/pam-wu040/data/postgresql-16.15-rehearsal/proof-final/run.jsonl`。采集 worker 运行时按 `journalctl --user -t pam-postgresql` 查补充记录，按采集诊断既有查询入口查轮次及项目。隔离数据库禁用 SQL 语句和参数日志。原站试切仍需让 Web、独立采集、监控及日常分包备份共同绑定 PostgreSQL，再验证当前真实业务库和实际主机回退。

## 本机业务、保护与恢复复验

2026-11-13 北京时间，继续在 Windows 回环实例验证，使用合成账户、合成行情响应与临时恢复身份。记录见[本机业务和恢复回执](../evidence/postgresql-runtime-rehearsal-20261113.json)。

- 从只读 SQLite 合成库迁入 134 张业务表、829 行并校验迁移历史。PostgreSQL 安装并回读了 684 条来源保护规则和 235 条配套触发器。编译时核对 324 个条件表达式，保留同类行级触发器执行顺序。验证了直接改删、无授权市场状态变更、来源冷却竞争、停用触发器和替换保护函数均会被拒绝或检测。
- 持仓经授权接口预览和提交，重复提交返回原确认记录，审计和数据代次只推进一次。过期估值拒绝发布，新估值发布并由总览读回，重复发布返回原结果。系统健康 GET 通过。
- 实际调度器调用项目基金净值适配器，用本机固定 HTML 响应测试解析、原文存储、观测和作业回执。一个计划槽产生一次请求、一个入库批次及一个净值观测。重复检查同槽无额外请求，竞争调度器和已释放租约均被拒绝。同一采集来源的在途机会阻止再次预占。外部行情源与 Linux 独立采集监督器待服务器环境验证。
- 使用 age 加密数据库和引用原文，恢复到独立空库。核对 136 张表、1,020 行、919 个触发器、9 个序列、2,104 条数据库对象权限与所有者记录及 2 份原文。核验完成后，为恢复库明确授予连接和只读权限。用应用角色启动自检并读回持仓、估值及采集证据，写入和调度启动均被拒绝。
- SQLite 冻结副本通过完整性、外键和业务只读检查。放行前 PostgreSQL 业务角色实际登录被拒绝，冻结副本具备回退资格。持久写入放行记录与连接授权在同一事务提交。PostgreSQL 已有新写入后检查拒绝回切旧 SQLite，保全新写入的恢复路径已在独立 PostgreSQL 目标验证。
- 保留原有跨行写入串行语义。普通多查询读取使用一致只读快照。PostgreSQL UUID、布尔和日期使用原生类型，JSONB 按对象语义比较，审计和策略中的规范文本仍按各自文本规则校验。本轮未评估主机并发吞吐提升。

服务器只读复核显示 Web、Caddy 和调度服务为 active，2 核、约 3.64 GiB 内存、约 22.8 GiB 可用磁盘。系统路径下无 PostgreSQL 16 服务二进制，PATH 无 psql，现有 SSH 用户无非交互 sudo。服务器未切换。需要让 Web、独立采集与运维工具共同使用同一数据库身份，并验证独立监控、现有个人与行情分包备份、运行限额和实际切换回退。见[实施计划](../superpowers/plans/2026-11-13-postgresql-migration.md#服务器切换前的集成验证)。

本机复跑可用 `rehearse_postgresql.py --runtime` 向新空库装载并核对保护规则。用 `ops/local/postgresql_backup.py` 的 `rollback-point`、`rollback-check` 和 `admit-writes` 建立冻结点并放行写入，这三个命令使用同一个 `--runtime-role`。运行 `python -m tests.postgresql_rehearsal <正文目录>` 验证业务写入，再创建加密备份并恢复。恢复库在显式配置只读角色并关闭调度后，运行 `python -m tests.postgresql_rehearsal <恢复正文目录> --restored-readback`。密钥由本机私有环境注入。

## 第一轮数据演练记录

2026-11-13，基线 `a1a0269`。在已有独立工作区建立 `feature/postgresql-migration-20261113`。Windows 上使用 PostgreSQL 16.15 和 psycopg 3.3.9，测试实例只监听本机回环 55432。SQLite 输入由项目资产接口测试生成，另加入三个合成展示记录和一个已删除的自增组测试。真实试运行主机与数据库未接触。[脱敏回执](../evidence/postgresql-rehearsal-20261113.json)

## 实际结果

- 原生 `manage.py migrate` 在 `core.0001_initial` 执行 SQLite 触发器时退出 1，PostgreSQL 报 `syntax error at or near "typeof"`。直接启用 PostgreSQL 的现有短写入入口拒绝执行。
- 演练工具用最终迁移模型生成空目标库，迁入 134 表、829 行，其中 39 表有数据。校验完整性、外键、全部模型字段和 8 个序列。保留 SQL NULL 与 JSON null 的区别、测试用高精度 JSON 数和已删除记录的序列高水位。重复 JSON 键、非法布尔和缺祖先迁移各自被拒绝，失败后目标仍为空且可用正确输入重试。
- 将 684 条 SQLite 触发器中的 198 条无条件、报错为 `IMMUTABLE_RECORD` 的行级 UPDATE/DELETE 规则转为 PostgreSQL。独立恢复库直接执行四条持仓和估值改删语句均被拒绝。另一个隔离库中的触发函数篡改被只读复核发现。
- 同时迁移 `jobs.0002` 的 13 条作业保护。独立恢复库通过 5 项合法状态/版本推进和 8 项非法操作拒绝验证。版本或租约代次为有符号 64 位上限时，游标推进和心跳更新也通过。探针回滚后逐表复核仍一致。作业 JSON 采用 PostgreSQL 的结构化相等，键顺序和等值数字表示会归一化，仍须验证应用的版本语义。尚未运行 PostgreSQL 应用调度。
- 自定义格式 `pg_dump` 归档恢复至独立空库，829 行再次逐字段核对。目录核对包含 1,116 个字段、581 条声明式约束、468 个索引、8 个序列和上述触发器。CHECK 的原生重打印可能重新排列等价类型转换，此处核对其名称、类型和启用状态，其他声明式约束核对定义。
- 同一合成持仓及估值场景中，总览、股票、黄金、债券、现金等九个授权 GET 返回内容一致，忽略每次生成的请求 ID。读取使用 Django 测试客户端和合成认证会话。
- 两条 PostgreSQL 连接在 `core_displayepoch` 写入不同行，第一事务未提交时第二事务独立提交。同一行冲突触发 `55P03`，释放后成功。对真实模型对应的 `core_systemstate` 再测，普通查询允许另一连接推进代次，`SELECT FOR UPDATE` 阻止并发推进。这验证数据库行级并发与锁边界，业务写入和调度仍待验证。
- SQLite 业务接口、估值发布和核心持久化定向回归首轮 87 项通过。唯一失败在未修改的基线也复现，旧测试精确表清单漏了 `core.0003` 新增的两个展示表。补齐清单后原失败用例单独通过，未重复运行其他 87 项。

### 第一轮结束时的待办

其余 473 条 SQLite 触发器需要逐项确定 PostgreSQL 等价约束、权限或事务边界。重点为带条件的历史审计、账户修订链、市场证据准入及保留、版本和来源预算。应用的 `BEGIN IMMEDIATE` 当前保护先查后写及跨多表读取，切换前需验证行锁、并发代次和采集租约，避免将旧锁竞争变成重复提交或过期数据覆盖。

运维自检、采集故障分类、存储保护和个人/行情分包备份仍基于 SQLite 文件。此次仅验证 PostgreSQL 原生归档，不代表应用加密备份和恢复已接通。服务器试切仍按[实施计划](../superpowers/plans/2026-11-13-postgresql-migration.md)验证业务写入、备份恢复、账户和任务元数据及回退。

## 复跑入口

从仓库根目录运行 `python ops/local/rehearse_postgresql.py <合成输入.scratch.sqlite3> <pam_rehearsal_空目标库>`。环境应使用项目 Python 和 psycopg，并通过现有本机私有凭据注入 `PGPASSWORD`。输入由 `backend/tests/api/test_asset_contracts.py::test_overview_exports_finding_summary_without_internal_manifests` 的合成测试库取得，演练生成 PostgreSQL 表结构与脱敏盘点。备份恢复到另一座本机空库后，同一命令加 `--verify-only` 对照数据、序列和已迁移触发器。恢复约束和索引另以 PostgreSQL 目录查询核对。
