import { flushPromises, mount } from '@vue/test-utils'
import QRCode from 'qrcode'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import AndroidDownloadQr from './AndroidDownloadQr.vue'

const expectedUrl = `${window.location.origin}/downloads/pam-android-latest.apk`
const fetchMetadata = vi.fn()

beforeEach(() => {
  fetchMetadata.mockReset().mockRejectedValue(new Error('Offline'))
  vi.stubGlobal('fetch', fetchMetadata)
})

afterEach(() => vi.unstubAllGlobals())

it('encodes the same-origin APK link as a PNG data URL', async () => {
  const view = mount(AndroidDownloadQr)
  expect(view.get('a[download]').attributes('href')).toBe(expectedUrl)
  const src = await vi.waitFor(() => view.get('img').attributes('src'))
  expect(src).toMatch(/^data:image\/png;base64,iVBORw0KGgo/)
  expect(src).toBe(await QRCode.toDataURL(expectedUrl, { width: 192 }))
  expect(view.text()).not.toContain('SHA-256')
  view.unmount()
})

it('shows release metadata when available without changing the QR download URL', async () => {
  fetchMetadata.mockResolvedValueOnce({ ok: true, json: async () => ({
    versionCode: 10, versionName: '1.2.0', sha256: 'A1'.repeat(32), apkUrl: 'https://other.example.test/app.apk',
  }) })
  const view = mount(AndroidDownloadQr)
  await flushPromises()

  expect(fetchMetadata).toHaveBeenCalledWith('/downloads/version.json', expect.objectContaining({ redirect: 'error' }))
  expect(view.text()).toContain('1.2.0 (10)')
  expect(view.text()).toContain('SHA-256 a1a1a1a1a1a1')
  expect(view.get('a[download]').attributes('href')).toBe(expectedUrl)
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
