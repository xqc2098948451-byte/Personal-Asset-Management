import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import FundPoolRows from '../features/read/FundPoolRows.vue'
import MetricBadge from './MetricBadge.vue'
import BrandMark from './BrandMark.vue'
import LineIcon from './LineIcon.vue'
import { icons, type IconName } from './icons'

vi.mock('../features/read/compact-asset-layout', () => ({ useCompactAssetLayout: () => true }))

describe('ledger identity', () => {
  it('keeps the mark decorative and scales the same artwork across lockups', async () => {
    const mark = mount(BrandMark)
    expect(mark.attributes()).toMatchObject({ viewBox: '0 0 32 32', width: '24', 'aria-hidden': 'true' })
    const paths = () => mark.findAll('path').map(path => path.attributes('d'))
    const original = paths()
    expect(original).toHaveLength(3)
    await mark.setProps({ variant: 'hero' })
    expect(mark.attributes('height')).toBe('62')
    expect(paths()).toEqual(original)
    await mark.setProps({ size: 20, variant: 'monochrome' })
    expect(mark.attributes('width')).toBe('20')
    expect(mark.get('path').attributes()).toMatchObject({ fill: 'currentColor', 'fill-rule': 'evenodd' })
  })

  it('renders distinct rounded strokes for every registered icon', () => {
    expect(new Set(Object.values(icons)).size).toBe(Object.keys(icons).length)
    for (const name of Object.keys(icons) as IconName[]) {
      const icon = mount(LineIcon, { props: { name } })
      expect(icon.attributes()).toMatchObject({
        viewBox: '0 0 24 24', stroke: 'currentColor', 'stroke-width': '1.75',
        'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true',
      })
      expect(icon.get('path').attributes('d')).toBe(icons[name])
    }
  })

  it.each(['scale', 'vault', 'liability', 'shield', 'calendar'] as const)('keeps %s neutral', name => {
    const badge = mount(MetricBadge, { props: { name } })
    expect(badge.classes()).toEqual(['category-badge', 'tone-neutral'])
    expect(badge.get('path').attributes('d')).toBe(icons[name])
  })

  it.each(['us', 'dividend', 'gold'] as const)('matches the compact %s pool to its asset', variant => {
    const pool = mount(FundPoolRows, { props: {
      variant, feeSort: 'DEFAULT', comparisonSort: 'DEFAULT', comparisonLabel: '比较', emptyText: '空',
      rows: [{ name: '测试', code: '001', fee: '', comparison: '', manager: '', purchase: { status: '', limit: '' } }],
    } })
    const category = variant === 'gold' ? 'gold' : 'equity'
    expect(pool.get(`.tone-${category} path`).attributes('d')).toBe(icons[category])
  })
})
