# ADR-003 Database 与并发

Baseline: `ARCHITECTURE_BASELINE_V1`

Status: `ACCEPTED`（ARCHITECTURE_BASELINE_V1的选择已通过架构评审；不表示implementation已完成、dependency已安装、runtime已验证或server deployment已授权）

Requirement IDs: SYS-010、HIST-003、HIST-004、OPS-007。

## Choice

SQLite / Django ORM，本机磁盘，v1 rollback journal DELETE、短事务、busy timeout和有界幂等重试；Decimal域计算、scaled整数/十进制字符串存储。

## Alternatives considered

SQLite WAL；PostgreSQL；DuckDB作主业务数据库。

## Why chosen

单用户写入为人工确认/低频市场批次，原生安装与Online Backup容易；不增加用户本机DB service。默认rollback缩小Windows/Linux本机journal配置差异和WAL共享/版本验证范围。

## Trade-offs

读写互相等待、只有一个writer，不适合长事务/高并发；必须分批基金池写入、事务外网络/计算、不可变引用和CAS。SQLite REAL不能满足财务Decimal准确性，行锁/PostgreSQL假设不得照搬。

## Migration difficulty

中。ORM和类型协议便于未来PostgreSQL迁移，但数值精度/JSON/锁语义/外键必须重测。未来若启用WAL，先review并验证SQLite包含官方WAL-reset修复（3.51.3及以后，或确认官方backport），不能仅打开pragma。

## Evidence and validation boundary

[Django SQLite注意事项](https://docs.djangoproject.com/en/5.2/ref/databases/#sqlite-notes)、[SQLite WAL语义及修复](https://www.sqlite.org/wal.html)、[Online Backup](https://www.sqlite.org/backup.html)。

官方资料仅支持技术候选方向，本阶段未安装依赖、验证整套兼容性或通过运行验收；未来锁定维护版本并完成[测试与本地Gate](../10-testing-strategy.md)。产品规则、历史事实和服务器九级Gate不随技术选择改变。
