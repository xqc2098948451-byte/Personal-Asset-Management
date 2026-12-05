> **[历史基线归档声明 · 2026-12-05]**：本文件为早期冻结阶段的业务需求基线（保留原文及当时的 `CANDIDATE / NOT PUBLISHED` 阶段标记）。当前已上线并持续演进至 **`v3.0.0`**（含多账号、全链路资金闭环与强制复式记账），现行金融口径与版本状态以 [finance.yaml](context/finance.yaml)、[CURRENT_VERSION.md](CURRENT_VERSION.md) 和 [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) 为准。

# 业务需求基线

V7 SOURCE-05 semantics candidate：`PRODUCT_BASELINE_V7 / CANDIDATE / NOT PUBLISHED`，[BCR-007](changes/BCR-007-source05-derived-ytm-and-quote-semantics.md)。仅精确覆盖 §4.2/BOND-005 及旧 §16 的相关来源字段、日期/时区、bounded calendar、单侧/无报价解释；不覆盖安全/terms/工程准入。当前已发布 Product V6、Architecture V17、Plan V14、Frontend V4 及状态以 manifests/DEVELOPMENT_STATUS 为准；其下旧 candidate / 版本 / WU状态文字为历史阶段，不是当前进度。Frontend V4 视觉原文不变。当前21/44，WU-016已集成；WU-017未实施，WU-020不具资格。新语义仅在后续独立正式发布后生效，本轮止于三类fresh review的治理候选。

V6 direct-sales evidence candidate：[BCR-005](changes/BCR-005-source02-owner-default-direct-sales.md) 仅对当前明确21个exact code的DIRECT_SALES_ELIGIBILITY允许OWNER_POLICY_DEFAULT（OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1 / V1 / effective2026-10-19），不冒充official；明确当前official negative > official positive > Owner default。其他八组632格仍official required，九业务组711=690EID+21Owner，58个EID直销证据保留。旧availability双basis/业务29/48/2/0不改。SOURCE02 closure fresh review PASS后本轮直接继续WU014候选，完成后STOP，不016/020、不scheduler/cleanup、不push/merge。新候选须三类fresh独立治理review及metadata publication，当前NOT PUBLISHED；下述旧phase的全EID/STOP文字保留原时点，仅本记录精确覆盖。

V5 SOURCE02 source-role candidate：[BCR-004](changes/BCR-004-source02-eid-unified-formal-source.md) 将基金正式生产来源统一优先设为 CSRC_EID；EID 中管理人依法披露且字段语义、时点、exact scope 可验证的文件/公告/状态/限制可作正式来源，MANAGER_PRODUCTION_DEPENDENCY=NO。仅前瞻覆盖旧 V4 的 SOURCE02 来源平台职责；业务/五分类/双basis、79份额及29/48/2/0不变，FrontendV3继承。新方向不证明 EID 字段能力；manager历史证据不计 EID-only 覆盖。三类 fresh 独立治理审查及 metadata-only publication 前本段 NOT PUBLISHED；旧阶段文字仅保留原时点，本轮不实施runtime。

Current candidate: `PRODUCT_BASELINE_V4 / NOT PUBLISHED`；[BCR-003](changes/BCR-003-current-use-refresh-maintenance.md)。Frontend V3 继承不变。V4 的新来源 / 刷新 / 维护要求只在精确独立审查、冻结和 publication 后生效；下述初始冻结过程文字与 §16 为历史阶段记录，当前状态由 manifest 和 DEVELOPMENT_STATUS 决定，本波不实施 runtime。

项目：Personal-Asset-Management

本文件整理已经确认的业务需求，作为新项目的正式业务基线。当前状态为 `BUSINESS_BASELINE_READY_FOR_FREEZE`，等待 GPT 对修正后的业务基线进行独立冻结审查。本文件不授权架构设计或业务实现，也不选择后端框架、前端框架、数据库结构或部署技术。

## 1. 项目定位与范围

系统是长期个人投资管理与再平衡系统，以个人资产管理看板展示，主要用于：

