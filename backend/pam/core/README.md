# WU-003 持久化公共协议

本模块只创建 `core_systemstate`、`core_coreaudit`。实际业务表、来源/证据表、确认及历史
更正表归后续 WU。没有新增 API、采集、计算、调度或前端。

## 单一数据库与迁移

`PAM_DB_PATH` 是 canonical 环境变量及 Django setting；`PAM_AUTH_DB_PATH` 只作为兼容输入。
同时指定不同路径时启动配置失败。默认继续使用 `ops/local/.artifacts/auth.sqlite3`，
保留现有认证数据，不隐式移动、复制或迁移。只有 `default` 一个数据库 alias。
路径是本机操作员配置，不来自 API；数据目录在静态 Web 根以外。

SQLite 本地磁盘、rollback journal `DELETE`、每连接 `foreign_keys=ON`、初始
`busy_timeout=5000` ms、Django `transaction_mode=IMMEDIATE`，每连接
`recursive_triggers=ON`，确保 UNIQUE 冲突下 REPLACE 的隐式删除也受保护。迁移显式执行
`manage.py migrate --noinput`；应用导入/启动不创建目录、不迁移、不补建 generation。

`core/0001_initial.py` 新建两张表，初始化 UUID 单例系统状态、generation=0、schema=1，
安装整数类型和审计保护 trigger。缺失单例被视为错误，不能静默重置 generation。
已有事实的数据库不能随意 reverse/drop；迁移恢复需另行受控评审。

## 值和时间

`DecimalValue` 接受 Decimal、整数或严格十进制字符串，拒绝 float、bool、非有限值。
`ValueUnit.currency(code, minor_unit_scale=...)` 明确币种及其 minor-unit scale；例如
CNY 使用 2，零小数/三小数币种须由所属 schema 明确指定。本模块不选择股票、债券、
基金份额/NAV 的具体 scale。`ValueUnit(kind, scale)` 支持 schema 指定 0..18；率用
`ValueUnit.fraction(scale)`，内部单位为 fraction，不接受 percent。

`to_scaled()` 精确转 signed int64（-2^63..2^63-1），`ScaledInteger.to_decimal()` 精确还原。
换算通过 Decimal 的 coefficient/exponent 完成，不受全局 Decimal precision/rounding
context 影响。允许无损去除尾随零；实际超精度和溢出直接拒绝，不舍入。
canonical 十进制字符串不使用科学记数法、无冗余尾零、负零归一为 `0`。
单位包含 kind/scale/currency，`require_unit()` 拒绝单位不匹配。领域金额聚合在 Decimal
层完成，不使用 SQLite REAL；后续数值列须采用整数或规范文本并添加可表达的 DB 约束。

系统时间使用 UTC aware datetime；`UTCDateTimeField` 写入前拒绝 naive/非 UTC 时间。
Django SQLite 按 UTC 存储时间文本，并在读取时恢复 UTC aware datetime。
`BusinessDate`/`BusinessDateField` 要求显式 `date`，拒绝 datetime 隐式转换；业务日期
可携带 `calendar_id` 和 IANA `source_timezone`。created/fetched/confirmed 时间不推导 as_of。

## 身份、revision 与外键

新领域 ID 为非零 UUID。`EntityRef` 明确 entity_type/id/optional version；
`RevisionRef` 要求 `*_revision` 类型。序列化 UUID 为 canonical 小写带连字符文本。
`SourceRef` 允许 market_source/manual_source/calculation_source，`EvidenceRef` 允许
raw_market_evidence/manual_evidence/calculation_evidence；不采集、不建立来源业务表。

引用值对象是 typed identity，不是万能跨表外键。所属 WU 必须在具体表中添加真实
`PROTECT`/`RESTRICT` 外键，验证目标存在，不能宣称 JSON identity 本身有 DB referential integrity。
Django auth 的整数内部 PK 保留；`AuthUserRef` 为确认 actor 提供专用 typed 整数引用，
直接衔接现有 owner，不虚构新 UUID 或身份表；审计 actor 用真实 auth.User `PROTECT` 外键。

`AcceptedRevision` 是抽象模型：UUID revision_id、logical identity、previous_revision 自身
`PROTECT` FK、created_at、独立业务日期及其元数据、typed source/evidence canonical 引用。
具体模型必须定义 `reference_type='..._revision'`、UUID entity FK（默认名 entity，
可用 entity_fk 指定），并验证逻辑 ID 与 FK 一致。previous 必须同实体、不能自引用。
source/evidence 实际表出现后，消费 WU 必须补上具体 FK；不能只用文本作为历史保护。

