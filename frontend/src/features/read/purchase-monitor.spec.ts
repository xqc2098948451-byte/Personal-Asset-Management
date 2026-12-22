import { expect, it } from 'vitest'
import { noticeText, presentation, type NoticeEvent } from './purchase-monitor'

const open: NoticeEvent = {
  operation: 'PURCHASE', channel: 'OTHER', customer: 'PERSONAL', effect: 'OPEN', limit: null,
  effective_date: '2026-12-01', end_date: null, inclusive: null, document_id: '1',
  aggregation: null, published_on: '2026-12-01',
}
const share = { code: '028258', check_status: 'CHECKED', checked_at: null, reason: null, events: [open] }

it('shows the outlet even when only the agent opens', () => {
  const { cell } = presentation(share)
  expect(cell.limit).toContain('代销')
  expect(cell.limit).not.toContain('不限额')
  const split = presentation({ ...share, events: [
    { ...open, effect: 'SUSPENDED', channel: 'MANAGER_OWN_DIRECT' }, open,
  ] })
  expect(split.purchase_status).toBe('SUSPENDED')
  expect(split.cell.channelLines).toEqual([
    { label: '直销', text: '暂停申购' }, { label: '代销', text: '正常申购' },
  ])
})

it('keeps simultaneous personal aggregate and separate limits', () => {
  const joint = { ...open, channel: 'ALL', effect: 'LIMITED', limit: '5000000', inclusive: false,
    aggregation: 'DAILY_ACCOUNT_COMBINED', aggregation_codes: ['028257', '028258'] }
  const separate = { ...joint, aggregation: 'DAILY_ACCOUNT_SHARE', aggregation_codes: null, limit: '100' }
  const result = presentation({ ...share, events: [joint, separate, { ...open, channel: 'ALL' }] })
  expect(result.purchase_status).toBe('LIMITED')
  expect(result.cell.limit).toContain('028257、028258 合并计算')
  expect(result.cell.limit).toContain('小于100元')
  expect(result.cell.limit).not.toContain('不限额')
  expect(noticeText(joint)).toContain('028257、028258')
})

it.each(['CHECK_FAILED', 'CHECK_STALE', 'CHECKED_WITH_PENDING_DOCUMENTS'])('marks %s as unverified', check_status => {
  const result = presentation({ ...share, check_status, events: [{ ...open, channel: 'ALL' }] })
  expect(result.purchase_status).toBe('UNKNOWN')
  expect(result.cell.limit).not.toContain('不限额')
  expect(result.cell.checkNote).toBeTruthy()
  expect(result.cell.events).toHaveLength(1)
})
