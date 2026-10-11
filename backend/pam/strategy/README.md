# WU-004 策略版本基础

权威为冻结 PRODUCT_BASELINE_V1、DM-05、DB-02/03、API-01/04 和 WU-004。
业务运行读取数据库中的版本配置；本模块提供配置、版本、预览和激活历史。

## 存储与迁移

| Model | SQLite table | 职责 |
| --- | --- | --- |
| StrategyVersion | strategy_strategyversion | 父版本、schema、SHA-256、UTC 时间、结构化差异、来源及持久化写入绑定 |
| StrategyParameter | strategy_strategyparameter | 每版本唯一 typed key、canonical JSON 值及精确 scaled 整数 |
| GoalDefinition | strategy_goaldefinition | 每版本唯一目标；CNY minor unit 金额及 fraction 规划收益率 |
| StrategyActivation | strategy_strategyactivation | 追加事件，前序引用形成单链 |

四个模型继承 WU-003 ImmutableModel。ORM 更新、删除和批量写入受限；SQLite
触发器阻止 UPDATE、DELETE、替换主键和关闭 recursive_triggers 后的不安全插入。
额外插入保护核对 registry/type/unit/canonical/scaled 对应关系、目标整数类型、
版本绑定及激活链。历史 FK 使用 PROTECT，数据库保留引用约束。

迁移依次为 0001_initial（四表）、0002_product_baseline_seed（固定初始内容）、
0003_immutable_guards（固定 SQL 保护）。Seed migration 包含独立字面量快照，
不依赖未来运行时代码；重复调用核验已有完整 seed，拒绝不一致的部分 seed。
应用启动不执行迁移。新 DB 初始 generation 为0；升级保留已有 generation。

初始版本 ID：ec2e96e1-4503-5e47-b6db-b3f43e40df28。
初始激活 ID：8b6c7f8c-312b-5ef7-94b9-e74eac474be4。
初始 hash：9d9af10b83e0f986612da4478f5752977524db8a3e07be7cd69fba6c13d2629a。
父版本为空；source=INITIAL，authority=PRODUCT_BASELINE_V1；
summary={"kind":"INITIAL PRODUCT_BASELINE_V1","changes":[]}。

## 完整 typed schema v1

候选恰好包含 schema_version、parameters、goal。parameters 必须完整包含
schema.py 的65个 registry key，各条目恰好包含 type、unit、value。
未知键和遗漏键均拒绝。客户端复制 GET 的 data.configuration 后修改。

| 参数组 | 键及类型/单位 | 初始内容 |
| --- | --- | --- |
| allocation | equity/bond/gold/investment_cash 各含 lower、upper、lower_tolerance、upper_tolerance；decimal/fraction | 区间依次0.55–0.65、0.15–0.25、0.10–0.20、0–0.10；tolerance 全 null |
| equity | sp500/nasdaq100/china_low_vol_dividend 同四字段；decimal/fraction | 区间依次0.35–0.45、0.45–0.50、0.10–0.20；tolerance 全 null |
| bond.duration | target/lower/upper/lower_tolerance/upper_tolerance；decimal/years | 全 null；target 与区间互斥 |
| bond.ytm | mode；enum/mode；lower/upper/lower_tolerance/upper_tolerance；decimal/fraction | 全 null；配置模式仅 MARKET_MEDIAN、FIXED_RANGE、DISABLED |
| bond.ytm.reference | currency、bond_types、maturity_lower/upper、minimum_sample_size | 全 null；分别为 currency/currency_code、enum_list/bond_type、decimal/years、integer/count |
| cash.emergency | include_in_strategic_denominator；boolean/boolean | false；Emergency Cash 仍属于个人总资产 |
| freshness | equity_market/gold_market/abc_quote/manual_holdings/cash/qdii_nav 的 basis、max_age、calendar | 前三者 TRADING_DAYS，3/3/2；人工持仓/现金 CALENDAR_DAYS，40/40；QDII DISCLOSURE_CADENCE，max_age=null；calendar 全 null |
| freshness.qdii_nav | disclosure_reference；identifier/disclosure_rule_id | null；未发明 T+n |
| rebalance | interval_months；integer/months；months；integer_list/month_of_year | 6、[4,10] |

Freshness basis 为 enum/freshness_basis，max_age 为 integer/days，calendar 为
identifier/calendar_id。交易日配置支持后续明确交易日历；披露规则由后续模块解析。
MARKET_MEDIAN 支持五类冻结债券类型、货币、期限区间及最小样本数，未补样本或阈值。

Goal 恰好包含 enabled、target_age、age_reference_age、age_reference_date、
target_date、currency、target_assets、monthly_living_expense、planning_return、
annual_contribution。初始 enabled=false、currency=CNY，其余全 null。
年龄参考采用年龄与参考日期配对，无精确生日字段。金额/收益率可暂未配置；
配置后 target_assets>0、支出/年度投入>=0、planning_return>-1。
未使用历史年龄、资产、生活费和目标示例作为默认值。

Decimal 复用 WU-003 精确协议，API 返回 canonical 字符串；fraction/years scale=6、
CNY scale=2。接受字符串或整数，拒绝 float、bool、非有限值、实际超精度及 scaled
int64 溢出，不舍入。YTM 区间允许负值。allocation/equity 各区间必须满足
0<=lower<=upper<=1，每组 sum(lower)<=1<=sum(upper)，不可行配置拒绝。
Tolerance 与目标分离：null 未配置，零为已配置的零容差。
本 WU 保留这些语义，未实施 freshness、风险评估或 NOT_EVALUATED 计算。