- 当前资产状态展示。
- 风险提示。
- 战略配置偏离分析。
- 半年再平衡检查。
- 历史资产状态查看。

四大资产类别为股票基金、债券、黄金和现金。

主要战略再平衡周期约为半年，数据正确性、来源可追溯、失败安全和合理新鲜度优先于不必要的实时更新。本系统不建设日内交易终端、高频交易或实时做市能力。

系统不负责：

- 自动交易或自动调仓。
- 登录银行、券商或基金账户。
- 保存金融账户密码、验证码、Cookie 或 Token。
- 主动通知。
- 完整交易流水管理。
- XIRR。
- 精确投资收益归因。

## 2. 账户事实与人工确认

全部账户事实由用户通过网页手工填写。系统不开发 Excel、CSV、PDF 或 OCR 导入，不自动读取金融账户。

股票、黄金、债券持仓以及现金主要采用月度确认。实际发生重要债券买卖后，允许立即人工更新。

### 2.1 普通账户事实修改

普通账户事实允许直接更新。每次修改保存旧值、新值和修改时间。

### 2.2 策略参数修改

策略参数保存前必须展示变更摘要，例如：Nasdaq 目标上限 50% → 45%。修改后创建新的策略版本，不覆盖历史策略。

### 2.3 高影响修改确认

高影响修改应要求二次确认，例如：

- 持仓份额改为 0。
- 大幅修改总成本。
- 大幅修改现金余额。
- 归档当前持仓。

### 2.4 历史快照更正与资产归档

历史月度快照默认不可直接覆盖。错误修正采用 correction / amendment 方式，保存原值、新值和修改时间，可选保存更正原因。

资产优先使用归档 / 停用。普通操作不物理删除历史资产。

## 3. 股票模块

### 3.1 投资方式与权益战略桶

投资主要使用场外指数基金，主要通过定投进行。

| 权益战略桶 | 当前默认策略区间 | 比例口径 |
| --- | --- | --- |
| S&P 500 | 35%–45% | 权益资产 |
| Nasdaq 100 | 45%–50% | 权益资产 |
| 中国低波红利 | 10%–20% | 权益资产 |

以上区间全部是前端可修改的策略参数，不允许写死在代码中。

### 3.2 数据范围

S&P 500 与 Nasdaq 100 分别覆盖：

- 指数市场数据。
- 中国大陆个人投资者可通过基金管理人官方直销渠道当前申购的场外基金份额池。
- 当前个人持仓。
- 当前定投计划。
- QDII 申购状态和限额。

基金池按 S&P 500 与 Nasdaq 100 分别完整覆盖评估截止时最新适用官方已发布快照/权威集合内的目标基金及所需精确份额，包括符合条件的 ETF 联接。记录官方来源、发布/版本日期、评估截止、发现方法及 manifest 版本；以后官方新增进入新 revision，不改旧历史。无需证明快照发布之后开放世界没有新增。[BCR-002](changes/BCR-002-official-snapshot-availability-evidence.md) 固定完整分类与证据条件。

当前选定官方 scope 为中国证监会《公募基金产品索引（截至20260630）》：snapshot cutoff `2026-06-30`、官方发文字段 `2026-07-19`、网页 PubDate / generated `2026-08-22 19:47:19` 分别保留，不互相替代。完整性发现顺序为固定 CSRC 快照 → 官方 / 法律 QDII 分类集合 → 精确代码交集 → 合法目标关系 → S&P500 / Nasdaq100 → ETF / feeder 映射 → 完整所需场外份额向量。不得用简称含“QDII”作为权威分类，也不要求从全部中国公募逐只证明非目标。QDII 只是第一层；混合 / 全球基金 benchmark 引用目标指数，不自动证明其属于目标产品。

