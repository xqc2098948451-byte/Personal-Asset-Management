import { label } from '../read/format'

type Limit = { limit_text: string | null; limit_unit: string | null; currency: string;
  channel?: string | null; scope?: string | null; threshold_inclusive?: boolean | null;
  aggregation_codes?: string[] | null; notes?: Record<string, unknown> | null }

export type ChannelRule = Omit<Limit, 'currency'> & { status: string | null; reason?: string | null }
export type ChannelLine = { label: string; text: string }

function extraNoteText(notes?: Record<string, unknown> | null): string[] {
  if (!notes) return []
  const extras: string[] = []
  const poolOut = notes.out_of_pool_aggregation_codes
  if (Array.isArray(poolOut) && poolOut.length) extras.push(`含池外份额 ${poolOut.join('、')}`)
  if (notes.purchase_channel === 'DIRECT_ONLINE') extras.push('仅直销电子平台申购，直销柜台及定投暂停')
  if (notes.dca_status === 'SUSPENDED' && notes.purchase_channel !== 'DIRECT_ONLINE') extras.push('定投暂停')
  return extras
}

export function channelLabel(channel?: string | null): string {
  switch (channel) {
    case 'MANAGER_OWN_DIRECT': return '直销'
    case 'OTHER': return '代销'
    case 'DIRECT_ONLINE': return '网上直销'
    case 'DIRECT_COUNTER': return '直销柜台'
    default: return ''
  }
}

/** Display the disclosed amount without assuming its period or converting currency. */
export function purchaseLimit(row: Limit): string {
  const value = row.limit_text?.trim()
  if (!value) return '限额未提供'
  if (row.limit_unit !== 'CURRENCY_AMOUNT') return `申购限额：${value}（单位未确认）`
  const unit = ({ CNY: '元（人民币）', USD: '美元' } as Record<string, string>)[row.currency]
  const relation = row.threshold_inclusive === false ? '小于' : row.threshold_inclusive === true ? '不超过' : ''
  const period = row.scope === 'DAILY_SINGLE_ACCOUNT_AGGREGATE' ? '单日单个基金账户累计' : ''
  const channel = channelLabel(row.channel) ? `${channelLabel(row.channel)} · ` : ''
  const aggregation = row.aggregation_codes?.length === 1 ? '；本份额单独计算' : row.aggregation_codes?.length
    ? `；份额 ${row.aggregation_codes.join('、')} 合并计算` : ''
  const extra = extraNoteText(row.notes)
  const suffix = extra.length ? `（${extra.join('；')}）` : ''
  return `${channel}${period}申购限额：${relation}${value}${unit ?? '（币种未确认）'}${aggregation}${suffix}`
}

function statusWord(status: string | null | undefined): string {
  if (status === 'OPEN') return '正常申购'
  return label(status)
}

function formatRuleDetail(rule: ChannelRule, currency: string, { prefixChannel }: { prefixChannel?: string } = {}): string {
  if (rule.status === 'LIMITED') {
    const core = purchaseLimit({ ...rule, currency, channel: null })
    return prefixChannel ? `${prefixChannel}${core}` : core
  }
  const extra = extraNoteText(rule.notes)
  const suffix = extra.length ? `（${extra.join('；')}）` : ''
  if (rule.status === 'SUSPENDED') return `${prefixChannel ?? ''}暂停申购${suffix}`
  if (rule.status === 'OPEN') return `${prefixChannel ?? ''}正常申购${suffix}`
  return `${prefixChannel ?? ''}${statusWord(rule.status)}`
}

export function sameChannelRule(a: ChannelRule, b: ChannelRule): boolean {
  return (a.status ?? null) === (b.status ?? null)
    && (a.limit_text?.trim() ?? null) === (b.limit_text?.trim() ?? null)
    && (a.limit_unit ?? null) === (b.limit_unit ?? null)
    && (a.scope ?? null) === (b.scope ?? null)
    && (a.threshold_inclusive ?? null) === (b.threshold_inclusive ?? null)
    && JSON.stringify(a.aggregation_codes ?? null) === JSON.stringify(b.aggregation_codes ?? null)
    && JSON.stringify(extraNoteText(a.notes)) === JSON.stringify(extraNoteText(b.notes))
}

export function purchasePresentation(row: Limit & {
  purchase_status: string | null; channels?: { direct: ChannelRule; agent: ChannelRule } | null
}): { status: string; limit: string; channelLines?: ChannelLine[] } {
  if (!row.channels) return { status: label(row.purchase_status), limit: purchaseLimit(row) }
  const { direct, agent } = row.channels
  if (sameChannelRule(direct, agent)) {
    return {
      status: statusWord(direct.status),
      limit: formatRuleDetail(direct, row.currency, { prefixChannel: '全渠道 · ' }),
    }
  }
  return {
    status: `${statusWord(direct.status)} / ${statusWord(agent.status)}`,
    limit: '',
    channelLines: [
      { label: '直销', text: direct.status === 'LIMITED' ? `${statusWord(direct.status)} · ${formatRuleDetail(direct, row.currency)}` : formatRuleDetail(direct, row.currency) },
      { label: '代销', text: agent.status === 'LIMITED' ? `${statusWord(agent.status)} · ${formatRuleDetail(agent, row.currency)}` : formatRuleDetail(agent, row.currency) },
    ],
  }
}