## API 与发布协议

全部路由复用现有 owner/session，POST 使用真实 CSRF。严格 JSON 上限32 KiB，
拒绝重复键、非有限 JSON 和不完整 body。无新第三方依赖。

| Method | Route | 用途 |
| --- | --- | --- |
| GET | /api/v1/strategies/ | 完整版本列表；limit 默认20、范围1–100，offset>=0；created_at/id 降序 |
| POST | /api/v1/strategies/ | 创建并激活新版本 |
| POST | /api/v1/strategies/preview/ | 只读预览 |
| GET | /api/v1/strategies/current/ | 最新 activation 解析当前版本 |
| GET | /api/v1/strategies/{uuid}/ | 读取任意历史版本 |

PUT/PATCH/DELETE 返回405，无独立 goal 写入或公开 rollback 路由。内部 reactivate
使用 WU-003 publish(expected_generation, callback) 追加事件；旧 version effective_at
保持原值。服务器 UTC 事件时间至少比前一事件递增1微秒，无未来定时激活。

Hash 为完整 normalized schema/parameters/goal 的 sorted compact ASCII JSON 的
SHA-256。数值 canonical 化、列表排序；排除 UUID、时间、request ID 及绑定元数据。
差异按稳定 path 排序、仅含改变字段，例如：

```json
{"kind":"USER_CHANGE","changes":[{"path":"allocation.equity.upper","old":"0.65","new":"0.6","type":"decimal","unit":"fraction"}]}
```

Preview body 恰好包含 candidate、base_version、base_generation；response data
包含 preview_id、content_hash、candidate、change_summary、base_version、
base_generation、challenge、expires_at。预览不写业务记录、不增加 generation。
Challenge 为 canonical base64url payload + HMAC-SHA256，使用已配置 PAM_SECRET_KEY，
有效600秒，绑定 purpose、preview ID、hash、base、generation、期限和 owner/session。
Payload 不包含候选内容、金额或秘密；session 为 HMAC fingerprint。
Challenge 仅用于 mutation binding，不能替代登录或 CSRF。

提交 body 恰好包含预览的 candidate、base_version、base_generation、preview_id、
content_hash、challenge；另传 Idempotency-Key header（1–128个 A-Za-z0-9._:- 字符）。
服务重校验候选、重算 hash、验证签名。持久化 semantic request hash 包含 owner、
preview ID、候选 hash、base 和 generation。同键同语义返回原版本（200，replayed=true）；
首次创建返回201，replayed=false。成功后的同键重试可跨签名过期返回原结果；
签名校验与会话身份仍需通过。

创建复用 WU-003 run_short_write/BEGIN IMMEDIATE 和 bump_generation CAS。
使用 publish 内部同一 CAS 原语，让持久化幂等检查先于 bump，避免重放再次增加 generation。
重放、preview 消费、过期、current/base 校验和 CAS 同处短事务，随后插入
version/65 parameters/goal/activation；任一步失败全部回滚。两连接写入由 SQLite
串行化，同键只创建一份，不同键同 preview 冲突。

| 状态 | 稳定 code |
| --- | --- |
| 400 | INVALID_REQUEST、INVALID_STRATEGY_SCHEMA、INVALID_PREVIEW、INVALID_IDEMPOTENCY_KEY |
| 403 | 现有 owner/authentication/CSRF envelope |
| 404 / 405 / 415 | NOT_FOUND / METHOD_NOT_ALLOWED / INVALID_CONTENT_TYPE |
| 409 | CONTENT_HASH_MISMATCH、PREVIEW_EXPIRED、PREVIEW_CONSUMED、IDEMPOTENCY_CONFLICT、STALE_VERSION、STALE_GENERATION |
| 503 | AUTH_UNAVAILABLE、STRATEGY_UNAVAILABLE 或现有 persistence code |

成功 envelope 含 data、request_id、strategy_version_id、data_generation；current
另含 activation，列表另含 pagination。读接口用一致短快照，不返回 challenge、
session fingerprint、idempotency key 或签名材料。读接口示例：

1. GET /api/v1/strategies/current/：初始 data.id 为固定初始 UUID，data.configuration
   为完整 typed 配置，data_generation 为既有 generation，activation 指向此版本。
2. GET /api/v1/strategies/?limit=20&offset=0：data 为同结构数组；pagination
   含 limit/offset/count。
3. GET /api/v1/strategies/ec2e96e1-4503-5e47-b6db-b3f43e40df28/：新版本发布后仍可
   读取相同初始内容和 hash；activations 可含追加的重新激活事件。

## 验证

backend 中使用项目锁定环境运行全部 pytest、manage.py makemigrations --check --dry-run、
manage.py check、pip check。迁移通过指定 PAM_DB_PATH 的 scratch 磁盘数据库执行
manage.py migrate --noinput，不使用或迁移真实用户数据库。

测试涵盖冻结 seed、schema 边界/精度/极端指数、ORM/SQL 不可变性、preview 绑定、
持久化幂等、两连接并发、四阶段失败注入、reactivation、WU-003 数据升级和进程重读，
以及 owner、真实 CSRF、安全错误、稳定分页及严格路由清单。生产触发器保持启用；
原认证事务测试仅清理其认证表，避免 Django 跨 FK flush 不可变 seed。

依赖锁、冻结权威、前端及部署保持原状。账户事实、采集、计算、UI 另属后续授权 WU。