SOURCE02 的 `PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID`，`MANAGER_PRODUCTION_DEPENDENCY=NO`。CSRC EID 电子披露系统中由基金管理人依法披露的 exact-share 法律文件、公告、状态/限制信息，在字段语义、时点及 exact scope 可以验证时，可作为正式基金数据来源。管理人是 disclosure issuer，CSRC EID 是 source platform；manager website 不再是该字段的强制生产依赖，不要求每家管理人独立 production adapter。此为来源方向，不是 EID 已覆盖字段或已获生产准入的声明；EID 页面/API 结构仍隔离在 adapter 边界内。manager 历史 artifact/hash/provenance 保留，仅作 historical/corroboration/manual reference，不填 EID-only coverage；缺字段明确 EID_FIELD_NOT_AVAILABLE，不能借 parent、旧 manager 值或猜测补齐。详见 [BCR-004](changes/BCR-004-source02-eid-unified-formal-source.md)。

当前V1的DIRECT_SALES_ELIGIBILITY为SOURCE_PREFERRED / OWNER_DEFAULT_ALLOWED；仅[BCR-005](changes/BCR-005-source02-owner-default-direct-sales.md)精确21code在EID缺少manager-own直销语义且无明确当前官方negative时，允许YES的OWNER_POLICY_DEFAULT。policy_id=OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1、V1、effective2026-10-19；保留owner provenance与official_source_claim=false，source_id=null/NOT_APPLICABLE，source=NOT_APPLICABLE_OWNER_POLICY_DEFAULT，不造official URL/document locator。58个官方直销格继续保留EID证据，其余八字段632格仍强制官方；业务711=690EID+21Owner，不称EID711。当前official negative > official positive > default；此字段依据单独为direct_sales_evidence_basis，不改availability原evidence_basis、五分类或23parents/79shares/29可购48暂排2不合0未决，INELIGIBLE不因默认YES重分类。

官方直销仅包括基金管理人自行运营并明确标识为直销的渠道；银行、券商、支付宝、天天基金及其他第三方代销不计入。当前可申购可由管理人当前官方正面确认（OFFICIAL_CURRENT_POSITIVE），或精确身份/class/currency/benchmark或联接关系与此前大陆个人管理人自身直销官方证明齐备、成功完成当前官方来源检查且无后来限制/冲突（NO_CURRENT_RESTRICTION_PUBLISHED）支持。两者 evidence_basis 必须在 UI/API/evidence 分开披露。历史证明单独不足以确认当前状态；访问失败、身份缺证或冲突保持 UNRESOLVED，跳转代销或未证实渠道不能入池。核验不要求也不授权登录金融账户。

申购限额单独记录：官方直销当前仍允许新增申购的份额，即使限额很低，仍属于基金池；完全暂停新增申购的份额暂不属于当前可申购池，并保留暂停及恢复证据。当前持仓与当前定投计划继续独立跟踪，不因基金池资格变化而删除；QDII 执行约束只影响执行状态，不改变可配置战略目标，也不产生交易能力。

中国低波红利不扫描全市场产品，只采集用户当前实际投资基金的数据，覆盖当前持仓、当前定投计划和官方基金净值。

### 3.3 月度账户事实

用户每月人工确认：

- 基金代码。
- 持有份额。
- 当前总成本。
- 在途金额或份额（如果存在）。
- 确认日期。

### 3.4 计算与绩效边界

系统可以自动计算当前市值、浮动盈亏、浮动收益率、权重、配置偏离，以及可可靠计算的最大回撤等指标。

系统不计算 XIRR，也不计算依赖完整交易流水的绩效指标。

### 3.5 定投与执行约束

- 只保存当前定投计划，不保存逐笔定投成交。
- 定投计划与战略资产目标永久分离。
- QDII 限购只能影响 `Execution Status`，不能改变战略目标。
- 不自动替换基金。
- 不自动产生买入指令。

### 3.6 基金净值与持仓披露日期

基金 NAV 不要求日内实时数据，使用符合来源正常披露周期的最新有效官方净值。按实际可得事实分别保存 `nav_date`、`published_at`、`fetched_at`、`snapshot_version`、`source_id`；未知发布时刻不得补造，也不合并成含义不明的 `updated_at`。季度 / 半年 / 年度披露持仓保留报告日期，不能冒充实时基金持仓；第三方实时估算持仓不能作为官方当前持仓。

