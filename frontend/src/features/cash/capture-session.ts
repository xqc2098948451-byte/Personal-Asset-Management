import { watch } from 'vue'
import { api, draftMemory } from '../../api/client'
import { isAndroid } from '../mobile/android'
import { clearCaptureDraft } from '../mobile/asset-capture'

export const calibrationKey = 'cash-calibration-v1'
export function calibrationDraft() {
  return draftMemory.get(calibrationKey) as {
    imported?: boolean; pending: unknown; needsRebase: boolean; dirty: boolean; generation: number
  } | undefined
}

// The native singleton and calibration memory both outlive the cash route.
function resetNative() {
  return clearCaptureDraft().then(() => true, () => false)
}
let reset = Promise.resolve(true)
const retryKey = (id: number) => calibrationKey + ':pending:' + id
watch([() => api.state.sessionEpoch, () => api.state.accountId], ([, account], [, previous]) => {
  if (!isAndroid()) return
  const saved = calibrationDraft()
  if (saved?.imported) {
    draftMemory.delete(calibrationKey)
    // A submitted command with no receipt must remain retryable only by its owner.
    if (saved.pending && previous !== null) draftMemory.set(retryKey(previous), saved)
  }
  if (account !== null && draftMemory.has(retryKey(account)) && !draftMemory.has(calibrationKey)) {
    draftMemory.set(calibrationKey, draftMemory.get(retryKey(account)))
    draftMemory.delete(retryKey(account))
  }
  reset = resetNative()
}, { flush: 'sync' })

export async function ensureCaptureSession() {
  if (!(await reset)) {
    reset = resetNative()
    if (!(await reset)) throw new Error('无法清理上次采数')
  }
}
