# PostgreSQL 本机迁移演练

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

## 发布前仍待完成

其余 473 条 SQLite 触发器需要逐项确定 PostgreSQL 等价约束、权限或事务边界。重点为带条件的历史审计、账户修订链、市场证据准入及保留、版本和来源预算。应用的 `BEGIN IMMEDIATE` 当前保护先查后写及跨多表读取，切换前需验证行锁、并发代次和采集租约，避免将旧锁竞争变成重复提交或过期数据覆盖。

运维自检、采集故障分类、存储保护和个人/行情分包备份仍基于 SQLite 文件。此次仅验证 PostgreSQL 原生归档，不代表应用加密备份和恢复已接通。服务器试切仍按[实施计划](../superpowers/plans/2026-11-13-postgresql-migration.md)验证业务写入、备份恢复、账户和任务元数据及回退。

## 复跑入口

从仓库根目录运行 `python ops/local/rehearse_postgresql.py <合成输入.scratch.sqlite3> <pam_rehearsal_空目标库>`。环境应使用项目 Python 和 psycopg，并通过现有本机私有凭据注入 `PGPASSWORD`。输入由 `backend/tests/api/test_asset_contracts.py::test_overview_exports_finding_summary_without_internal_manifests` 的合成测试库取得，演练生成 PostgreSQL 表结构与脱敏盘点。备份恢复到另一座本机空库后，同一命令加 `--verify-only` 对照数据、序列和已迁移触发器。恢复约束和索引另以 PostgreSQL 目录查询核对。
