import { ApiError, downloadSystemMonitorLineageCsv, fetchSystemMonitorLineage } from '../../api/client'
import { readSystemMonitorLineage } from './contracts'
import { grades, type ImpactRow } from './monitor-impact'
import type { Direction, Hops, LineageEntity } from './monitor-topology'

export type LineageQuery = { root: string; direction: Direction; hops: Hops; observed: boolean }
function params(query: LineageQuery) {
  return new URLSearchParams({ root: query.root, direction: query.direction,
    hops: String(query.hops), observed: query.observed ? '1' : '0' })
}

export function expired(error: unknown) {
  return error instanceof ApiError && error.status === 409 && error.code === 'SNAPSHOT_EXPIRED'
}

export function authorizationFailed(error: unknown) {
  return error instanceof ApiError && (error.status === 401 || error.status === 403 || error.code === 'ACCOUNT_SESSION_CHANGED')
}

export function unavailable(error: unknown) {
  if (authorizationFailed(error)) return false
  return error instanceof TypeError || (error instanceof ApiError && (error.status === 404 || error.code === 'READ_TIMEOUT'))
}

async function readPages(query: LineageQuery, nodes: Map<string, LineageEntity>, active: () => boolean) {
  const search = params(query)
  const rows: ImpactRow[] = []
  const seen = new Set<string>()
  const cursors = new Set<string>()
  let snapshot: string | undefined
  let total: number | undefined
  while (active()) {
    const page = readSystemMonitorLineage(await fetchSystemMonitorLineage(search))
    if (page.root !== query.root || (snapshot && snapshot !== page.snapshot) ||
        (total !== undefined && total !== page.total) || rows.length + page.rows.length > page.total)
      throw new ApiError(0, 'INVALID_RESPONSE')
    snapshot = page.snapshot
    total = page.total
    for (const row of page.rows) {
      const id = row.entity_id
      if (seen.has(id)) throw new ApiError(0, 'INVALID_RESPONSE')
      seen.add(id)
      const local = nodes.get(id)
      const node: LineageEntity = {
        lanes: [], evidence: 'DECLARED', ...local, id, type: row.entity_type,
        label: local && row.label === id.split(':')[1] ? local.label : row.label,
        status: row.raw_status, lastSuccess: row.last_success,
      }
      rows.push({ root: query.root, node, group: row.cluster, level: row.impact_level, reason: row.reason,
        distance: row.hop_distance, direction: row.direction,
        badges: row.evidence_grade.length ? row.evidence_grade.map(g => grades[g]) : ['当前焦点'] })
    }
    if (!page.next_cursor) {
      if (rows.length !== total || !seen.has(query.root)) throw new ApiError(0, 'INVALID_RESPONSE')
      return { query, snapshot, rows }
    }
    if (cursors.has(page.next_cursor) || rows.length === total) throw new ApiError(0, 'INVALID_RESPONSE')
    cursors.add(page.next_cursor)
    search.set('cursor', page.next_cursor)
    search.set('snapshot', snapshot)
  }
}

export async function loadImpact(query: LineageQuery, nodes: Map<string, LineageEntity>,
  active = () => true, retry = true) {
  for (let attempt = 0; attempt <= Number(retry); attempt++) {
    try {
      return await readPages(query, nodes, active)
    } catch (error) {
      // Discard every page from the expired projection before restarting.
      if (unavailable(error)) return
      if (!expired(error) || attempt === Number(retry)) throw error
    }
  }
}

export type ServerImpact = NonNullable<Awaited<ReturnType<typeof readPages>>>
export function exportImpact(view: ServerImpact, rows: ImpactRow[]) {
  const search = params(view.query)
  search.set('snapshot', view.snapshot)
  search.set('ids', rows.map(row => row.node.id).join(','))
  return downloadSystemMonitorLineageCsv(search)
}
