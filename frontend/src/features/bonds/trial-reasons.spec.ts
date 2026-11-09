import { describe, expect, it } from 'vitest'
import { trialReason } from './trial-reasons'
describe('bond trial recovery explanations', () => {
  it('keeps the affected bond identity and explains missing contract evidence', () => {
    expect(trialReason('CAPTURED_CONTRACT_MISSING:250420')).toBe('250420：当前持仓缺少已捕获的债券合同，请由维护者核对合同资料后等待新估值。')
  })
  it('explains missing settlement dates and does not expose unknown codes as instructions', () => {
    expect(trialReason('SETTLEMENT_DATE_MISSING')).toContain('结算日期')
    expect(trialReason('UNRECOGNISED_CODE')).not.toContain('UNRECOGNISED_CODE')
  })
  it('keeps a bare missing bond code and explains stale capture conflicts', () => {
    expect(trialReason('250420')).toContain('250420：缺少同日有效报价或完整合同')
    expect(trialReason('ACTUAL_HOLDINGS_AHEAD_OF_CAPTURE')).toContain('持仓已更新')
    expect(trialReason('CONTRACT_CHANGED:250420')).toContain('250420：合同资料已变化')
  })
})
