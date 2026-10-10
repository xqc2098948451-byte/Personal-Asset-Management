# Codex / Agent 维护规则

本文件约束 `docs/investment-framework/` 目录内的后续维护。

## 目标

这里是长期投资研究知识库，不是一次性报告。

以后用户提出新的投资观点、宏观判断、AI 产业观察或历史类比时，应优先：

1. 判断它属于事实、推论、假设还是投资规则；
2. 将其加入最合适的文件；
3. 保留原有观点，不用新观点无痕覆盖旧判断；
4. 对发生变化的判断记录日期和变化原因。

## 内容分类

### 事实
必须尽量附：
- 日期；
- 数据口径；
- 来源；
- 是否需要更新。

### 推论
明确写出：
- 依据；
- 推导链条；
- 可能失效的条件。

### 假设
列入“待验证”，不能写成确定事实。

### 投资规则
只有在已经形成稳定原则时写入 01-investment-philosophy.md。

## 修改规则

- 新增重大观点时同步更新 README 索引（如果增加新文件）。
- 当前阶段性判断优先更新 05-current-theses.md。
- 风险指标更新 04-risk-monitoring.md。
- AI 技术/应用范式更新 02-ai-development-cycle.md。
- AI 融资、CapEx、债务和宏观传导更新 03-ai-financial-cycle.md。
- 不删除历史上已经形成的重要观点；如果推翻，增加“修订记录”说明。
- 不为了追求一致性而隐藏矛盾；投资研究需要保留观点演化。

## 推荐新增格式

```markdown
### YYYY-MM-DD｜观点标题

**类型**：事实 / 推论 / 假设 / 规则

**观点**
...

**依据**
...

**可能失效条件**
...

**需要跟踪的数据**
...
```

## 研究原则

- 区分产业价值和资产价格。
- 区分行业增长和股东回报。
- 区分估值泡沫、CapEx 泡沫和信用泡沫。
- 优先研究资产负债表、融资结构和现金流，而不是只看叙事。
- 不把“危机一定发生”写成可预测具体时间的结论。
- 对宏观和市场数据注明日期，避免把旧数据当成当前状态。
- 对重要历史类比寻找反例，避免只做确认性分析。
- 永远优先考虑 ruin risk（永久退出风险）。

## 用户后续口令的默认处理

当用户说类似：
- “把这个加到投资框架里”
- “记录一下这个观点”
- “更新 AI 周期判断”
- “把今天的结论保存下来”

默认在本目录更新对应文件，并提交 Git commit。

推荐 commit message：
```
docs(investment): update <topic>
```

## 产品需求权威隔离

`docs/investment-framework/**` 属于 `EVOLVING_RESEARCH_KNOWLEDGE_BASE`，不是 `PRODUCT_REQUIREMENTS_AUTHORITY`，不属于 `PRODUCT_BASELINE_V1`。现有研究内容继续按本文件的研究维护规则独立演进。

研究更新不得自动修改：

- product baseline
- frontend baseline
- asset allocation targets
- risk thresholds
- business rules
- strategy defaults

需要将研究结论转为产品规则时，必须走 [PROJECT_GOVERNANCE.md 的 Baseline Change Request](../PROJECT_GOVERNANCE.md#gov-03-baseline-change-process)，明确旧规则、新规则和原因，独立 docs-only 变更，获得用户明确批准和 GPT 独立复核，并提升 baseline version。研究 commit 本身不授予产品变更、架构、实现或部署权限。
