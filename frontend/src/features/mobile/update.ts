import { App } from '@capacitor/app'
import { CapacitorHttp } from '@capacitor/core'
import { nativeApiOrigin } from '../../api/client'
import { androidApkPath, isAndroid } from './android'

export type AndroidUpdate = { versionCode: number; downloadUrl: string }

export async function checkAndroidUpdate(): Promise<AndroidUpdate | null> {
  if (!isAndroid()) return null

  const origin = nativeApiOrigin()
  const appInfo = await App.getInfo()
  const installedBuild = Number(appInfo.build)
  if (!Number.isSafeInteger(installedBuild) || installedBuild < 1) throw new Error('Invalid installed Android build.')

  const { status, data } = await CapacitorHttp.request({
    method: 'GET',
    url: `${origin}/downloads/version.json`,
    headers: { Accept: 'application/json', 'Cache-Control': 'no-cache' },
    disableRedirects: true,
    connectTimeout: 10_000,
    readTimeout: 10_000,
  })
  if (status !== 200) throw new Error(`Android update metadata returned HTTP ${status}.`)

  const remote: unknown = typeof data === 'string' ? JSON.parse(data) : data
  const versionCode = remote && typeof remote === 'object' && 'versionCode' in remote ? remote.versionCode : undefined
  if (typeof versionCode !== 'number' || !Number.isSafeInteger(versionCode) || versionCode < 1) {
    throw new Error('Invalid Android update version code.')
  }
  return versionCode > installedBuild ? { versionCode, downloadUrl: origin + androidApkPath } : null
}
