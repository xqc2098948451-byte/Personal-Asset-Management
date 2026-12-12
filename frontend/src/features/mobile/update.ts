import { App } from '@capacitor/app'
import { CapacitorHttp, registerPlugin, type PluginListenerHandle } from '@capacitor/core'
import { nativeApiOrigin } from '../../api/client'
import { androidApkPath, isAndroid } from './android'

export type AndroidReleaseMetadata = {
  versionCode: number
  versionName?: string
  sha256?: string
  notes?: string
  publishedAt?: string
}

export type AndroidUpdate = AndroidReleaseMetadata & { downloadUrl?: string }
export type AndroidUpdateProgress = { downloadedBytes: number; totalBytes?: number }

interface AppUpdatePlugin {
  downloadAndInstall(options: { url: string; sha256: string; versionCode: number }): Promise<void>
  addListener(event: 'progress', listener: (progress: AndroidUpdateProgress) => void): Promise<PluginListenerHandle>
}

const AppUpdate = registerPlugin<AppUpdatePlugin>('AppUpdate')
const sha256Pattern = /^[0-9a-f]{64}$/i
export const androidReleaseMetadataPath = '/downloads/version.json'

function optionalText(value: unknown) {
  return typeof value === 'string' ? value.trim() : ''
}

export function parseAndroidReleaseMetadata(data: unknown): AndroidReleaseMetadata {
  if (!data || typeof data !== 'object' || !('versionCode' in data)
    || typeof data.versionCode !== 'number' || !Number.isSafeInteger(data.versionCode) || data.versionCode < 1) {
    throw new Error('Invalid Android update version code.')
  }

  const fields = data as Record<string, unknown>
  const metadata: AndroidReleaseMetadata = { versionCode: data.versionCode }
  const versionName = optionalText(fields.versionName)
  const sha256 = optionalText(fields.sha256)
  const notes = optionalText(fields.notes)
  const publishedAt = optionalText(fields.publishedAt)
  if (versionName) metadata.versionName = versionName
  if (sha256Pattern.test(sha256)) metadata.sha256 = sha256.toLowerCase()
  if (notes) metadata.notes = notes
  if (publishedAt) metadata.publishedAt = publishedAt
  return metadata
}

export function androidReleaseVersion(metadata: AndroidReleaseMetadata) {
  return metadata.versionName ? `${metadata.versionName} (${metadata.versionCode})` : String(metadata.versionCode)
}

export async function checkAndroidUpdate(): Promise<AndroidUpdate | null> {
  if (!isAndroid()) return null

  const origin = nativeApiOrigin()
  const appInfo = await App.getInfo()
  const installedBuild = Number(appInfo.build)
  if (!Number.isSafeInteger(installedBuild) || installedBuild < 1) throw new Error('Invalid installed Android build.')

  const { status, data } = await CapacitorHttp.request({
    method: 'GET',
    url: origin + androidReleaseMetadataPath,
    headers: { Accept: 'application/json', 'Cache-Control': 'no-cache' },
    disableRedirects: true,
    connectTimeout: 10_000,
    readTimeout: 10_000,
  })
  if (status !== 200) throw new Error(`Android update metadata returned HTTP ${status}.`)

  const metadata = parseAndroidReleaseMetadata(typeof data === 'string' ? JSON.parse(data) : data)
  if (metadata.versionCode <= installedBuild) return null
  return metadata.sha256 ? { ...metadata, downloadUrl: origin + androidApkPath } : metadata
}

export async function downloadAndroidUpdate(update: AndroidUpdate, onProgress: (progress: AndroidUpdateProgress) => void) {
  if (!isAndroid()) throw new Error('Android updates require the native app.')

  const url = nativeApiOrigin() + androidApkPath
  if (update.downloadUrl !== url || !update.sha256 || !sha256Pattern.test(update.sha256)) {
    throw new Error('Android updates require a trusted URL and SHA-256 digest.')
  }

  const listener = await AppUpdate.addListener('progress', onProgress)
  try {
    await AppUpdate.downloadAndInstall({ url, sha256: update.sha256, versionCode: update.versionCode })
  } finally {
    await listener.remove().catch(() => {})
  }
}
