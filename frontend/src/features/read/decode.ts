import { ApiError } from '../../api/client'

/** Small allowlist decoders: strip unknown keys; reject absent or mistyped required evidence. */
export type Decoder<T> = (value: unknown) => T
export type Decoded<D> = D extends Decoder<infer T> ? T : never
export function invalid(): never { throw new ApiError(0, 'INVALID_RESPONSE') }
export function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return invalid()
  return value as Record<string, unknown>
}
export const text: Decoder<string> = value => typeof value === 'string' && value.length <= 16384 ? value : invalid()
export const bool: Decoder<boolean> = value => typeof value === 'boolean' ? value : invalid()
export const integer: Decoder<number> = value => typeof value === 'number' && Number.isSafeInteger(value) && value >= 0 ? value : invalid()
export const decimal: Decoder<string> = value => typeof value === 'string' && value.length <= 256 && /^-?(?:0|[1-9]\d*)(?:\.\d+)?$/.test(value) ? value : invalid()
export const day: Decoder<string> = value => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value)
  && Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0, 10) === value ? value : invalid()
export const period: Decoder<string> = value => typeof value === 'string' && /^\d{4}-(?:0[1-9]|1[0-2])$/.test(value) ? value : invalid()
export function oneOf<const T extends readonly string[]>(...values: T): Decoder<T[number]> {
  return value => typeof value === 'string' && values.includes(value) ? value as T[number] : invalid()
}
export function nullable<T>(decode: Decoder<T>): Decoder<T | null> { return value => value === null ? null : decode(value) }
export function list<T>(decode: Decoder<T>): Decoder<T[]> {
  return value => Array.isArray(value) && value.length <= 10000 ? value.map(decode) : invalid()
}
export function shape<S extends Record<string, Decoder<unknown>>>(schema: S): Decoder<{ [K in keyof S]: Decoded<S[K]> }> {
  return value => {
    const input = record(value), output: Record<string, unknown> = {}
    for (const [key, decode] of Object.entries(schema)) output[key] = decode(input[key])
    return output as { [K in keyof S]: Decoded<S[K]> }
  }
}
export function dictionary<T>(decode: Decoder<T>): Decoder<Record<string, T>> {
  return value => Object.fromEntries(Object.entries(record(value)).map(([key, item]) => [key, decode(item)]))
}
export type Json = string | number | boolean | null | Json[] | { [key: string]: Json }
export const json: Decoder<Json> = value => {
  let nodes = 0
  function visit(item: unknown, depth: number): Json {
    if (++nodes > 100000 || depth > 40) return invalid()
    if (item === null || typeof item === 'boolean' || typeof item === 'string') return item
    if (typeof item === 'number' && Number.isFinite(item)) return item
    if (Array.isArray(item)) return item.map(child => visit(child, depth + 1))
    return Object.fromEntries(Object.entries(record(item)).map(([key, child]) => [key, visit(child, depth + 1)]))
  }
  return visit(value, 0)
}