accepted 记录在服务层禁止普通 save 更新、delete、queryset update/delete/bulk_update；
bulk_create 也禁止，以免跳过 accepted 校验。每张具体 accepted 表的 migration 必须安装
`immutability.immutable_sql(table, primary_key)` 产生的四条 trigger：禁止 UPDATE、DELETE，
以及已有 PK 的 INSERT；插入同时要求 recursive_triggers=ON，配置被关闭时失败关闭，
防止新 PK 撞其他 UNIQUE 键时 REPLACE 隐式删除旧行。抽象模型不会自动
产生表或 trigger。测试中的 synthetic 表仅在临时测试库创建，不进入生产 migration。

## 短事务、generation 与 CAS

先在事务外读取 generation/inputs 并完成计算，然后 `publish(expected, mutation)`。
该函数在一个根 `BEGIN IMMEDIATE` 事务内先 CAS bump generation，再运行小型 DB callback，
失败则全部回滚。两个 worker 用同一 expected 发布，只允许一个提交；另一方得到
`STALE_GENERATION`，不做 last-writer-wins。`publish` 已 bump 一次，其 callback 不必再 bump。
`read_generation()` 只读取，`bump_generation()` 使用有界 UPDATE + F-expression 原子增量，
可加入已存在的短事务；`compare_generation()` 仅允许在保存事务内调用。达到 2^63-1
抛出 `GENERATION_OVERFLOW`，数据库同时拒绝非整数/负值/溢出；不依赖 select_for_update。

`run_short_write(callback)` 要求根事务，默认一次尝试；只有明确
`idempotent=True` 的 DB-only、完整回滚后可重放 callback 才可选择最多三次尝试。
每次遵守配置 busy timeout，间隔上限 0.1 秒，默认最多约 5 秒；三次上限约 15.2 秒。
只重试 SQLite BUSY/LOCKED，其他错误及 stale CAS 不重试。重试耗尽报安全类别
`PERSISTENCE_BUSY`，不携带原始 DB/payload 内容。重试不等于请求幂等去重；真正业务
request idempotency key 由相应后续 WU 的唯一约束负责。

callback 只允许小型 DB 读写、revision/audit 和 generation。HTTP、文件下载、大型解析、
QuantLib、长金融计算必须在进入事务之前完成。这是显式调用协议，不能靠 Python 自动
判定任意 callback 的耗时/网络行为。嵌套根边界直接拒绝，禁止不完整回滚后重放。
callback 禁止注册 on_commit hook；提交前检测并回滚拒绝。否则提交后 hook 的 BUSY
错误可能被误认为可重试事务。后续工作必须在 helper 成功返回之后调用。

## 审计、确认与更正

`record_audit()` 只在调用方事务内工作，从真实持久化 AcceptedRevision 派生 old/new
references，验证所属实体、前后关系；不接受任意 old/new 资产值 blob。
`AuditChange` schema v1 的固定八个字段为 entity、old_revision、new_revision、timestamp、
operation、confirmation、challenge、schema_version。operation 仅 CREATE/REVISE/ARCHIVE/AMEND，
没有买卖/交易 ledger。optional confirmation/challenge 仅是安全 UUID reference，不是 token。

JSON canonical 按 key 排序、紧凑 ASCII 编码，附 SHA-256，最大 4096 UTF-8 bytes。
额外字段、重复 key、未知 schema、非法引用、非 canonical 文本均拒绝；没有任意 payload
入口，也不存密码、session、token、账户金额或原始私人材料。服务校验固定 typed schema；
DB 另有 schema/JSON/size guard（包括嵌套 reference 形状、UUID、operation、UTC 时间、重复
key 和 credential 字段拒绝）及不可变 trigger。CoreAudit 的 old/new 引用不是通用 FK，
服务要求目标已保存；具体 revision 的 FK 与禁止删除 trigger 保留目标历史。
审计与业务修改/revision/generation 由外层短事务共同提交；没有独立自动提交的审计服务。
本模块不写资产值或 payload 日志，错误只暴露安全类别。

`ConfirmationReference` 固定 confirmation UUID、module/scope、BusinessDate、confirmed_at、
source_kind、carry_from、content SHA-256、actor reference、schema v1；carry source 必须带
account_confirmation 引用。它不提供确认 API、token 或基金/债券/现金确认业务。
`AmendmentReference` 固定 amendment UUID、original、previous amendment、corrected_at、
optional bounded reason、correction run/reference、schema v1；不创建 snapshot/report 历史表。

## 验证

在 backend 内使用现有锁的 Python 3.13 环境运行：

```powershell
& '.venv-current/Scripts/python.exe' -m pytest -q
& '.venv-current/Scripts/python.exe' manage.py makemigrations --check --dry-run
& '.venv-current/Scripts/python.exe' manage.py check
```

core 集成测试显式迁移每个新的临时磁盘文件，只临时切换同一个 default connection，
没有第二个 alias；不影响 pytest-django 的原认证测试库。包括真实多连接 CAS、锁超时、
失败阶段注入、commit 锁失败后的安全重试、原始 SQL 不可变性及子进程重开读取。
