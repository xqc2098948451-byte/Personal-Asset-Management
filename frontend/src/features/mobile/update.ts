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
export type AndroidUpdateProgress = { phase?: 'downloading' | 'verifying' | 'installing'; downloadedBytes: number; totalBytes?: number }

interface AppUpdatePlugin {
  cancelDownload(): Promise<void>
  downloadAndInstall(options: { url: string; sha256: string; versionCode: number }): Promise<void>
  addListener(event: 'installerReturned', listener: () => void): Promise<PluginListenerHandle>
  addListener(event: 'permissionReturned', listener: (result: { granted?: boolean }) => void): Promise<PluginListenerHandle>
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

// Resume can arrive after downloadAndInstall has already settled.
export function watchAndroidUpdateReturns(onReturn: (event: 'installerReturned' | 'permissionReturned', granted?: boolean) => void) {
  let active = true
  const handles: PluginListenerHandle[] = []
  async function track(registration: Promise<PluginListenerHandle>) {
    try {
      const handle = await registration
      if (active) handles.push(handle)
      else await handle.remove()
    } catch { /* Keep manual update checks available on older bridges. */ }
  }
  void track(AppUpdate.addListener('installerReturned', () => {
    if (active) onReturn('installerReturned')
  }))
  void track(AppUpdate.addListener('permissionReturned', result => {
    if (active) onReturn('permissionReturned', result.granted)
  }))
  return () => {
    active = false
    for (const handle of handles) void handle.remove().catch(() => {})
  }
}

export async function cancelAndroidDownload() {
  await AppUpdate.cancelDownload()
}

export async function downloadAndroidUpdate(
  update: AndroidUpdate, onProgress: (progress: AndroidUpdateProgress) => void,
  signal?: AbortSignal, onCancelFailure?: () => void,
) {
  if (!isAndroid()) throw new Error('Android updates require the native app.')

  const url = nativeApiOrigin() + androidApkPath
  if (update.downloadUrl !== url || !update.sha256 || !sha256Pattern.test(update.sha256)) {
    throw new Error('Android updates require a trusted URL and SHA-256 digest.')
  }

  const listener = await AppUpdate.addListener('progress', progress => {
    if (!signal?.aborted) onProgress(progress)
  })
  let removal: Promise<void> | undefined
  const remove = () => removal ??= listener.remove().catch(() => {})
  const abort = () => {
    void remove()
    void cancelAndroidDownload().catch(() => onCancelFailure?.())
  }
  const checkCancelled = () => {
    if (signal?.aborted) throw Object.assign(new Error('Cancelled'), { code: 'DOWNLOAD_CANCELLED' })
  }
  try {
    checkCancelled()
    signal?.addEventListener('abort', abort, { once: true })
    await AppUpdate.downloadAndInstall({ url, sha256: update.sha256, versionCode: update.versionCode })
    checkCancelled()
  } finally {
    signal?.removeEventListener('abort', abort)
    await remove()
  }
}

export function downloadSize(bytes: number) {
  return bytes < 1024 * 1024 ? (bytes < 1024 ? bytes + ' B' : (bytes / 1024).toFixed(1) + ' KB')
    : (bytes / (1024 * 1024)).toFixed(2) + ' MB'
}
