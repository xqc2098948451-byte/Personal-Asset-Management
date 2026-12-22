import { computed, watch } from 'vue'
import { channelLabel, purchaseLimit } from '../equity/purchase-limit'
import { useResource, type ReadTransport } from './resource'

export type NoticeEvent = {
  operation: string; effect: string; effective_date: string; end_date: string | null
  limit: string | null; inclusive: boolean | null; channel: string; customer: string
  aggregation: string | null; aggregation_codes?: string[] | null; notes?: Record<string, unknown>
  document_id: string; published_on: string
}
type Share = {
  code: string; check_status: string; reason: string | null; checked_at: string | null; events: NoticeEvent[]
}
type Monitor = { schema_version: string; data: { shares: Share[] } }

const statuses: Record<string, string> = {
  OPEN: '正常申购', LIMITED: '限额申购', SUSPENDED: '暂停申购', UNKNOWN: '待核验',
}
const operations: Record<string, string> = { PURCHASE: '申购', DCA: '定投', TRANSFER_IN: '转换转入' }
const effects: Record<string, string> = {
  OPEN: '公告开放', LIMITED: '限额', SUSPENDED: '暂停', LIMIT_REMOVED: '该项限额已解除', CONFLICT: '公告冲突，待核验',
}
const reasons: Record<string, string> = {
  OFFICIAL_NOTICE_PENDING: '有公告待核验', NO_EFFECTIVE_PERSONAL_NOTICE: '未核实当前个人申购公告',
  EID_SHARE_IDENTITY_UNVERIFIED: '基金官方份额身份待核验',
}
const checks: Record<string, string> = {
  IN_PROGRESS: '检查进行中', CHECK_FAILED: '上次检查未完成',
  CHECK_STALE: '本日尚未检查', CHECKED_WITH_PENDING_DOCUMENTS: '有公告未核实',
}
function limitAmount(event: NoticeEvent) {
  if (event.limit === null) return null
  const [whole, fraction] = event.limit.split('.')
  return whole!.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (fraction ? '.' + fraction : '')
}

export function noticeText(event: NoticeEvent) {
  return [operations[event.operation], effects[event.effect],
    event.aggregation === 'DAILY_ACCOUNT_SHARE' ? '单账户单份额每日累计' : null,
    event.limit === null ? null : `${limitAmount(event)} 元${event.inclusive ? '（含）' : ''}`,
    event.customer === 'PERSONAL' ? '个人投资者' : null,
    channelLabel(event.channel),
    event.aggregation_codes && event.aggregation_codes.length > 1 ? `份额 ${event.aggregation_codes.join('、')} 合并计算` : null,
    `${event.effective_date} 生效${event.end_date ? '，至 ' + event.end_date : ''}`].filter(Boolean).join(' · ')
}

function ruleText(event: NoticeEvent, code: string) {
  if (event.effect === 'OPEN') return event.channel === 'ALL' ? '不限额' : '正常申购'
  if (event.effect !== 'LIMITED') return statuses[event.effect] ?? '待核验'
  const separate = event.aggregation === 'DAILY_ACCOUNT_SHARE'
  return purchaseLimit({
    limit_text: limitAmount(event), limit_unit: 'CURRENCY_AMOUNT', currency: 'CNY',
    scope: separate || event.aggregation === 'DAILY_ACCOUNT_COMBINED' ? 'DAILY_SINGLE_ACCOUNT_AGGREGATE' : null,
    threshold_inclusive: event.inclusive, aggregation_codes: event.aggregation_codes ?? (separate ? [code] : null),
    notes: event.notes,
  })
}

export function presentation(share?: Share) {
  const events = share?.events ?? []
  const purchase = events.filter(event => event.operation === 'PURCHASE' && event.customer !== 'INSTITUTION')
  const restrictions = purchase.filter(event => event.effect !== 'LIMIT_REMOVED' && event.effect !== 'OPEN')
  const rules = purchase.filter(event => event.effect !== 'LIMIT_REMOVED'
    && (event.effect !== 'OPEN' || !restrictions.some(rule => rule.channel === event.channel)))
  const verified = share?.check_status === 'CHECKED' && !share.reason
  const usable = verified && rules.length > 0 && rules.every(event => ['OPEN', 'LIMITED', 'SUSPENDED'].includes(event.effect))
  const effects = ['SUSPENDED', 'LIMITED', 'OPEN'].filter(effect => rules.some(event => event.effect === effect))
  const status = usable ? effects[0]! : 'UNKNOWN'
  const lines = new Map<string, string[]>()
  if (usable) {
    for (const event of rules) {
      const label = channelLabel(event.channel) || (event.channel === 'ALL' ? '全渠道' : '渠道待核验')
      const text = event.effect === 'OPEN' && restrictions.length ? '正常申购' : ruleText(event, share.code)
      const details = lines.get(label) ?? []
      if (!details.includes(text)) details.push(text)
      lines.set(label, details)
    }
  }
  const split = lines.size > 1 || lines.size === 1 && !lines.has('全渠道')
  const channelLines = split ? Array.from(lines, ([label, details]) => ({ label, text: details.join('；') })) : undefined
  const removed = verified && !rules.length && purchase.length > 0
  const limit = channelLines?.map(line => `${line.label} · ${line.text}`).join('；')
    ?? (status === 'SUSPENDED' && rules.length === 1 ? '暂停期间不可申购' : lines.get('全渠道')?.join('；')) ?? (removed ? '该项限额已解除' : '限额未提供')
  return { purchase_status: status, purchaseEffects: usable ? effects : [],
    directSuspended: usable && rules.some(rule => rule.effect === 'SUSPENDED'
      && ['MANAGER_OWN_DIRECT', 'DIRECT_COUNTER', 'DIRECT_ONLINE'].includes(rule.channel)),
    split, cell: {
    status: usable ? effects.map(effect => statuses[effect]).join(' / ') : statuses.UNKNOWN!, limit, channelLines,
    checkedAt: share?.checked_at, checkNote: share ? checks[share.check_status] : undefined, events,
    reason: share?.reason ? reasons[share.reason] ?? '有公告待核验' : undefined,
  } }
}

export function usePurchaseMonitor(client: ReadTransport, pool: 'equity' | 'gold', active: () => boolean) {
  const state = useResource(async () => {
    const response = await client.request<Monitor>(`/api/v1/fund-purchase-monitor/?pool=${pool}`)
    if (response.schema_version !== 'purchase-monitor-v1' || !Array.isArray(response.data?.shares)) {
      throw new TypeError('Invalid purchase notice read contract')
    }
    return response.data.shares
  }, { key: `fund-purchase-monitor:${pool}`, transport: client }, { immediate: false })
  const byCode = computed(() => new Map(state.value.value?.map(share => [share.code, presentation(share)])))
  const unknown = presentation()
  const get = (code: string) => byCode.value.get(code) ?? unknown
  function refresh() {
    if (active() && !state.busy.value) return state.refresh()
  }
  watch(active, visible => {
    const lastRead = Date.parse(state.receivedAt.value ?? '')
    if (visible && (!state.value.value || state.error.value || Date.now() - lastRead >= 30_000)) void refresh()
  }, { immediate: true })
  return { state, get, refresh }
}
