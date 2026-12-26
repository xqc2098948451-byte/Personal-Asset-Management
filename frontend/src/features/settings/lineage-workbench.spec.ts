import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { groupNodes, projectEdges, type ClusterId } from './monitor-clusters'
import { createLayoutCache, focusViewport } from './monitor-layout'
import { impactCsv, impactRows } from './monitor-impact'
import { computeFullImpact, focusPath, type LineageEntity, type LineageTopology } from './monitor-topology'
import { useMonitorSelection } from './useMonitorSelection'
import PipelineTopology from './PipelineTopology.vue'

const source = 'source:SOURCE06'
const job = 'job:bond-quote-refresh'
const contract = 'dataset:bond-contract'
const quote = 'dataset:abc-bond'
const sink = 'consumer:valuation'
function fixture(): LineageTopology {
  return {
    nodes: [source, job, contract, quote, sink].map((id): LineageEntity => ({
      id, label: id, type: id.split(':')[0] as LineageEntity['type'], lanes: [], evidence: 'OBSERVED',
      status: id === source ? 'FAILED' : id === quote ? 'HEALTHY' : 'UNKNOWN',
    })),
    edges: [
      { source, target: job, evidence: 'OBSERVED', scope: 'bond_contract' },
      { source: job, target: contract, evidence: 'OBSERVED', scope: 'bond_contract' },
      { source: job, target: quote, evidence: 'OBSERVED', scope: 'bond_quote' },
      { source: contract, target: sink, evidence: 'DECLARED' },
      { source: quote, target: sink, evidence: 'OBSERVED', grade: 'CONSUMPTION_CONFIRMED' },
    ],
  }
}

it('contracts only boundaries and preserves the scoped full-graph inventory and evidence', () => {
  const graph = fixture()
  const impact = computeFullImpact(graph)
  const { clusters, owners } = groupNodes(graph, impact)
  const edges = projectEdges(graph.edges, clusters, new Set(['bond']))
  expect(edges).toHaveLength(1)
  expect(edges[0]).toMatchObject({ source: 'cluster:bond', target: sink, evidence: 'MIXED' })
  expect(clusters.find(g => g.id === 'bond')?.counts).toMatchObject({ DIRECT_FAILURE: 1, POTENTIAL_IMPACT: 2, UNAFFECTED: 1 })
  const path = focusPath(graph, source, 'full')
  const rows = impactRows(graph, source, path, impact, owners)
  expect(rows.map(r => r.node.id)).toEqual([source, job, contract, sink])
  expect(rows.at(-1)).toMatchObject({ badges: ['目录声明'], distance: 3 })
  expect([...path.edges].some(edge => edge.source === quote)).toBe(false)
  for (const prefix of ['=', '+', '-', '@', '\t', '\r', '  =']) {
    const csv = impactCsv([{ ...rows[0], root: prefix + 'root', reason: prefix + 'a,"b"c' }])
    expect(csv).toContain('"\'' + prefix + 'root"')
    expect(csv).toContain('"\'' + prefix + 'a,""b""c"')
  }
})

it('caches geometry across reorder and receipt changes and separates the bond outputs', () => {
  const cache = createLayoutCache()
  const graph = fixture()
  const closed = new Set<ClusterId>()
  const arrange = () => {
    const { clusters } = groupNodes(graph, computeFullImpact(graph))
    return cache(clusters, closed, projectEdges(graph.edges, clusters, closed))
  }
  const layout = arrange()
  const card = layout.cards.get(job)!
  expect(card.ports.get('bond_contract')).not.toEqual(card.ports.get('bond_quote'))
  expect([...layout.paths.values()].some(d => d.includes(' C') && d.includes(' L'))).toBe(true)
  expect(focusViewport({ width: 800, height: 540 }, card).x + card.x + card.w / 2).toBe(400)
  graph.nodes.reverse()
  graph.edges.reverse()
  graph.edges[0].evidence = 'DECLARED'
  graph.nodes[0].status = 'FAILED'
  expect(arrange()).toBe(layout)
  closed.add('bond')
  expect(arrange().cards.has(job)).toBe(false)
})

it('locates a folded entity from the sorted table and applies the observed filter before traversal', async () => {
  const graph = fixture()
  const { selection, selectEntity } = useMonitorSelection()
  selectEntity(graph.nodes[0])
  const wrapper = mount(PipelineTopology, { props: { graph, selection, historical: false, onSelectEntity: selectEntity } })
  const button = (label: string) => wrapper.findAll('button').find(b => b.text() === label)!
  try {
    await wrapper.get('[data-cluster=bond]').trigger('click')
    expect(wrapper.get('[data-evidence=MIXED]').text()).toContain('实测 + 声明')
    await button('影响清单').trigger('click')
    expect(wrapper.findAll('tbody tr')).toHaveLength(4)
    await button('仅实测').trigger('click')
    expect(wrapper.findAll('tbody tr')).toHaveLength(3)
    await wrapper.get('th button').trigger('click')
    expect(wrapper.get('th').attributes('aria-sort')).toBe('ascending')
    await wrapper.get('[aria-label="定位图谱 ' + job + '"]').trigger('click')
    expect(selection.entityId).toBe(job)
    expect(wrapper.get('[data-node-id="' + job + '"]').attributes('aria-pressed')).toBe('true')
    expect(wrapper.get('aside').text()).toContain(job)
    expect(wrapper.findAll('[data-node-id="' + job + '"] [data-port]')).toHaveLength(2)
  } finally { wrapper.unmount() }
})
