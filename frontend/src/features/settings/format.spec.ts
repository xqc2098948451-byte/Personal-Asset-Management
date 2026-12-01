import { describe, expect, it } from 'vitest'
import { operationalReason, operationalLabel } from './format'

it.each([
  ['UNSUPPORTED_OR_AMBIGUOUS_NOTICE', '公告正文表述暂未匹配现有解析规则，需核对原文并补充规则。'],
  ['NOTICE_CORRECTION_SCOPE_UNVERIFIED', '尚未确认更正公告的适用范围，需核对原文。'],
  ['FX_RESULT_UNVERIFIED', '中间价采集结果尚待核验，继续沿用最近有效汇率。'],
])('describes collection outcome %s', (code, message) => expect(operationalReason(code)).toBe(message))

describe('operational explanation', () => {
  it('names the EID product-summary source clearly', () => {
    expect(operationalLabel('EID_PRODUCT_SUMMARIES')).toBe('基金官方资料概要')
  })
  it.each([
    ['JOB_ERROR', '作业执行失败'], ['DB_LOCKED', '数据库正忙'], ['CALENDAR_UNKNOWN', '交易日历'],
    ['UNBOUND_SOURCE_RECORDS', '未绑定运行策略'], ['SOURCE05_BUDGET_UNAVAILABLE', '预算'],
    ['SOURCE06_REFERENCES_ALREADY_PRESENT', '债券条款'], ['NO_BOUND_POLICY', '刷新策略'],
  ])('explains %s in human language', (code, text) => expect(operationalReason(code)).toContain(text))
  it('explains combined operational and configuration reasons', () => {
    expect(operationalReason('JOB_ERROR; configuration:EXECUTION_POLICY_MISSING')).toBe('作业执行失败，需检查运行记录；执行约束规则未配置')
  })
})
it('does not repeat the same explanation for prefixed and unprefixed reason codes', () => {
  expect(operationalReason('EXECUTION_POLICY_MISSING; current:PURCHASE_CONSTRAINT_MISSING; PURCHASE_CONSTRAINT_MISSING')).toBe('执行约束规则未配置；申购约束证据缺失')
})
it('explains collection execution without claiming completion', () => {
  expect(operationalReason('COLLECTION_RUNNING')).toBe('采集作业正在运行，尚未完成本次覆盖验证')
})
it.each([
  ['COLLECTION_JOB_STATE_UNVERIFIED', '采集作业状态无法验证，需核对运行记录'],
  ['LATEST_COLLECTION_REPORT_UNAVAILABLE', '最新作业尚无匹配的采集回执，无法确认本次覆盖结果'],
])('explains latest execution evidence %s', (code, message) => expect(operationalReason(code)).toBe(message))
it.each(['SOURCE_BUDGET_UNAVAILABLE', 'SOURCE_BUDGET_INTERVAL', 'SOURCE_BUDGET_BACKOFF', 'SOURCE_BUDGET_HOST_BACKOFF'])('explains skip %s without claiming a new capture', code => {
  expect(operationalReason(code)).toContain('未取得新数据')
  expect(operationalReason(code)).not.toContain('尚未提供可显示的解释')
})