## 4. 债券模块

### 4.1 第一版主要范围

- 国债。
- 地方政府债。
- 国家开发银行债。
- 中国农业发展银行债。
- 中国进出口银行债。

暂不重点支持信用债。

### 4.2 核心市场数据

核心数据为农业银行债市宝公开债券行情和必要的债券基础资料。如果公开市场参考数据能够稳定可靠获取，可以作为辅助数据。

债市宝行情重点字段为：

- 债券代码。
- 债券名称。
- 债券类型。
- 票面利率。
- 到期日。
- 剩余期限。
- 客户买入价格。
- 客户买入 YTM。
- 客户卖出价格。
- 客户卖出 YTM。
- 报价日期。

<a id="bond005-v7"></a>
#### BOND-005 / V7 候选来源合同

| BOND-005 字段 | V7 provenance |
| --- | --- |
| code | SOURCE_OBSERVED |
| name | SOURCE_OBSERVED |
| type | SOURCE_OBSERVED |
| coupon | SOURCE_OBSERVED |
| maturity date | WU018_SOURCE06_ENRICHED |
| remaining maturity | SOURCE_OBSERVED |
| client buy price | SOURCE_OBSERVED |
| client buy YTM | SYSTEM_CALCULATED |
| client sell price | SOURCE_OBSERVED |
| client sell YTM | SYSTEM_CALCULATED |
| quote date | NORMALIZED_VALIDATED_RESULT_SET_CONTEXT |

11项保留，7 observed+1 enriched+2 calculated+1 context。[BCR-007 §3–5](changes/BCR-007-source05-derived-ytm-and-quote-semantics.md) 为本节精确合同：sellDirtyPrice=客户从农行买入全价，buyDirtyPrice=客户卖给农行全价；YTM逐侧使用该全价与同券accepted WU-018完整合同由系统计算，缺mandatory inputs为NOT_EVALUATED，绝非官方YTM。bondMaturityStr仅ORIGINAL_TENOR；maturity由WU-018/SOURCE-06富集，缺合同不删除官方quote。

quote_date仅在同次单日request/UI标题/XHR/strict validation/无日期冲突五条件全满足后正规化为VALIDATED_RESULT_SET_CONTEXT，raw行日期仍NULL。严格time+validated date+有效Owner policy才构造Asia/Shanghai/+08 timestamp，basis=OWNER_CONFIRMED_BEIJING_TIME_V1，OFFICIAL_SOURCE_TIMEZONE_CLAIM=NO，保留raw time/date/basis。

ChinaBond首页业务日历只限V1 business/rest、freshness、预期新报价。Owner接受正常日16日223行、19日233行共2次，以及18日休/空结果；三项bounded PASS见BCR-007，不再是发布后的V1 business blocker，不是未来永久保证或suspension证据。单侧独立不补齐；无新quote或抓取失败保留每侧原accepted price/date/source，freshness按原规则，原本从无数据为MISSING；不造零价/行/日期，不由缺行推断停牌。

其他字段只有能够稳定可靠获取才展示。

### 4.3 组合重点指标

- 债券市值。
- YTM。
- Modified Duration。
- DV01。
- 期限结构。
- 久期贡献。
- DV01 贡献。
- 未来票息和本金现金流。
- 流动性状态。
- 半年再平衡检查。

### 4.4 久期目标与 YTM 控制

久期目标和 YTM 控制不允许写死，全部由前端策略设置修改。YTM 可以支持市场中位、固定区间或关闭控制等模式。

风险约束优先于收益目标。第一版前端不展示税务信息。

## 5. 黄金模块

只跟踪用户当前实际投资的黄金基金，不建设黄金基金全市场产品池。投资方式主要是定投。

用户每月人工确认：

- 基金代码。
- 持有份额。
- 当前总成本。
- 在途资金（若存在）。

系统自动获取当前投资基金的官方净值，以及必要且稳定可获得的黄金参考行情。

