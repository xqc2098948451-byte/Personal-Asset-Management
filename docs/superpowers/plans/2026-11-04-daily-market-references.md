# Daily Market References Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans inline, with a fresh independent whole-branch review. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 三项真实每日收盘行情实现自动采集、入库与展示，第四项LBMA PM明确待授权接入。

**Architecture:** 来源解析、日频收集/证据发布、独立鉴权只读API和共用前端行情卡片分离。只读展示不进入持仓估值；复用当前scheduler的公开参考回调及现有网络/证据基础设施，机会持久化与HTTP分开，短事务发布。

**Tech Stack:** Django/SQLite、现有h11/TLS网络基础、Python标准库HTMLParser/Decimal、Vue/TypeScript/Vitest；不加依赖。

**Spec:** `docs/superpowers/specs/2026-11-04-daily-market-references-design.md`（Owner已确认三项先实施、LBMA等待授权）。

## Global Constraints

- Active feeds仅SP500/PRICE、NASDAQ100/PRICE、SGE_AU9999/CLOSE；LBMA_GOLD_PM不注册网络来源、请求0。
- 美股北京时间10:00后；SGE18:00后；各最多2请求/日，重试至少1小时，host间隔5秒，单响应<=2MiB、总超时30秒；原回调08–19/900秒窗口优先。
- 初始化仅受审的一次三项有限采集，计入相同日额度；既有6jobs/时窗/预算/S/E不改。
- 当前实际运行native3f75d6c/manifest04632d9a，业务2560MiB/160%，8/6/10GiB存储及forecast8GiB保持；同主机串行部署。
- 无CFD/futures/ETF替代，无付费/账号/代理/验证码处理；GET不抓取、不写入，缺值保持null。
- 不重跑全量、crypto/清理/关机、生产或延长试运行；backup UNKNOWN继续待自然daily。

## Review Focus

- HTML返回200但系列、单位或表结构不符：不发布新值，旧有效值保留并显示具体原因（Task1/2）。
- 未结束会话/未来日期、休市及来源晚发布：不把抓取日期当收盘日期、不误选在途bar（Task1/2）。
- 重启/并发/HTTP后失去lease：已消耗机会不重置，旧worker不发布、最多2次（Task2）。
- 同日不同值或部分来源失败：冲突如实提示，不让一个可选行情故障停止网页或覆盖其它行情（Task2/3）。
- 新表/字段打断旧备份或native前缀遗漏：兼容旧真实migration前缀并验证真实加载图、备份闭包（Task4）。

### Task 1: 精确来源契约和解析器

**Files:** create `backend/pam/market/daily_reference_contracts.py`, `daily_reference_parsers.py`; tests `backend/tests/unit/test_daily_reference_parsers.py`，使用小型合成页面与私有真实样本核验。

**Interfaces:** `feed_catalog() -> tuple[dict,...]`（四项）；`source_spec(feed_key) -> SourceSpec`（仅三项）；`parse_close(feed_key, body: bytes, *, captured_at: datetime, requested_date: date | None) -> dict`（完整规范化收盘数据/明确异常）。

- [x] 写RED：FRED精确series+Daily/Close和最近两个有效日，SGE只取Au99.99（不取iAu99.99/Ag99.99），未来/未收盘/错误/空表拒绝；断言LBMA network spec不存在。
- [x] 运行该文件确认RED；实现标准库解析、精确Decimal涨跌与来源日期，SGE单独保留源报告涨跌口径；SourceSpec仅完整固定URL（SGE列举原月窗口及初始化回看日期）。
- [x] 运行GREEN，并对已取真实FRED/SGE样本执行无HTTP解析核验，明确不当作主机准入；提交。

### Task 2: 日频持久化、网络及只读API

**Files:** create `backend/pam/market/daily_reference_models.py`, `daily_reference_store.py`, `daily_reference_runtime.py`, `daily_reference_scope.py`, `market/migrations/0026_daily_market_references.py`, `backend/pam/api/daily_references.py`; modify `market/models.py`, `api/urls.py`; integration tests `backend/tests/integration/test_daily_reference_collection.py`, API tests `backend/tests/api/test_daily_references.py`。

**Interfaces:** `run_daily_references(*, at, guard, write_guard, transport=None, initial=False) -> dict`；`read_daily_references(*, at) -> dict`（四项，三项实际状态+LBMA待接入）；`scope.expected_manifest()/install_scope()/require_live_setting()`沿既有封签模式。

