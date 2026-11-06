# Fund Report Collection Frequency Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现已确认报告检查频率的纯时间策略，为后续收益对比采集接入提供可验证的时间判定。

**Architecture:** 延续现有 `backend/pam/jobs/collection_schedule.py` 的UTC接口和上海时区换算惯例，在独立纯函数中处理报告期完成状态和自然日窗口。本计划不登记实际JobDefinition，不改变既有封存运行清单；真实接入由收益对比采集的实施与现场验收负责。

**Tech Stack:** Python标准库datetime、zoneinfo；pytest。

**Spec:** `docs/superpowers/specs/2026-11-06-fund-report-collection-design.md`

## Global Constraints

- 时区 `Asia/Shanghai`，检查时间每日/每周日20:00；对外返回UTC。
- 季度窗口：1、4、7、10月20日至月底；年度窗口：3月25日至4月5日，均含首尾。
- 自然日含周末；所需资料完整且已接受后降为周检；同槽去重。
- 只使用现有依赖；不进行全量测试；不操作运行库、服务器、来源额度或试运行截止。

## Review Focus

- 20日与月底、3月25日及4月5日边界不能漏掉或多出一轮。
- 中国时区的周日不能按UTC日期误判；不得受运行电脑时区影响。
- 窗口内已完成的报告期必须降为周检，缺项或口径冲突不得视为完成。
- 周检与日检重合只产生一个检查槽。
- 无时区/非UTC输入及错误资料类型应显式报错，不能静默套用另一种频率。

### Task 1: 报告检查时间策略

**Files:**
- Create: `backend/pam/jobs/report_collection_schedule.py`
- Test: `backend/tests/unit/test_report_collection_schedule.py`
- Reference: `backend/pam/jobs/collection_schedule.py`

**Interfaces:**
- Consumes: UTC aware `datetime`、`report_kind: Literal['QUARTERLY','ANNUAL']`、`period_complete: bool`；完成标记由后续持久化采集组件提供，本模块不得自行把缺项设为完成。
- Produces: `report_check_due(at: datetime, *, report_kind: str, period_complete: bool) -> bool`，仅对精确的计划时刻返回真。
- Produces: `next_report_check(after: datetime, *, report_kind: str, period_complete: bool) -> datetime`，返回大于等于after的下一个UTC计划时刻；与既有next_slot采用相同含边界语义。

- [ ] 写有限单元测试：季度各月19日不进入日检、20日和月底进入、次月1日退出；年度3月24/25日、4月5/6日边界；周日作为窗口外回退。
- [ ] 测试具体UTC值：未完成季度的2026-10-20 20:00上海对应2026-10-20 12:00Z；2026-11-08周日20:00对应12:00Z；20:00:01不是新槽，next查询跳到下一计划时刻。
- [ ] 测试已完成降频：2026-10-20不日检、10月25日周日仍检查；窗口内周日仅一个槽；相同now输入结果一致。
- [ ] 测试无时区、非UTC、错误report_kind及非bool完成标记被拒绝。
- [ ] 在 `backend` 目录执行 `python -m pytest tests/unit/test_report_collection_schedule.py -q`，先确认缺实现导致失败。
- [ ] 实现上述两个纯函数，复用 `pam.core.values.require_utc`；不导入数据库、网络或作业注册模块。
- [ ] 重跑同一有限测试并检查通过；运行既有 `tests/unit/test_collection_schedule.py` 确认现有排期保持。
- [ ] 检查git差异只包含本模块、其有限测试及对应文档，再单独提交频率策略变更；不得夹带现有诊断文件。

## 后续实际接入验收

完成纯策略不等于采集任务上线。后续收益对比采集接入必须证明：唯一scheduler调用本策略；复用目录响应和来源限流；按报告期/版本持久化去重；只对新版本下载及重算；失败等下一轮；缺项和QQQM口径冲突仍可见。现场按实际运行身份、写集、额度及停止条件审查，不重放旧部署命令。

## 自查

上述5类边界均落在Task 1有限测试。文件、函数签名和时区语义一致；没有将待核准QQQM收益或待实施服务器接入计为完成。

状态：计划已记录，尚未执行代码实现或服务器接入。
