import { App } from '@capacitor/app'
import { Capacitor, CapacitorHttp } from '@capacitor/core'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { checkAndroidUpdate, downloadAndroidUpdate } from './update'

vi.mock('@capacitor/app', () => ({ App: { getInfo: vi.fn() } }))
const plugin = vi.hoisted(() => ({ addListener: vi.fn(), downloadAndInstall: vi.fn() }))
vi.mock('@capacitor/core', () => ({
  Capacitor: { isNativePlatform: vi.fn(), getPlatform: vi.fn() },
  CapacitorHttp: { request: vi.fn() },
  registerPlugin: vi.fn(() => plugin),
}))
vi.mock('@capacitor/status-bar', () => ({}))

const origin = 'https://pam.example.test:8443'
const request = vi.mocked(CapacitorHttp.request)
const getInfo = vi.mocked(App.getInfo)
const downloadUrl = `${origin}/downloads/pam-android-latest.apk`
const sha256 = 'a1'.repeat(32)

function reply(data: unknown, status = 200) {
  return { status, data, headers: {}, url: `${origin}/downloads/version.json` }
}

beforeEach(() => {
  vi.stubEnv('VITE_API_ORIGIN', `${origin}/`)
  vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true)
  vi.mocked(Capacitor.getPlatform).mockReturnValue('android')
  getInfo.mockResolvedValue({ id: 'com.personalassetmanagement.app', name: 'PAM', version: '1.0', build: '9' })
})

afterEach(() => {
  vi.unstubAllEnvs()
  vi.resetAllMocks()
})

it.each([[false, 'web'], [true, 'ios']])('skips native plugins on unsupported platforms (%s, %s)', async (native, platform) => {
  vi.mocked(Capacitor.isNativePlatform).mockReturnValue(native)
  vi.mocked(Capacitor.getPlatform).mockReturnValue(platform)

  await expect(checkAndroidUpdate()).resolves.toBeNull()
  expect(getInfo).not.toHaveBeenCalled()
  expect(request).not.toHaveBeenCalled()
})

it.each([{ versionCode: 10 }, '{"versionCode":10}'])('offers a newer build from the configured origin (%j)', async data => {
  request.mockResolvedValueOnce(reply(data))

  await expect(checkAndroidUpdate()).resolves.toEqual({
    versionCode: 10, downloadUrl: 'https://pam.example.test:8443/downloads/pam-android-latest.apk',
  })
  expect(request).toHaveBeenCalledWith(expect.objectContaining({
    url: 'https://pam.example.test:8443/downloads/version.json', method: 'GET', disableRedirects: true,
  }))
})

it('reads rich metadata while keeping the configured APK URL', async () => {
  request.mockResolvedValueOnce(reply(JSON.stringify({
    versionCode: 10, versionName: ' 1.2.0 ', sha256: sha256.toUpperCase(),
    notes: '更新说明\n第二行', publishedAt: '2026-12-08T01:00:00Z', apkUrl: 'https://other.example.test/app.apk',
  })))

  await expect(checkAndroidUpdate()).resolves.toEqual({
    versionCode: 10, versionName: '1.2.0', sha256, notes: '更新说明\n第二行',
    publishedAt: '2026-12-08T01:00:00Z', downloadUrl,
  })
})

it('ignores unusable optional values and preserves the legacy link', async () => {
  request.mockResolvedValueOnce(reply({ versionCode: 10, versionName: '  ', sha256: '1234', notes: {}, publishedAt: 42 }))
  await expect(checkAndroidUpdate()).resolves.toEqual({ versionCode: 10, downloadUrl })
})

it('forwards native progress and removes its listener when installation fails', async () => {
  const progress = { downloadedBytes: 50, totalBytes: 100 }
  const report = vi.fn()
  const remove = vi.fn().mockResolvedValue(undefined)
  plugin.addListener.mockResolvedValueOnce({ remove })
  plugin.downloadAndInstall.mockImplementationOnce(async () => {
    plugin.addListener.mock.calls[0]![1](progress)
    throw new Error('SHA-256 mismatch')
  })

  await expect(downloadAndroidUpdate({ versionCode: 10, downloadUrl, sha256 }, report)).rejects.toThrow('SHA-256 mismatch')
  expect(plugin.addListener).toHaveBeenCalledWith('progress', expect.any(Function))
  expect(plugin.downloadAndInstall).toHaveBeenCalledWith({ url: downloadUrl, sha256 })
  expect(report).toHaveBeenCalledWith(progress)
  expect(remove).toHaveBeenCalledOnce()
})

it.each([
  { downloadUrl, sha256: undefined },
  { downloadUrl, sha256: '1234' },
  { downloadUrl: 'https://other.example.test/downloads/pam-android-latest.apk', sha256 },
  { downloadUrl: downloadUrl.replace('https:', 'http:'), sha256 },
])('rejects unverified or untrusted APK inputs (%j)', async update => {
  await expect(downloadAndroidUpdate({ versionCode: 10, ...update }, vi.fn())).rejects.toThrow()
  expect(plugin.addListener).not.toHaveBeenCalled()
  expect(plugin.downloadAndInstall).not.toHaveBeenCalled()
})

it.each([9, 8])('does not offer build %s when build 9 is installed', async versionCode => {
  request.mockResolvedValueOnce(reply({ versionCode }))
  await expect(checkAndroidUpdate()).resolves.toBeNull()
})

it.each(['<html></html>', null, { versionCode: '10' }, { versionCode: 10.5 }, { versionCode: -1 }])(
  'rejects invalid version metadata (%j)', async data => {
    request.mockResolvedValueOnce(reply(data))
    await expect(checkAndroidUpdate()).rejects.toThrow()
  },
)

it('rejects a server error even when the response contains a newer version code', async () => {
  request.mockResolvedValueOnce(reply({ versionCode: 10 }, 503))
  await expect(checkAndroidUpdate()).rejects.toThrow()
})

it('rejects an invalid installed build before requesting release metadata', async () => {
  getInfo.mockResolvedValueOnce({ id: 'com.personalassetmanagement.app', name: 'PAM', version: '1.0', build: '' })
  await expect(checkAndroidUpdate()).rejects.toThrow()
  expect(request).not.toHaveBeenCalled()
})

it('requires the same validated HTTPS origin as the native API client', async () => {
  vi.stubEnv('VITE_API_ORIGIN', 'http://pam.example.test')
  await expect(checkAndroidUpdate()).rejects.toMatchObject({ code: 'INVALID_API_ORIGIN' })
  expect(request).not.toHaveBeenCalled()
})
