# UDR-006 — 初始数据更新观察频率

Decision date: `2026-10-13`（Asia/Shanghai）。Authority: 本轮用户 Phase 3 明确决定。Decision: `USER_APPROVED_INITIAL_OBSERVATION_POLICY / PRODUCTION_SCHEDULE_DISABLED`。

## 初始配置与启用前置

对应来源 adapter、SOURCE checkpoint 和前置 WU 实际经审查批准进入生产后，适用 source scope 在应用已配置的 local/business timezone 每日 `08:00` 至 `19:00`（含两端）最多每小时一个采集机会：08、09、10、11、12、13、14、15、16、17、18、19 点，最多 `12 opportunities/day/source scope`。

这是初始观察政策，不是永久通用频率。source scope 应是同一已批准 provider/endpoint/相关 instrument 集合与业务用途，不得按券、worker 或批次拆分规避上限。更低的来源预算、已验证披露窗口、休市规则或 backoff 优先；不要求每个机会都发送请求。应用 timezone 必须明确配置及版本化；不能由主机时区或报价 time-only 值推定业务时区。当前没有启用此 schedule，也没有生产任务配置变更。

禁止 burst retries、并行批量市场爬取或重复收集无关 instrument。仅收集有界相关宇宙；source failure 不产生 retry storm，保持现有 host rate budget、backoff、单实例/coalesce/lease/fencing 与跳过记录。错过机会不补成请求突发。不会在19点窗口外另加“收盘校验”突破12次上限。

## 观察元数据与后续分析

将来的 adapter/runtime 持久化每个机会的 `scheduled_at`、实际请求的 `fetched_at`、可用时已验证的 source business time、response hash、normalized business-fields hash、`changed / unchanged` 和 source status，并绑定 scope、timezone、adapter/parser version 与前次可比记录。无请求、无有效业务字段或不完整源时间时如实记录 unavailable/skip/error；不能为生成 hash/time 补造业务事实。raw hash 变化但规范化业务字段不变应可识别，失败与首次观察不伪装为业务 unchanged。

已有 JobRun/market evidence 基础不等于这些 metadata 已完整实现。实施分别归所属 source adapter 与 WU-020 runtime；本记录只有政策，无迁移或 scheduler 实现。future SOURCE_VALIDATION、current/history/revision/pin 与保留合同继续适用。

有足够真实运行证据后再产出 cadence-analysis report，使用实际更新时间、unchanged-response 比例、业务日期切换与来源发布行为。分析可建议降低频率；不得自动增加超过初始上限，提高频率须单独 review/用户批准。本批没有该运行证据，不产生虚构优化报告。