展示内容包括当前市值、总资产权重、目标区间、定投计划、浮动盈亏和风险状态。

## 6. 现金模块

现金不实时更新，只在每月进行一次人工确认。

| 现金分类 | 业务说明 |
| --- | --- |
| Emergency Cash | 应急现金；计入个人总资产，但默认不参与战略投资资产配置比例判断 |
| Investment Cash | 投资现金 |
| Pending Allocation Cash | 待配置现金；可以记录计划用途，例如 S&P500、Nasdaq100、Bonds 等 |

现金模块展示：

- 现金总额。
- 各现金类型。
- 应急现金覆盖生活费月数。
- 最近确认日期。
- 数据状态。
- 历史月度快照。

## 7. 总资产配置与策略参数

| 资产类别 | 当前默认参考区间 |
| --- | --- |
| 股票 | 55%–65% |
| 债券 | 15%–25% |
| 黄金 | 10%–20% |
| 投资现金 | 0%–10% |

所有目标区间必须前端可修改，不得写死。修改后保留策略版本历史。Emergency Cash 计入个人总资产，但默认不参与战略投资资产配置比例判断。

### 7.1 风险目标区间与容忍带

所有策略目标采用“目标区间 + 风险容忍带”机制。股票总配置、股票内部配置、债券久期 / YTM、黄金、现金等均遵循同一原则：

- 目标区间内通常为 `GREEN`。
- 超出目标区间但仍在容忍带内通常为 `YELLOW`。
- 超出容忍带通常为 `RED`。

具体阈值由当前生效策略参数决定。目标区间和容忍带必须由前端配置，不允许硬编码。

`RED` 只表示需要人工检查，不代表必须执行交易。

## 8. 风险体系与数据状态

### 8.1 独立状态

系统首页至少分别展示：

- `Investment Risk Status`：可可靠评估时，投资风险等级为 `GREEN`、`YELLOW`、`RED`。
- `Data Status`：数据状态为 `FRESH`、`STALE`、`MISSING`、`CONFLICT`。

投资风险与数据状态永久分离，不能混为一个状态。关键数据不足以可靠计算风险时，`Investment Risk Status` 应显示 `NOT_EVALUATED`；这表示未能可靠评估，不是投资风险等级。

### 8.2 首页综合状态汇总

综合投资风险按当前有效问题中最严重等级优先汇总，不做简单平均。

可以同时出现 `Investment Risk = GREEN` 与 `Data Status = STALE`。数据陈旧不能自动等同于投资风险高。

如果关键数据已经不足以可靠计算风险，应显示 `NOT_EVALUATED`，不能继续显示 `GREEN`。

### 8.3 主要风险类别

- 配置风险。
- 债券 / 利率风险。
- 执行约束风险。
- 流动性风险。
- 数据风险。

其中数据风险通过独立的数据状态展示，不自动转换为投资风险等级。

### 8.4 数据新鲜度

默认业务参考规则如下：

| 数据类别 | 默认新鲜度参考规则 |
| --- | --- |
| 股票 / 黄金市场数据 | 超过约 3 个有效交易日可视为 `STALE` |
| 农行债市宝报价 | 超过约 2 个交易日可视为 `STALE` |
| 股票 / 黄金 / 债券人工持仓确认 | 超过约 40 天未确认可视为 `STALE` |
| 现金人工确认 | 超过约 40 天未确认可视为 `STALE` |
| QDII 净值 | 必须结合其正常披露周期判断，不能机械要求当天数据 |

以上新鲜度阈值及判断参数都属于策略 / 系统参数，后续应允许前端修改，不得写死在业务代码中。

### 8.5 旧数据与不可评估结果

旧数据可以在业务允许范围内继续用于估算，但必须明确展示数据日期和 `STALE` 状态。不允许把旧数据伪装成实时数据。

如果关键数据缺失到无法可靠判断，风险或分析结果应为 `NOT_EVALUATED`。

### 8.6 风险事项页面行为与展示边界

系统不主动通知，不建设邮件、短信、App Push 或微信通知能力。所有风险只在用户打开系统时展示。

