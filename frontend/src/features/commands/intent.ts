import { ApiError } from '../../api/client'
import type { ManualTransport } from '../manual/types'

export type CommandIntent<Body> = { key: string; body: Body }

export function sendCommand(transport: ManualTransport, path: string, { key, body }: CommandIntent<unknown>) {
  return transport.request(path, { method: 'POST', body, idempotencyKey: key })
}

export function clientRejection(error: unknown): error is ApiError {
  return error instanceof ApiError && error.status >= 400 && error.status < 500
}

export function editableRejection(error: unknown): error is ApiError {
  return clientRejection(error) && !['IDEMPOTENCY_CONFLICT', 'INVALID_RESPONSE'].includes(error.code)
}

type PreviewIdentity = { preview_id: string; content_hash: string }

export function matchesPreview(receipt: PreviewIdentity | Record<string, unknown>, preview: PreviewIdentity) {
  return receipt.preview_id === preview.preview_id && receipt.content_hash === preview.content_hash
}

export function confirmationBody<Candidate, Revisions>(preview: PreviewIdentity & {
  candidate: Candidate; base_revisions: Revisions; base_generation: number; preview_binding: string; challenge: string | null
}, challenge = preview.challenge) {
  const { candidate, base_revisions, base_generation, preview_id, content_hash, preview_binding } = preview
  return { candidate, base_revisions, base_generation, preview_id, content_hash, preview_binding, challenge }
}

export function copyDraft<T>(value: T): T { return JSON.parse(JSON.stringify(value)) as T }
