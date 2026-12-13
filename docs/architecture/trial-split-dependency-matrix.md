# trial / split 依赖矩阵与历史盘点

P2-A / P2-C 工作树核查，起点为 `fea3e2b3a04fb025d115994e9b4e2a08e92f094f`。按 Python AST 检查模块级及函数内静态导入，复核下表入口的调用条件。路径相对 `backend/pam/`，`ops/` 相对仓库根。表中区分代码可达性与实际启用状态，本次未检查主机。

|入口或调用方|直接依赖或明确标出的间接路径|用途与保留边界|
|---|---|---|
|API `api/formal_evidence.py`、`api/runtime_observation.py`、`api/display_snapshots.py`|均依赖 `config/trial_profile.py`，分别使用 strict_json、private_bytes 与 strict_json、private_bytes|正式回执和展示共用的读取约束。保留大小、权限、严格 JSON 和快照绑定检查。|
|`api/system_health.py`|trial_profile 的 load_trial_profile、private_bytes 和 trial_sources 的 is_all_confirmed、validate_source_database|按配置选择来源及观察绑定。正式路径另有 formal_collection_scope。保留试运行配置分支，页面读取不执行探针。|
|`config/postgresql_production.py`、`config/storage_guard.py`|trial_profile 的根目录与校验工具，后者还用 trial_resource_policy 和 trial_lifecycle.atomic_private_json|生产数据库配置及容量保护共享依赖。不能整体移除 trial 配置包。|
|`config/postgresql_preflight.py`、`config/lifetime.py`|trial_profile、trial_sources、jobs.trial_runtime 或 trial_lifecycle|预检和生命周期按选定配置触发。保留来源绑定及过期拒绝逻辑。|
|`jobs/formal_inputs.py`、`jobs/formal_collection_scope.py`|managed_input_config 调用 trial_runtime 的 EXECUTION_PROMPT_POLICY、_configured_freshness，采集配置用 trial_profile.strict_json|正式输入及采集的直接依赖。announcement_split 是业务排期字段，与备份拆包无关。|
|`jobs/collection_worker.py`、collection_tasks、collection_entry、calculation_closure、fund_product_summary|trial_runtime 的作用域、进度或任务定义校验，scheduler 另引用 trial_sources.SOURCE_JOB_KEYS|共享执行路径，部分调用受运行配置限制。保留任务边界。|
|`jobs/management/commands/run_scheduler.py`、prepare_trial_jobs、weekly_fund_schedule|显式 trial_profile 分支加载 TrialSchedulerRuntime 和 build_trial_handlers，准备及周频工具也引用 trial_runtime|试运行兼容入口。托管账户分支选择 FormalSchedulerRuntime。不能从分支独立推断 trial_runtime 可删除。|
|`backup/managed_private.py`、managed_shared|私有包用 trial_profile.strict_json、split_contract、split_encryption，后者间接导入 split_restore 和 split_market。共享包用 split_contract、split_market_contract、split_all_sources_contract|托管备份格式和恢复依赖。保留导入顺序、密文和字段校验。|
|`backup/postgresql_split.py`、retirement、trial_v2|均使用 split_restore.bounded_restore_databases，postgresql_split 还用 _bootstrap。trial_v2 通过 split_market、split_encryption 创建和验证分包|分包恢复、迁移兼容和试运行演练。保留授权、空间上限、不可变守卫与重放契约。|
|`backup/calculation_closure.py`、bond_lots、dca_purchase、fund_checks、`market/formal_calendar_seed.py`|split_contract，日历种子还用 split_market_contract 与 trial_profile.strict_json|语义回放与正式种子数据复用。不能按文件名前缀清理。|
|`ops/server/formal/backup_daily.py`|backup_postgres 与 ops.server.formal_native_backup，原生 pg_dump / pg_restore|正式日备独立入口。其回执由 api/formal_backup_health 通过 formal_evidence 间接使用 trial_profile。分包演练成功不能替代正式回执。|
|`ops/server/backup_proof_runtime.py`、eid_public_runtime、source05_navigation_runtime|前者引用 backup.trial_v2、split_market、trial_profile、trial_lifecycle，后两者依赖 trial_profile 与 trial_runtime|历史证明和受控采集工具，保留兼容性，不代表当前正式调度已启用。|
|`ops/tests/frozen_capture_compat/reader.py`、`backend/tests/integration/test_split_backup.py`|split_export、split_restore 等回放入口|测试消费者。不能据此把被测模块归为测试专用。|

复核可在仓库根执行 `rg -n 'trial_|split_|from .* import trial' backend/pam/{api,backup,config,jobs} ops -g '*.py'`（Bash）。同时检查相对导入、函数内分支和二级调用。债券试算 bond_trial 属于业务功能，不在试运行模块范围内。

本轮仅将备份业务日和试运行报告中重复的北京时间日期格式化提取到 `config/trial_lifecycle.shanghai_day_iso`，沿用原固定 UTC+8。备份入口仍拒绝无时区时间，报告仍取 UTC 当前时刻。未移动文件读取、摘要、恢复或授权逻辑。

## 历史归档只读盘点

在已配置的后端环境执行 `python manage.py inspect_history_archive --dry-run --days 365`。省略 dry-run 同样只读，无执行归档、删除或写入选项。阈值范围为 1 至 36500 天，仅用于容量规划。

- 命令对默认数据库全库聚合，覆盖 InputCapture、ValuationRun、CalculatedMetric、MonthlySnapshot 和 HistoricalReport。按各表 age_field 计龄，指标沿用所属估值运行的创建时间。输出不含账户、金额、正文、回执摘要或路径。
- rows 为总行数，older_rows 严格早于 UTC 截止时刻，added_30d 为最近 30 天闭区间的新增行数。PostgreSQL 的 total_bytes 含索引和 TOAST，SQLite 返回 null。多表逐项采样，允许并发写入引起差异。建议低峰运行，健康页与 ETag 路径不执行这些查询。
- 仅正式环境读取已有正式回执，复用 origin、数据库、密文及时间绑定校验。daily、restore、independent 分列 verified_age_seconds。过期成功保留 OVERDUE 或 PREVIOUS_VERIFIED，缺证、失败、无效均返回空年龄。初始切换凭证不替代日备。当前回执未提供更早成功记录时不推算。
- 验证入口为 `backend/tests/api/test_history_archive.py` 和 `test_formal_backup_health.py`。PostgreSQL 大小查询采用模拟游标验证，实际容量及恢复状态须另行现场核查。