风险提示解释当前状态，说明当前值与目标值，找出主要风险来源，不直接发出买卖指令。

风险事项页面排序建议为：

1. `RED`。
2. `YELLOW`。
3. `INFO`。

`INFO` 表示信息提示，不是投资风险等级。每个当前风险事项应尽量包含：

- 风险等级。
- 所属模块。
- 当前值。
- 当前策略目标 / 阈值。
- 原因。
- 数据日期。

风险解除后，从“当前风险”中移除或标记为 resolved。允许在历史记录中保留，历史风险可用于半年 / 年度报告。

## 9. 月度确认

建议每月 1–5 日完成一次，只更新系统无法通过公开数据得到的账户事实。

支持沿用上月数据，并只修改有变化的项目。

如果没有按时确认，显示数据状态问题，不直接把投资风险判成 `RED`。

## 10. 再平衡检查

默认每半年一次，检查月份为 4 月和 10 月。周期和月份前端可修改。

再平衡原则按以下顺序考虑：

1. 优先新增资金。
2. 其次票息和自然到期资金。
3. 最后才考虑出售已有资产。

系统只做 `Rebalance Assessment`，评估是否偏离、哪些指标偏离、哪些持仓是主要风险来源，不自动调仓。

## 11. 长期目标

长期目标全部可修改，可以包含：

- 目标年龄。
- 目标资产。
- 当前生活费。
- 长期收益率规划假设。
- 年度新增投入假设。
- 是否启用目标。

当前用户的背景示例为年龄 25 岁、总资产约 35 万元、当前生活费约 4000 元 / 月；曾讨论过 40 岁时约 200 万元的目标。

上述信息只是可修改的背景与规划示例，40 岁和 200 万元都不能写死。

长期目标页面至少支持：

- 当前资产。
- 目标资产。
- 完成比例。
- 剩余时间。

如果用户同时设置长期收益率规划假设和年度新增投入假设，系统可以生成规划路径，并显示以下路径状态：

- `AHEAD`。
- `ON_TRACK`。
- `BEHIND`。
- `NOT_EVALUATED`。

如果规划所需关键参数缺失，必须显示 `NOT_EVALUATED`。规划路径基于用户设置的假设，不允许伪造精确预测。

长期目标路径状态与投资风险 `GREEN` / `YELLOW` / `RED` 永久分离。长期目标落后不得自动导致提高投资风险的建议。

## 12. 历史体系

不保存完整交易流水。保留月度快照、半年再平衡报告和年度报告。

历史内容重点包括：

- 总资产。
- 四类资产权重。
- 股票内部权重。
- 债券 YTM。
- 债券久期。
- DV01。
- 黄金状态。
- 现金状态。
- 风险状态。
- 数据状态。
- 长期目标进度。
- 当时生效的策略参数版本。

历史月度快照默认不可直接覆盖，错误修正采用 correction / amendment 方式，保存原值、新值和修改时间，可选保存更正原因。历史报告不能被新策略参数重新改写。

## 13. 绩效展示

允许展示当前成本、当前市值、浮动盈亏、浮动收益率和总资产历史变化。

不展示 XIRR，也不展示需要完整交易流水才能准确计算的组合年化收益率。

总资产增长不能直接称为“投资收益”。

## 14. 前端导航与视觉方向

已确认第一版主要导航为：

1. 总览。
2. 股票。
3. 债券。
4. 黄金。
5. 现金。
6. 策略设置。
7. 风险提示。
8. 历史报告。
9. 系统设置。

不建立“数据记录”独立页面。

已确认使用简洁现代的金融看板风格：左侧导航、浅色主内容区域和卡片式布局，强调状态、风险、目标与偏离，不做交易终端风格。

这些内容只记录已确认的产品方向，当前不创建前端实现。

## 15. 公开数据与运行边界

公开市场数据的正常运行模式是按配置自动刷新，必须标记来源和数据日期。旧数据不能伪装成最新数据；账户事实的人工确认规则保持独立。

