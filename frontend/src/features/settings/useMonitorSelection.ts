import { reactive } from 'vue'
import type { Entity, EntityType, Hops } from './monitor-topology'

export function useMonitorSelection() {
  const selection = reactive({
    range: 'current', cursorAt: null as string | null,
    entityType: null as EntityType | null, entityId: null as string | null,
    lane: null as string | null, jobKey: null as string | null,
    sourceIdentifier: null as string | null, runId: null as string | null, hops: 'full' as Hops,
  })
  function selectEntity(node?: Entity, lane?: string) {
    selection.entityType = node?.type ?? null
    selection.entityId = node?.id ?? null
    selection.lane = lane ?? (node?.lanes.length === 1 ? node.lanes[0] : null)
    selection.jobKey = node?.jobKey ?? null
    selection.sourceIdentifier = node?.sourceIdentifier ?? null
    selection.runId = null
  }
  return { selection, selectEntity }
}

export type MonitorSelection = ReturnType<typeof useMonitorSelection>['selection']
