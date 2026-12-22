import { sameChannelRule, type ChannelRule } from './purchase-limit'
import { ApiError } from '../../api/client'
import { pagination, readEnvelope, sameRun } from '../read/contracts'
import { record } from '../read/decode'
import type { ReadTransport } from '../read/resource'
import { poolData, type poolMember } from './contracts'

/** Read all source pages before applying a browser-only filter. */
export async function readPool(client: ReadTransport, selectedBucket: string) {
  async function readPage(offset: number) {
    const raw = await client.request(`/api/v1/equity/fund-pool/?bucket=${selectedBucket}&limit=100&offset=${offset}`)
    const page = { ...readEnvelope(raw, 'asset-read-v1', poolData), pagination: pagination(record(raw).pagination) }
    if (page.pagination.offset !== offset || page.pagination.limit < 1 || page.pagination.limit > 100
      || page.pagination.count < 0 || page.pagination.count > 1000
      || page.data.members.length > page.pagination.count - offset) throw new ApiError(0, 'INVALID_RESPONSE')
    return page
  }
  const first = await readPage(0), members = [...first.data.members]
  let pages = 1
  const sourceIdentity = (page: typeof first) => JSON.stringify([page.data.snapshot_version, page.data.manifest_hash,
    page.data.constraint_source?.snapshot_version, page.data.constraint_source?.manifest_hash])
  while (members.length < first.pagination.count) {
    if (pages++ >= 20) throw new ApiError(0, 'INVALID_RESPONSE')
    const next = await readPage(members.length)
    sameRun(first, next)
    if (!next.data.members.length || next.pagination.count !== first.pagination.count
      || sourceIdentity(next) !== sourceIdentity(first)) throw new ApiError(0, 'INCONSISTENT_RUN')
    members.push(...next.data.members)
  }
  if (new Set(members.map(row => row.share_code)).size !== members.length) throw new ApiError(0, 'INVALID_RESPONSE')
  return { ...first, data: { ...first.data, members: members.filter(row => row.currency === 'CNY') }, selectedBucket }
}

export function filterPool(members: ReturnType<typeof poolMember>[], status: string, channel = 'ALL') {
  return members.filter(row => matchesPurchase(row, status, channel))
}

export function matchesPurchase(
  row: { purchase_status: string | null; channels?: { direct: ChannelRule; agent: ChannelRule } | null
    purchaseEffects?: string[]; directSuspended?: boolean; split?: boolean },
  status: string, channel = 'ALL',
) {
  const { channels } = row
  if (channel === 'DIRECT_SUSPENDED' && !(channels ? channels.direct.status === 'SUSPENDED' : row.directSuspended)) return false
  if (channel === 'SPLIT' && !(channels ? !sameChannelRule(channels.direct, channels.agent) : row.split)) return false
  if (row.purchaseEffects?.includes(status)) return true
  if (status === 'ALL') return true
  const normalize = (value: string | null | undefined) => (['OPEN', 'LIMITED', 'SUSPENDED'].includes(value ?? '') ? value : 'UNKNOWN')
  if (row.channels) {
    return normalize(row.channels.direct.status) === status || normalize(row.channels.agent.status) === status
  }
  return normalize(row.purchase_status) === status
}
