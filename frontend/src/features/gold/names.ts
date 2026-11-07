import { inject } from 'vue'
import type { InjectionKey, Ref } from 'vue'
import labels from './code-labels.json'
import type { GoldPool } from './pool'
// Display-only exact candidate identities from gold-otc-scope-v1. No admission or valuation authority.
export const goldLabels = labels as Record<string, { name: string; group: string; share_class: string }>
export const goldMetadata: InjectionKey<Readonly<Ref<GoldPool | null>>> = Symbol('gold-display-metadata')
export function useGoldIdentity() {
  const current = inject(goldMetadata, null)
  return (code: string | null | undefined) => {
    const metadata = current?.value?.rows.find(r => r.code === code)
    const row = metadata ?? goldLabels[code ?? '']
    if (!row) return null
    const groups: Record<string, string> = { domestic_gold: '国内黄金', shanghai_gold: '上海金', gold_qdii: '黄金QDII' }
    return { name: row.name, category: `${groups[row.group]} · ${row.share_class === 'BASE' ? '未分级' : row.share_class + '类'} · 人民币`,
      source: metadata?.profile_source ?? null }
  }
}
