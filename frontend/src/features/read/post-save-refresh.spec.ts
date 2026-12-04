import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, ref, type Component, type PropType } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiClient } from '../../api/client'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import BondsView from '../../views/BondsView.vue'
import CashView from '../../views/CashView.vue'
import EquityView from '../../views/EquityView.vue'
import GoldView from '../../views/GoldView.vue'
import type ManualControls from './ManualControls.vue'
import { usePostSaveRefresh } from './post-save-refresh'

const ManualControlsStub = defineComponent({
  props: {
    assessment: Object as PropType<InstanceType<typeof ManualControls>['$props']['assessment']>,
  },
  emits: ['saved'],
  render: () => null,
})

function setup(initialGeneration = 7) {
  const generation = ref(initialGeneration), client = new ApiClient()
  const refresh = vi.fn(async () => {})
  let saved!: ReturnType<typeof usePostSaveRefresh>
  const wrapper = mount(defineComponent({
    setup() {
      saved = usePostSaveRefresh(refresh, () => generation.value, client)
      return () => null
    },
  }))
  return { generation, client, refresh, saved: (minimum?: number) => saved(undefined, minimum), wrapper }
}

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

describe('post-save snapshot refresh', () => {
  it('reads immediately and makes at most three follow-up reads for an unchanged generation', async () => {
    const { saved, refresh, wrapper } = setup()
    saved()
    expect(refresh).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(1499)
    expect(refresh).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(1)
    expect(refresh).toHaveBeenCalledTimes(2)
    await vi.advanceTimersByTimeAsync(1800)
    expect(refresh).toHaveBeenCalledTimes(3)
    await vi.advanceTimersByTimeAsync(120_000)
    expect(refresh).toHaveBeenCalledTimes(4)
    wrapper.unmount()
  })

  it('cancels the next poll when another read publishes a newer generation', async () => {
    const { saved, refresh, generation, wrapper } = setup()
    saved()
    await vi.advanceTimersByTimeAsync(1500)
    generation.value = 8
    expect(vi.getTimerCount()).toBe(0)
    await vi.advanceTimersByTimeAsync(10_000)
    expect(refresh).toHaveBeenCalledTimes(2)
    wrapper.unmount()
  })

  it('polls at 2.5 seconds when the published snapshot has not reached the saved generation', async () => {
    const { saved, refresh, generation, wrapper } = setup()
    saved(9)
    generation.value = 8
    await vi.advanceTimersByTimeAsync(2499)
    expect(refresh).toHaveBeenCalledTimes(2)
    await vi.advanceTimersByTimeAsync(1)
    expect(refresh).toHaveBeenCalledTimes(3)
    generation.value = 9
    await vi.advanceTimersByTimeAsync(5000)
    expect(refresh).toHaveBeenCalledTimes(3)
    wrapper.unmount()
  })

  it('replaces an in-flight cycle and does not restart it when the old read settles', async () => {
    const { saved, refresh, wrapper } = setup()
    let release!: () => void
    refresh.mockImplementationOnce(() => new Promise<void>(resolve => { release = resolve }))
    saved()
    await vi.advanceTimersByTimeAsync(2000)
    expect(refresh).toHaveBeenCalledTimes(1)
    saved()
    release()
    await vi.advanceTimersByTimeAsync(10_000)
    expect(refresh).toHaveBeenCalledTimes(5)
    wrapper.unmount()
  })

  it.each(['session', 'unmount'] as const)('stops pending retries on %s', async reason => {
    const { saved, client, refresh, wrapper } = setup()
    saved()
    await flushPromises()
    expect(vi.getTimerCount()).toBe(1)
    if (reason === 'session') client.state.sessionEpoch++
    else wrapper.unmount()
    expect(vi.getTimerCount()).toBe(0)
    await vi.advanceTimersByTimeAsync(10_000)
    expect(refresh).toHaveBeenCalledTimes(1)
    if (reason === 'session') wrapper.unmount()
  })

  const views: [keyof Pick<typeof wire.assets, 'cash' | 'equity' | 'bonds' | 'gold'>, Component][] = [
    ['cash', CashView], ['equity', EquityView], ['bonds', BondsView], ['gold', GoldView],
  ]
  it.each(views)('updates the %s assessment after a delayed snapshot publication', async (asset, view) => {
    const path = `/api/v1/${asset}/`, snapshot = clone(wire.assets[asset])
    const transport = fixtureTransport({ [path]: snapshot })
    const w = mount(view, { props: { transport }, global: { stubs: { ManualControls: ManualControlsStub, ChartPanel: true } } })
    await flushPromises()
    const controls = w.getComponent(ManualControlsStub)
    const reads = () => transport.calls.filter(call => call.path === path).length
    expect(controls.props('assessment')?.data_generation).toBe(snapshot.data_generation)
    controls.vm.$emit('saved', 'synthetic-confirmation')
    await vi.advanceTimersByTimeAsync(1500)
    expect(reads()).toBe(3)
    snapshot.data_generation++
    await vi.advanceTimersByTimeAsync(1800)
    expect(controls.props('assessment')?.data_generation).toBe(snapshot.data_generation)
    await vi.advanceTimersByTimeAsync(2000)
    expect(reads()).toBe(4)
    w.unmount()
  })
})
