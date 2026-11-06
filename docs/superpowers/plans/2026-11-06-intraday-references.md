# 半小时盘中参考行情实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans；本聊天内串行实施，独立审查只读。

**Goal:** 按Owner最新要求，四项参考行情在各自交易时段每30分钟采集最新可用价格，显示来源真实时间，保持持仓估值不变。

**Architecture:** 原日收盘快照不可变，新增独立盘中快照与预付机会/结果。独立user systemd oneshot+timer，每UTC半小时桶最多1次/品种、失效桶不补抓；scope前向启用时停止原日线自动HTTP。保留原六job定义、fencing、资源、月窗及其他来源预算。选择独立轻量任务，避免原单线程来源队列阻塞半小时更新或反向拖延NAV/债券；原六JobDefinition保持。单纯改日线额度无法表示同日变化，故不采用。

**Tech Stack:** Django/SQLite、既有有界TLS匿名GET、Vue/TypeScript。
**Spec:** 本文按2026-11-06 Owner“黄金、标普、纳指的数据开盘时间半小时更新一次”执行；工程默认覆盖国内Au99.99与已确认CFD国际黄金。

## Global Constraints
- service同pam-trial.slice，MemoryMax256MiB、CPUQuota20%、TasksMax16、RuntimeMaxSec180，未提高父slice额度。
- 不全量重测，不覆盖旧日线/来源失败，不扩大个人数据或持仓估值含义。
- 不触发旧日线重试、日备份、恢复、清理或关机；原S/E保持。
- 四固定匿名端点，单次30秒/2MiB以内、无重定向、host至少5秒、来源Retry-After优先；每品种每UTC半小时最多1次，失败及未知已耗机会不重试。
- US纽约09:30–16:00，已确认提前收市13:00及既有2026节假日；SGE按现行产品日夜盘，夜盘归属下一交易日；CFD只按新浪自身公布周窗（NY DST换算），不冒充统一现货或LBMA日历。
- 来源未给时分时只能展示来源日期和实际抓取时间，不能把抓取时间冒充行情时间；来源停止推进/错误要保留提示。

## Review Focus
- 跨午夜、周末、假期、夜盘归属、夏冬时与美股提前收市。
- 实盘休市时保留最后行情；时间未推进与值未变分开，禁止旧收盘冒充最新。
- 并发重复/重启/失败/Retry-After不增机会，HTTP期间无SQLite写事务。
- 新迁移前缀的最新行情备份闭环、旧日线/旧良好包兼容，不能漏新增audit库存。
- 盘中独立token+flock+预付机会；每次wire/publish检查STOP/精确scope/月窗，过期token不得发布。普通来源/DBbusy不触发全站STOP。service与timer均PartOf原web，Requisite+After确保不主动启动已停业务；原到期停止web会同时停timer、service及子进程。

### Task 1: 来源/排期与严格解析
Files: market/intraday_reference_contracts.py, intraday_reference_parsers.py；tests/unit/test_intraday_references.py；固定真实公开响应fixtures。
- [x] 真实响应固定回归、DST/周末/提前收市/SGE夜盘错误先失败，再实现parse_quote、session与bucket。
- [ ] 固定code/name/unit/数值尺度/源时间；拒绝未来、负值、脚本及重复JSON字段。

### Task 2: 持久化、调度、只读API与备份
Files: market/intraday_reference_models.py, intraday_reference_store.py, intraday_reference_runtime.py, intraday_reference_scope.py, migration0029；独立intraday_reference_worker.py与原生入口；api/daily_references.py；backup/schema_compat.py, split_all_sources_contract.py, split_market.py。
- [ ] 有界预付/发布/失败/停服/旧回退测试先失败再实现；独立timer每UTC :00/:30:05，Persistent=false，每桶最多1次。
- [ ] 新schema与旧0026/0028良好包只读兼容测试、当前投影保留每feed最后快照；原日线不删。

### Task 3: 前端与有限集成
Files: features/market-references/contracts.ts, MarketReferenceCards.vue；定向前端spec。
- [ ] v3显示price、行情时间或来源日期、抓取时间、盘中/收盘/延时/CFD及失败提示；保留v2兼容回退。
- [x] 类型/构建/相关测试与独立审查；不全量。

### Task 4: 精确部署和实际回读
- [ ] 新原生包/graph/旧良好包验证，stage独立审查，串行部署。
- [ ] 11点前不重启scheduler；原债券自然结果另行观察。新来源实际一次只在当前交易窗按新配额执行。
- [ ] HTTPS/DTO/解码/唯一租约/六defs/原三core四timer+新行情timer/备份兼容现场回读，记录实际通过与未到交易时段项。
- [ ] 仓库main、状态/账本/协调/自动化更新；不凭工程上线完成WU042。
