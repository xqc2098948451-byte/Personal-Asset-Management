import { reactive } from 'vue'
import type { Direction, LineageEntity, EntityType, Hops } from './monitor-topology'

export function useMonitorSelection() {
  const selection = reactive({
    direction: 'both' as Direction, locateSequence: 0, branch: null as string | null,
    range: 'current', cursorAt: null as string | null,
    entityType: null as EntityType | null, entityId: null as string | null,
    lane: null as string | null, jobKey: null as string | null,
    sourceIdentifier: null as string | null, runId: null as string | null, hops: 'full' as Hops,
  })
  function selectEntity(node?: LineageEntity, lane?: string, branch?: string) {
    selection.locateSequence++
    selection.branch = branch ?? (node?.type === 'dataset' ? node.id.slice(8) :
      lane && lane === selection.lane ? selection.branch : null)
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
