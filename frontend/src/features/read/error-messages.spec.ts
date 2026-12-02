import { describe, expect, it } from 'vitest'
import { ApiClient, ApiError } from '../../api/client'
import { formatError } from './error-messages'

describe('business error messages', () => {
  it.each([
    { code: 'CASHFLOW_DATE_BEFORE_LATEST', request_id: 'request-1', details: { latest_date: '2026-12-02' } },
    { error: { code: 'CASHFLOW_DATE_BEFORE_LATEST', request_id: 'request-1', details: { latest_date: '2026-12-02' } } },
    { error: { code: 'CASHFLOW_DATE_BEFORE_LATEST', details: { latest_date: '2026-12-02' } },
      request_id: 'request-1', details: { latest_date: '2026-11-30' } },
  ])('preserves details in the error response', async body => {
    const client = new ApiClient(async () => new Response(JSON.stringify(body), { status: 409 }))
    await expect(client.request('/api/v1/cash/')).rejects.toMatchObject({
      code: 'CASHFLOW_DATE_BEFORE_LATEST', requestId: 'request-1', details: { latest_date: '2026-12-02' },
    })
  })

  it.each([
    [409, 'CASHFLOW_DATE_BEFORE_LATEST', { latest_date: '2026-12-02', submitted_date: '2026-12-01' },
      '最近记录日期 2026-12-02，提交日期 2026-12-01', '核对余额记录与实际业务日期'],
    [400, 'INVALID_FINANCIAL_STATE', { field: 'liabilities.principal_minor' },
      '剩余本金', '核对资料日期及合同还款计划'],
    [409, 'INSUFFICIENT_SETTLEMENT_CASH', { available_amount: '0.00', required_amount: '123.45', balance_scope: 'cash_account' },
      '可用金额 0.00 元，应付金额 123.45 元', '核对余额'],
    [409, 'LIABILITY_INSTALLMENT_OUT_OF_SEQUENCE', { expected_installment: 2, submitted_installment: 3 },
      '应确认第 2 期，本次提交第 3 期', '刷新还款计划'],
    [409, 'LIABILITY_INSTALLMENT_OUT_OF_SEQUENCE', { expected_installment: null, submitted_installment: 3 },
      '还款计划中已无待确认期次', '刷新还款计划'],
    [409, 'INVALID_CASHFLOW_TRANSITION', { reason: 'SALARY_BASELINE_REQUIRED', period: '2026-12' },
      '2026-12', '先校对入账前余额'],
  ] as const)('explains %s %s with business details and an action', (status, code, details, reason, action) => {
    const message = formatError(new ApiError(status, code, null, details))
    expect(message).toContain(reason)
    expect(message).toContain(action)
    expect(message).not.toContain('服务暂时不可用')
    expect(message).not.toContain(code)
  })

  it('distinguishes unknown validation and conflict errors from service or network failures', () => {
    expect(formatError(new ApiError(400, 'NEW_CODE'))).toContain('请核对')
    expect(formatError(new ApiError(409, 'NEW_CODE'))).toContain('请重新读取')
    expect(formatError(new ApiError(400, 'INVALID_RESPONSE'))).not.toContain('服务暂时不可用')
    expect(formatError(new ApiError(503, 'NEW_CODE'))).toContain('服务暂时不可用')
    expect(formatError(new TypeError('Network unreachable'))).toContain('网络')
  })
})