获取困难、来源不稳定、业务价值低的数据可以不展示。数据可靠性优先于页面指标数量。

所有投资策略参数必须可配置，不允许硬编码。

生产系统未来部署到服务器，必须能够在 Codex Desktop 不运行时独立工作。Codex Desktop 只用于开发、测试、维护和部署，未来用于每周远程维护。

### 15.1 当前有界来源准入

基金与债券来源的 V1 准入问题是：在当前已知访问 / 使用条件下，来源现在能否满足当前系统的有界用途，并通过可替换、失败安全的集成使用。无需证明来源未来永远、一年、十年、百年或任何未定义“长期”持续可用；也不要求 URL、schema 或自动化条件永不变化。

`CURRENT_SOURCE_USE_ADMITTED_FOR_V1` 至少按适用情况要求：来源身份已知；当前可用于指定有界目的；当前已知条款没有明确禁止该用途；无需绕过认证 / 访问控制；当前可获取并验证必需数据；记录 provenance；失败 fail closed；失败刷新不破坏最后有效 snapshot；集成位于可替换 adapter 后；自动刷新可配置；来源失败可呈现 stale / unavailable；未来来源变化作为维护事件处理。该工程准入结论不等于来源明示许可证据，不把用户决定写成来源授予许可。

后续权威来源若明确禁止拟议用途：停止受影响 adapter / 用途 → 保留最后有效 snapshot → 标记来源 unavailable / 数据 stale → 替换来源或取得新的有效授权。不得因过去已准入而继续。ChinaBond 仍为 `USER_ACCEPTED_BOUNDED_NONCOMMERCIAL_USE / RESIDUAL_TERMS_UNCERTAINTY`：个人私有、非商业、不出售、不公开重分发、不提供公共 feed / API、不批量历史采集；其当前安全、schema、预算与业务语义门槛均不放宽。

历史 recurring-use、`NOT_ADMITTED_NOT_IMPLEMENTED` 记录原样保留。新的前瞻准入依据是当前已知条件、有界用途、adapter 控制、可配置 cadence、无当前明确禁止及未来变化 fail closed；不是不可能的无限未来证明。此定义本身不令任何当前来源自动通过。

### 15.2 可替换 adapter 与规范化边界

共同流程为：官方 / 已接受来源 → Source Adapter → transport / access layer → schema / content validation → normalization → staged candidate → atomic versioned snapshot publication → business services。

每个外部来源集成必须可替换，至少表达 `source_id`、`adapter_id`、`adapter_version`、normalized output contract、provenance、validation result、capture / fetch timestamp、适用的 source / business data date 和 failure state。业务服务只依赖规范化领域模型，不直接依赖 HTML selector、具体来源 URL、EID / ChinaBond 页面布局或 adapter / normalization 边界外的来源专属 JSON 字段。

来源失效时保留旧有效 snapshot，替换并验证 adapter 后发布新版本；不通过重写 Strategy / Risk / Rebalance / holdings 业务逻辑完成换源。具体接口与安全边界由 Architecture 冻结，产品合同不放宽现有运输准入。

### 15.3 正常自动刷新与可配置 cadence

正常流程为 configured scheduler / job → source adapter → validation → snapshot publication。基金 SOURCE02 以通过当前字段准入的 CSRC EID adapter 为正式生产路径；现有 WU013 dated NAV 合同独立保留，其他基金 source scope 仍逐项验证；债券采用其已准入 adapter。手工 / operator 工具可用于维护或测试，但不是正常投资操作必需步骤，客户工作流不得依赖手动刷新。

实际 cadence 是运行配置，初始保守，独立于投资策略 / 再平衡周期与业务 freshness 阈值；无需在 V1 前预测最终最优频率。运行后依来源更新频率、成功率、latency、403 / 412 / 429 / 503、timeout、数据变化、新鲜度、再平衡价值及资源消耗实证调整。正常 cadence 在冻结安全上限内调整属于运维配置，不需 Product baseline 变更；改变冻结硬上限仍按相应治理处理。既有 ChinaBond 08:00–19:00、每小时最多 1 opportunity / 每日最多 12 的上限及更严格 backoff / host / source 限制继续有效，是 ceiling 而非 target，实际频率可更低；具体 Option A 预算合同仍由冻结 Architecture 约束。

