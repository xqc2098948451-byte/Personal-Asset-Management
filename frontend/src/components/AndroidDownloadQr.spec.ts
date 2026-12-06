import { flushPromises, mount } from '@vue/test-utils'
import QRCode from 'qrcode'
import { expect, it, vi } from 'vitest'
import AndroidDownloadQr from './AndroidDownloadQr.vue'

const expectedUrl = `${window.location.origin}/downloads/pam-android-latest.apk`

it('encodes the same-origin APK link as a PNG data URL', async () => {
  const view = mount(AndroidDownloadQr)
  expect(view.get('a[download]').attributes('href')).toBe(expectedUrl)
  const src = await vi.waitFor(() => view.get('img').attributes('src'))
  expect(src).toMatch(/^data:image\/png;base64,iVBORw0KGgo/)
  expect(src).toBe(await QRCode.toDataURL(expectedUrl, { width: 192 }))
  view.unmount()
})

it('preserves the direct APK link if PNG generation fails', async () => {
  vi.spyOn(QRCode, 'toDataURL').mockRejectedValueOnce(new Error('Canvas unavailable'))
  const view = mount(AndroidDownloadQr)
  await flushPromises()

  expect(view.find('img').exists()).toBe(false)
  expect(view.get('[role="status"]').text()).toContain('二维码')
  expect(view.get('a[download]').attributes('href')).toBe(expectedUrl)
  view.unmount()
})
