import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { api, ApiClient, ApiError } from '../../api/client'
import { readSystemMonitorLineage } from './contracts'
import { loadImpact } from './lineage-service'
import type { LineageTopology } from './monitor-topology'
import { useMonitorSelection } from './useMonitorSelection'
import PipelineTopology from './PipelineTopology.vue'

const root = 'source:SOURCE06'
const query = { root, direction: 'both', hops: 'full', observed: false } as const
const stale = new ApiError(409, 'SNAPSHOT_EXPIRED')
const snapshot = 'a'.repeat(64)
function envelope(label = '权威来源') {
  return { schema_version: 'system-lineage-v1', data: { root, snapshot, total: 1, next_cursor: null,
    rows: [{ entity_id: root, entity_type: 'source', label, raw_status: 'FAILED', cluster: 'bond', reason: '异常',
      last_success: null, direction: '当前', hop_distance: 0, evidence_grade: [] as string[], impact_level: 'DIRECT_FAILURE' }] } }
}
const bridge = process.env.PAM_LINEAGE_TEST_DIR
if (bridge) it('decodes the serialized Django projection', () => {
  const data = readSystemMonitorLineage(JSON.parse(readFileSync(join(bridge, 'impact.json'), 'utf8')))
  expect(data.rows.find(r => r.entity_id === 'dataset:bond-contract')?.evidence_grade).toEqual(['WINDOW_MATCH'])
  const formal = readSystemMonitorLineage(JSON.parse(readFileSync(join(bridge, 'formal-impact.json'), 'utf8')))
  expect(formal.rows.some(r => r.entity_id === 'consumer:history')).toBe(true)
})

it('revalidates the v1 lineage envelope and accepts CSV only for CSV requests', async () => {
  const path = '/api/v1/system/monitor/lineage/?root=source%3ASOURCE06'
  const headers = { ETag: '"lineage"' }
  const transport = vi.fn().mockResolvedValueOnce(Response.json(envelope(), { headers }))
    .mockResolvedValueOnce(new Response(null, { status: 304, headers }))
    .mockResolvedValueOnce(new Response('a,b', { headers: { 'Content-Type': 'text/csv' } }))
    .mockResolvedValueOnce(new Response('<html/>'))
  const client = new ApiClient(transport)
  await client.request(path)
  expect(readSystemMonitorLineage(await client.request(path)).root).toBe(root)
  expect(transport.mock.calls[1][1].headers['If-None-Match']).toBe(headers.ETag)
  expect(await client.request(path + '&export=csv')).toBeInstanceOf(Blob)
  await expect(client.request(path + '&export=csv')).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
  for (const invalid of [{ evidence_grade: ['RAW'] }, { entity_type: 'dataset' }, { impact_level: 'FAIL' }]) {
    const body = envelope()
    Object.assign(body.data.rows[0], invalid)
    expect(() => readSystemMonitorLineage(body)).toThrow()
  }
})

it('discards partial results, pins the cursor and retries exactly once', async () => {
  const first = envelope('过期记录')
  const request = vi.spyOn(api, 'request')
    .mockResolvedValueOnce({ ...first, data: { ...first.data, total: 2, next_cursor: 'second' } })
    .mockRejectedValueOnce(stale).mockResolvedValueOnce(envelope())
  const result = await loadImpact(query, new Map())
  expect(result?.rows.map(r => r.node.label)).toEqual(['权威来源'])
  expect(request.mock.calls[1][0]).toContain('cursor=second')
  expect(request.mock.calls[1][0]).toContain('snapshot=' + snapshot)
  expect(request.mock.calls[2][0]).toBe(request.mock.calls[0][0])
  request.mockReset().mockRejectedValue(stale)
  await expect(loadImpact(query, new Map())).rejects.toBe(stale)
  expect(request).toHaveBeenCalledTimes(2)
})

function panel(extended: boolean) {
  const graph: LineageTopology = { nodes: [{ id: root, type: 'source', status: 'HEALTHY',
    evidence: 'OBSERVED', label: '本地来源', lanes: [] }], edges: [], clusters: extended ? [] : undefined }
  const { selection } = useMonitorSelection()
  selection.entityId = root
  return mount(PipelineTopology, { props: { graph, selection, historical: false } })
}
function downloads() {
  const createObjectURL = vi.fn(() => 'blob:csv')
  vi.stubGlobal('URL', class extends URL {
    static createObjectURL = createObjectURL
    static revokeObjectURL = vi.fn()
  })
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  return createObjectURL
}
afterEach(() => vi.unstubAllGlobals())

const authFailures = [new ApiError(401, 'AUTH_REQUIRED'), new ApiError(403, 'ACCOUNT_ADMIN_REQUIRED'),
  new ApiError(409, 'ACCOUNT_SESSION_CHANGED')]
it.each(authFailures)('propagates %s after a stale page and blocks local export', async failure => {
  const request = vi.spyOn(api, 'request').mockRejectedValueOnce(stale).mockRejectedValue(failure)
  await expect(loadImpact(query, new Map())).rejects.toBe(failure)
  const blobs = downloads()
  const wrapper = panel(true)
  try {
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toContain('权限')
    const button = wrapper.findAll('button').find(b => b.text() === '导出 CSV')!
    expect(button.attributes('disabled')).toBeDefined()
    await button.trigger('click')
    expect(request).toHaveBeenCalledTimes(3)
    expect(blobs).not.toHaveBeenCalled()
  } finally { wrapper.unmount() }
})

