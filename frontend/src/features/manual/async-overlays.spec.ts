import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import CommandDrawer from '../commands/CommandDrawer.vue'
import HighImpactDialog from './HighImpactDialog.vue'

vi.mock('element-plus/es/components/drawer/index.mjs', () => { throw new Error('offline') })
vi.mock('element-plus/es/components/dialog/index.mjs', () => { throw new Error('offline') })

it('lets users close failed chunks without confirming or leaving an escape handler', async () => {
  const global = { config: { errorHandler: vi.fn() } }
  const drawer = mount(CommandDrawer, { props: { modelValue: true }, global })
  const dialog = mount(HighImpactDialog, { props: { modelValue: true, preview: {} as never }, global })
  await vi.waitFor(() => expect(dialog.find('[role="alert"] button').exists()).toBe(true))
  await dialog.get('button').trigger('click')
  expect(dialog.emitted('cancel')).toHaveLength(1)
  expect(dialog.emitted('confirm')).toBeUndefined()
  await dialog.setProps({ modelValue: false })
  await flushPromises()
  expect(dialog.find('button').exists()).toBe(false)
  window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
  expect(drawer.emitted('close')).toHaveLength(1)
  await drawer.get('[role="alert"] button').trigger('click')
  expect(drawer.emitted('close')).toHaveLength(2)
  await drawer.setProps({ modelValue: false })
  expect(drawer.find('button').exists()).toBe(false)
  expect(drawer.emitted('closed')).toHaveLength(1)
  dialog.unmount()
  drawer.unmount()
})