本波只冻结正常自动刷新架构；scheduler 与 destructive cleanup 继续 `DISABLED`，不激活生产任务或真实 quote collection。

### 15.4 Snapshot-first 与历史

成功刷新：validated candidate → atomic publication → 新 immutable snapshot version。失败刷新不覆盖最后有效 snapshot；保留旧版本及真实日期，按适用范围标记 `STALE`、`SOURCE_UNAVAILABLE`、`PARTIAL`、`MISSING`、`CONFLICT` 或依赖结果 `NOT_EVALUATED`，不把这些概念混为投资风险等级。缺失 / 失败新数据不等于零，也不等于有效当前数据。

历史快照 / 报告继续使用当时数据、当时 StrategyVersion 与当时数据状态；后续来源刷新不得静默重写旧历史，更正仅追加版本 / amendment。最后有效 snapshot 保留不取消其真实陈旧状态，也不豁免原有完整性、retention / pin / BodyStore 保护。

### 15.5 自动刷新可观察性

后续 runtime 至少支持 last successful refresh、last attempted refresh、适用 source data date、`fetched_at`、success / failure、failure category、response latency、可安全判定时的 changed / unchanged、stale state、当前 adapter / version。访问成功、重抓旧数据和取得新有效数据要区分。不得记录凭证、auth tokens、金融 Cookie 或来源合同禁止的敏感 raw 字段；本波不虚构运行观察值。

### 15.6 机器维护架构

正式维护 artifact 为 [MACHINE-MAINTENANCE-ARCHITECTURE.md](architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md) 与 [YAML](architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml)，包含系统 / 代码模块及依赖 / 领域模型 / 来源与 adapter / 数据流与 freshness / snapshot 与存储 / scheduler / config / tests / failure-recovery / deployment / change workflow，并明确实际、计划、未知状态，不保存 secret。

该 artifact 随实质架构 / runtime topology 变化更新；当前合同可以记录显式 TBD。服务器部署前必须根据届时 exact integrated main 与最终部署拓扑重新 reconcile，完成 code-map / module / path、source-adapter registry、scheduler / config、deployment-topology 验证，通过 fresh 独立架构 / 安全 / 可维护性审查且零实质问题，并 `FROZEN / PUBLISHED`。维护架构实质过时则部署 readiness 失败；此条件不替代任何原 Gate 或独立服务器授权，见 [产品硬边界](PRODUCT_BOUNDARIES.md#machine-maintenance-pre-deployment-requirement)。

## 16. 初始冻结阶段记录（历史）

当前阶段只建立最小文档基线，不创建业务代码、数据库 schema、migration、API、自动采集器、前端实现、Docker 部署、CI/CD、自动交易能力或金融账户连接能力。

不选择具体后端框架、前端框架、数据库结构或部署技术。

下一步将修正后的业务基线提交交给 GPT 独立冻结审查。在 GPT 明确冻结业务基线之前，不开始架构设计或实现。

## 17. 本次治理冻结范围

当前以 authoritative starting main `508e325425c84b046af25fc1543e0a10cd9e658f` 开始本次 docs-only 治理冻结。SOURCE-02 仍 `NOT_PASS`：完整官方 QDII / 精确目标 / 所需份额总数及当前事实缺口不因新准入定义消失；SOURCE-05 仍 `NOT_PASS`，transport / BodyStore `NOT_ADMITTED`，10 个 `REQUIRED_BLOCKING`、正常发布 cycles=0、`TIME_ONLY_UNZONED` 保留。旧三个 STOP transport root、FAIL 与 review 原样保留，本波不建新 root、不探测来源、不实施 WU-014 / 016 / 017 / 020。发布后停止并返回，下一波实施须基于新冻结规则另行继续；既有 Release / Deployment / Gate8 / Gate9 与服务器授权状态不升级。
