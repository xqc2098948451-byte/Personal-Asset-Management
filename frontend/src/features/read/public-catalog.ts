import { decodeDividendResearch } from '../equity/dividend-research'
import type { ReturnKind } from '../equity/pool-presentation'
import { decodeReturns, type Index } from '../fund-returns/contracts'
import { snapshotCurrent, snapshotMetadata } from './display-snapshot'
import type { ReadTransport } from './resource'

// Only these two decoders construct disk payloads. Never store a response envelope.
const algorithm = 'public-catalog-v1'
type Entry = { version: string; buster: string; until: number; data: unknown }

async function access(key: string, write?: Entry | null): Promise<Entry | undefined> {
  if (typeof indexedDB === 'undefined') return
  return new Promise<Entry | undefined>((resolve, reject) => {
    const open = indexedDB.open('pam-public-catalog', 1)
    open.onupgradeneeded = () => open.result.createObjectStore('catalog')
    open.onerror = open.onblocked = () => resolve(undefined)
    open.onsuccess = () => {
      const db = open.result
      try {
        const tx = db.transaction('catalog', write === undefined ? 'readonly' : 'readwrite')
        const store = tx.objectStore('catalog')
        const request = write === undefined ? store.get(key) : write ? store.put(write, key) : store.delete(key)
        tx.oncomplete = () => resolve(write === undefined ? request.result as Entry : undefined)
        tx.onabort = () => resolve(undefined)
      } catch (error) { reject(error) }
      finally { db.close() }
    }
  }).catch(() => undefined)
}

function catalog<T>(client: ReadTransport, path: string, decode: (raw: unknown) => T,
  project: (value: T) => unknown) {
  const load = async () => {
    const raw = await client.request(path)
    const result = decode(raw)
    const meta = snapshotMetadata(raw)
    if (meta?.scope === 'PUBLIC' && snapshotCurrent(meta, Date.now()) && /^[a-f0-9]{64}$/.test(meta.version)) {
      void access(path, { version: meta.version, buster: algorithm + ':' + meta.version,
        until: Math.min(Date.parse(meta.valid_until), Date.now() + 300_000), data: project(result) })
    } else void access(path, null)
    return result
  }
  const restorePublic = async () => {
    const entry = await access(path)
    if (entry && entry.buster === algorithm + ':' + entry.version && /^[a-f0-9]{64}$/.test(entry.version)
      && Number.isFinite(entry.until) && entry.until > Date.now()) return decode(entry.data)
  }
  return { load, restorePublic }
}

export function dividendCatalog(client: ReadTransport) {
  return catalog(client, '/api/v1/equity/dividend-research/', decodeDividendResearch, data =>
    ({ schema_version: 'dividend-research-v1', operational: true, purpose: 'LIVE_OFFICIAL_DATA', ...data,
      records: data.records.map(record => ({ ...record, shares: record.shares.map(share => ({
        ...share, nav_collection_mode: null, nav_reason: null, nav_status: null, live_nav: null,
      })) })) }))
}

export function returnCatalog(client: ReadTransport, index: Index, kind: ReturnKind) {
  return catalog(client, `/api/v1/equity/fund-returns/?index=${index}&kind=${kind}`, raw => {
    const data = decodeReturns(raw, index)
    if (data.bounds?.kind !== (kind === 'quarter' ? 'QUARTERLY' : 'ANNUAL')) throw new Error('INVALID_RESPONSE')
    return { index, kind, data }
  }, result => ({ schema_version: 'fund-return-comparison-v1', data: result.data }))
}
