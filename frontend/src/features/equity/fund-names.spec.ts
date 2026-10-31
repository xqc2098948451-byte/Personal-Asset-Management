import sourceData from '../../../../backend/pam/market/data/all-confirmed-funds-v1.json'
import { describe, expect, it } from 'vitest'
import names from './confirmed-fund-names.json'
import { fundName } from './fund-names'

describe('confirmed name display provenance', () => {
  it('matches all 79 frozen share identities and exact official names without inventing share suffixes', () => {
    const source = sourceData as unknown as {
      shares: Record<string, Record<string, string>>
      parents: Record<string, { detail: { fields: { sp_fundName: string }; titles: string[] } }>
    }
    expect(names.source_canonical_sha256).toBe('31e628a7b8f4c2b5c71576736b2dae84db210757e9b8c9b51cdf5093c1159459')
    expect(names.members).toHaveLength(79); expect(new Set(names.members.map(r => r.share_code)).size).toBe(79)
    expect(names.members.filter(r => r.kind === 'SHARE')).toHaveLength(60)
    for (const row of names.members) {
      const share = source.shares[row.share_code], parent = source.parents[row.parent_code]
      for (const key of ['parent_code', 'share_class', 'currency', 'manager_name']) expect(row[key as keyof typeof row]).toBe(share[key])
      expect(row.target_index).toBe(share.target_index === 'SP500' ? 'sp500' : 'nasdaq100')
      if (row.kind === 'PARENT') expect(row.name).toBe(parent.detail.fields.sp_fundName)
      else expect(parent.detail.titles).toContain(`净值日报${row.name}(${row.share_code}) 更多`)
      expect(fundName(row)).toContain(row.name)
    }
  })
  it.each(['share_code', 'parent_code', 'share_class', 'currency', 'manager_name', 'target_index'] as const)('withholds names when %s changes', key => {
    expect(fundName({ ...names.members[0]!, [key]: 'unconfirmed' })).toBe('名称未提供')
  })
})
