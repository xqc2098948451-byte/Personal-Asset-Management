import { App } from '@capacitor/app'
import { Capacitor, CapacitorHttp } from '@capacitor/core'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { checkAndroidUpdate } from './update'

vi.mock('@capacitor/app', () => ({ App: { getInfo: vi.fn() } }))
vi.mock('@capacitor/core', () => ({
  Capacitor: { isNativePlatform: vi.fn(), getPlatform: vi.fn() },
  CapacitorHttp: { request: vi.fn() },
}))
vi.mock('@capacitor/status-bar', () => ({}))

const origin = 'https://pam.example.test:8443'
const request = vi.mocked(CapacitorHttp.request)
const getInfo = vi.mocked(App.getInfo)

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