- [x] 写RED：机会持久化后才联网；每feed/day最多2次、小时/host间隔、已有目标日期不重复抓；HTTP/解析失败独立保留旧数据；迟到值、同日冲突、退出/lease丢失、时钟回退、超量/截断/重定向拒绝。
- [x] 实现最少的市场侧attempt/snapshot/result记录（具备唯一约束、短事务和不可变保护），绑定原文/请求/解析器/归属；默认scope未安装时不联网、不注册来源。
- [x] 实现固定目标的现有安全TLS底座适配，允许SGE日期仅在有限已审URL集合；每次HTTP前/发布事务内重验scope/lease。网络期间无SQLite事务。
- [x] 实现仅GET、session鉴权的`/api/v1/market-references/`，固定四项返回，价格/日期/涨跌均来自已持久化快照；LBMA为`AWAITING_ACCESS`且值/日期null；无行情时接口仍可用。
- [x] 运行定向integration/API GREEN，含匿名403/GET零写入和零网络；提交。

### Task 3: 股票/黄金行情卡片

**Files:** create `frontend/src/components/MarketReferenceCards.vue`, `frontend/src/features/market-references/contracts.ts`, `market-references.spec.ts`; modify `frontend/src/views/EquityView.vue`, `GoldView.vue`及相关受影响测试。

**Interfaces:** 共用组件props `group: 'equity' | 'gold'`, `transport?: ReadTransport`；内部独立GET新接口，与asset-read run无绑定；复用useResource/useAutoRefresh及现有格式/样式。

- [x] 写RED：股票两个指数、黄金Au99.99与LBMA PM卡片；单位、两位小数、日期/来源；LBMA待接入无虚假值；部分故障/旧值日期保留；持仓接口失败或缺run仍能显示行情；自动刷新不触发采集。
- [x] 实现组件与页面接线，删除已被替代的黄金参考硬编码不可用文本，不改持仓/策略/风险逻辑；不新增技术详情或“字段状态未提供”。
- [x] 运行受影响Vitest、vue-tsc及现有构建；提交。

### Task 4: 调度、监控、保留与备份闭包

**Files:** modify `backend/pam/jobs/calculation_closure.py`, `backend/pam/api/system_health.py`（如需对应只读healthhelper）、`backend/pam/backup/split_all_sources_contract.py`, `split_market.py`, `schema_compat.py`；新增针对闭包的integration测试及旧prefix回归。

**Interfaces:** 原`reference_handler(profile, callback)`先保留原callback/yield结果，再串行调用reference collector；四项独立来源状态加入SOURCE03显示scope（3自动/1待授权），不把整体Source03/FX/正式准入写成全可用。

- [x] 写RED：只安装新scope才调用新逻辑、原回调失败语义/原6defs不变；无重复调度；新市场表及原文/保护所有者完整备份；旧67及72 migration良好包前缀仍可读，新字段不进入个人资产。
- [x] 实现最低必要闭包与旧迁移后缀兼容，不执行GC/crypto/恢复；运行相关定向测试，复核已有资源修订真实消费不回退2GiB；提交。

### Task 5: 精确上线、实际收据与进度

**Files:** 私有任务目录`D:/Asset Manage/pam-daily-market-reference-20261104/`保存native构造/清单/受审控制器与实际回执；repo更新`docs/DEVELOPMENT_STATUS.md`与implementation记录、Owner来源决定。

- [x] 取得新鲜独立代码/集成审查，0 P1/P2；只修阻塞项。准备真实code/manifest/迁移/新scope/8?实际入口unit/UI及Caddy写集，按coordination现状精确确定，不盲重放旧脚本。
- [x] 持有串行部署窗口、真实drain与稳定旧状态后，候选无DB/HTTP加载图+新schema/backup闭包验证；独审精确计划后按原唯一失败停止/恢复路径接入，原S/E不变。
- [x] 计入当天相同额度执行一次三项初始化实际请求/解析/入库；分别记录成功/来源迟延或失败，不把样本/安装当采集成功；LBMA0HTTP。核对Owner只读API/实际前端解码、严格HTTPS/static和新监控状态。
- [ ] 原正常日频槽另用真实同run回执确认；如果尚未到达，明确PENDING，不制造成功。下一自然daily及正式WU验收保持各自待办。
- [ ] 更新仓库进度并正常发布，主工作区保持干净；更新账本/CURRENT/协调并释放窗口。最终报告三项结果、LBMA待接入及真实遗留，不关机。

## 2026-11-05 实际阶段

Tasks1–4工程实现通过。Task5已接入52fd8ef7/1b143b3d并完成限定恢复；初采SGE成功、FRED两项NETWORK_FAILED、LBMA零请求。正常来源槽与新结构自然daily继续PENDING，不能将该步骤签为完整验收；证据见implementation/DAILY-MARKET-REFERENCES-20261105.md。