it.each([...authFailures, stale])('aborts CSV on refresh failure %s without exporting stale rows', async failure => {
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce(envelope()).mockRejectedValueOnce(stale)
    .mockRejectedValueOnce(failure)
  const blobs = downloads()
  const wrapper = panel(true)
  try {
    await flushPromises()
    await wrapper.findAll('button').find(b => b.text() === '导出 CSV')!.trigger('click')
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toContain(failure === stale ? '快照' : '权限')
    expect(request).toHaveBeenCalledTimes(3)
    expect(blobs).not.toHaveBeenCalled()
  } finally { wrapper.unmount() }
})

it.each([...authFailures, stale])('rejects a second CSV failure %s after successful refresh', async failure => {
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce(envelope()).mockRejectedValueOnce(stale)
    .mockResolvedValueOnce(envelope('已刷新')).mockRejectedValueOnce(failure)
  const blobs = downloads()
  const wrapper = panel(true)
  try {
    await flushPromises()
    await wrapper.findAll('button').find(b => b.text() === '导出 CSV')!.trigger('click')
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toContain(failure === stale ? '快照' : '权限')
    expect(request).toHaveBeenCalledTimes(4)
    expect(blobs).not.toHaveBeenCalled()
  } finally { wrapper.unmount() }
})

it.each(['filter', 'sort', 'retry-filter', 'retry-sort'])('discards an in-flight CSV after %s changes', async change => {
  let finish!: (blob: Blob) => void
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce(envelope())
  if (change.startsWith('retry')) request.mockRejectedValueOnce(stale).mockResolvedValueOnce(envelope('已刷新'))
  request.mockReturnValueOnce(new Promise<Blob>(resolve => { finish = resolve }))
  const blobs = downloads()
  const wrapper = panel(true)
  try {
    await flushPromises()
    await wrapper.findAll('button').find(b => b.text() === '导出 CSV')!.trigger('click')
    await flushPromises()
    expect(request.mock.calls.at(-1)?.[0]).toContain('export=csv')
    if (change.endsWith('filter')) {
      await wrapper.get('input[type=search]').setValue('来源')
      await wrapper.get('input[type=search]').setValue('')
    } else await wrapper.get('th button').trigger('click')
    finish(new Blob(['old csv']))
    await flushPromises()
    expect(blobs).not.toHaveBeenCalled()
  } finally { wrapper.unmount() }
})

it.each(['missing', '404', 'offline'])('uses local impact and CSV when %s', async mode => {
  const request = vi.spyOn(api, 'request').mockRejectedValue(mode === 'offline' ? new TypeError() : new ApiError(404, 'NOT_FOUND'))
  const blobs = downloads()
  const wrapper = panel(mode !== 'missing')
  try {
    await flushPromises()
    expect(wrapper.get('tbody').text()).toContain('本地来源')
    expect(wrapper.get('tbody').text()).toContain('未受影响')
    await wrapper.findAll('button').find(b => b.text() === '导出 CSV')!.trigger('click')
    expect(blobs).toHaveBeenCalledOnce()
    expect(request).toHaveBeenCalledTimes(mode === 'missing' ? 0 : 1)
  } finally { wrapper.unmount() }
})

it('discards a late projection after switching to a historical sample', async () => {
  let complete!: (body: unknown) => void
  const request = vi.spyOn(api, 'request').mockReturnValueOnce(new Promise(resolve => { complete = resolve }))
  const wrapper = panel(true)
  try {
    await wrapper.setProps({ historical: true })
    complete(envelope())
    await flushPromises()
    expect(wrapper.get('tbody').text()).toContain('本地来源')
    expect(request).toHaveBeenCalledOnce()
  } finally { wrapper.unmount() }
})

it('exports locally if CSV alone is unavailable', async () => {
  vi.spyOn(api, 'request').mockResolvedValueOnce(envelope()).mockRejectedValueOnce(new ApiError(404, 'NOT_FOUND'))
  const blobs = downloads()
  const wrapper = panel(true)
  try {
    await flushPromises()
    await wrapper.findAll('button').find(b => b.text() === '导出 CSV')!.trigger('click')
    await flushPromises()
    expect(blobs).toHaveBeenCalledWith(expect.any(Blob))
  } finally { wrapper.unmount() }
})

it('refreshes the table and retries CSV against the new snapshot', async () => {
  const body = envelope('刷新来源')
  body.data.snapshot = 'b'.repeat(64)
  const csv = new Blob(['server'])
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce(envelope()).mockRejectedValueOnce(stale)
    .mockResolvedValueOnce(body).mockResolvedValueOnce(csv)
  const blobs = downloads()
  const wrapper = panel(true)
  try {
    await flushPromises()
    expect(wrapper.get('tbody').text()).toContain('权威来源')
    await wrapper.findAll('button').find(b => b.text() === '导出 CSV')!.trigger('click')
    await flushPromises()
    expect(wrapper.get('tbody').text()).toContain('刷新来源')
    expect(request.mock.calls[3][0]).toContain('snapshot=' + body.data.snapshot)
    expect(request.mock.calls[3][0]).toContain('export=csv')
    expect(blobs).toHaveBeenCalledWith(csv)
  } finally { wrapper.unmount() }
})
