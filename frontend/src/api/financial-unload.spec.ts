import { describe, expect, it } from 'vitest'
import { installFinancialUnload } from './financial-unload'

describe('financial assumption unknown-result unload protection', () => {
  it('warns for income and liability originals that would be lost by a hard refresh', () => {
    for (const key of ['finance-income:synthetic', 'finance-liabilities:synthetic']) {
      const stop = installFinancialUnload(window, () => new Set([key]))
      const event = new Event('beforeunload', { cancelable: true })
      window.dispatchEvent(event)
      expect(event.defaultPrevented).toBe(true)
      stop()
    }
  })
  it('does not change history or normal page-close behavior and removes its listener', () => {
    const keys = new Set(['history-unresolved-correction-v1'])
    const stop = installFinancialUnload(window, () => keys)
    const normal = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(normal)
    expect(normal.defaultPrevented).toBe(false)
    keys.add('finance-income:synthetic')
    stop()
    const removed = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(removed)
    expect(removed.defaultPrevented).toBe(false)
  })
})
