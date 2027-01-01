import { registerPlugin } from '@capacitor/core'
import { isAndroid } from './android'
import { showMinor } from '../finance/contracts'
import { bool, integer, invalid, list, nullable, oneOf, shape, text } from '../read/decode'

const environment = shape({
  sdkInt: integer, installedPackages: list(text), accessibilityConnected: bool,
  sessionActive: bool, canRequestAddTile: bool,
})
export type CaptureEnvironment = ReturnType<typeof environment>

export interface AssetCapturePlugin {
  getEnvironmentStatus(): Promise<CaptureEnvironment>
  openAccessibilitySettings(): Promise<void>
  openAppDetailsSettings(): Promise<void>
  requestAddTile(): Promise<{ result: number }>
  disableAccessibilityService(): Promise<{ disableRequested: boolean }>
  startCaptureSession(options: { targetCodes: string[] }): Promise<void>
  getCaptureDraft(): Promise<unknown>
  clearCaptureDraft(): Promise<void>
}

// Only canonical Long.toString values cross the bridge. Profit alone may be negative.
function fen(value: unknown, signed = false) {
  if (typeof value !== 'string' || value.length > 20 || !/^(?:0|-?[1-9]\d*)$/.test(value)) return invalid()
  const minor = BigInt(value)
  if (minor > 9223372036854775807n || minor < (signed ? -9223372036854775808n : 0n)) return invalid()
  return minor
}
const amount = (value: unknown) => fen(value)
const parts = {
  ALIPAY: ['余额', '余额宝'], CCB: ['活钱'], ABC: ['活期', '存款'], MORGAN_000857: ['000857'],
}
const balance = {
  currency: oneOf('CNY'), amountFen: amount, inTransit: bool,
  breakdown: list(shape({ label: text, amountFen: amount })),
}
function decodeBalance<T extends { source: keyof typeof parts; amountFen: bigint;
  breakdown: { label: string; amountFen: bigint }[] }>(item: T) {
  const { amountFen, breakdown, ...rest } = item
  const labels = parts[item.source]
  if (breakdown.length !== labels.length || labels.some(label => !breakdown.some(part => part.label === label))
    || breakdown.reduce((sum, part) => sum + part.amountFen, 0n) !== amountFen) return invalid()
  return { ...rest, amount: showMinor(amountFen),
    breakdown: breakdown.map(part => ({ label: part.label, amount: showMinor(part.amountFen) })) }
}

function matching(pattern: RegExp) {
  return (value: unknown) => {
    const s = text(value)
    return pattern.test(s) ? s : invalid()
  }
}
const nativeDraft = shape({
  active: bool,
  cashItems: list(shape({ ...balance, source: oneOf('ALIPAY', 'CCB', 'ABC') })),
  mmfItems: list(shape({ ...balance, source: oneOf('MORGAN_000857'), code: oneOf('000857') })),
  fundPreviews: list(shape({
    source: oneOf('EFUND', 'FULLGOAL', 'SOUTHERN'), code: matching(/^\d{6}$/), currency: oneOf('CNY'),
    marketValueFen: amount, holdingProfitFen: nullable(value => fen(value, true)),
    cumulativeOnly: bool, inTransit: bool,
    navDate: nullable(matching(/^(?:\d{4}[-/.年])?\d{1,2}[-/.月]\d{1,2}日?$/)),
    unitNav: nullable(matching(/^\d+\.\d{1,6}$/)),
  })),
  flags: list(oneOf('MASKED_AMOUNTS_DETECTED', 'PARTIAL_CLIPPED', 'OTHER_SALES_CHANNEL',
    'INCOMPLETE', 'AMOUNT_OVERFLOW', 'UNSTABLE_PAGE', 'WRONG_WINDOW', 'READ_FAILED')),
})

export function decodeCaptureDraft(value: unknown) {
  const { active, cashItems, mmfItems, fundPreviews, flags } = nativeDraft(value)
  const keys = [...cashItems, ...mmfItems].map(item => item.source)
  const funds = fundPreviews.map(item => item.source + ':' + item.code)
  if (new Set(keys).size !== keys.length || new Set(funds).size !== funds.length
    || new Set(flags).size !== flags.length) return invalid()
  return {
    active, flags, cashItems: cashItems.map(decodeBalance), mmfItems: mmfItems.map(decodeBalance),
    fundPreviews: fundPreviews.map(({ marketValueFen, holdingProfitFen, ...item }) => ({
      ...item, marketValue: showMinor(marketValueFen),
      holdingProfit: holdingProfitFen === null ? null : showMinor(holdingProfitFen),
    })),
  }
}
export type CaptureDraft = ReturnType<typeof decodeCaptureDraft>
export type CaptureBalance = (CaptureDraft['cashItems'] | CaptureDraft['mmfItems'])[number]

let plugin: AssetCapturePlugin | undefined
function native() {
  if (!isAndroid()) throw new Error('仅支持 Android')
  return plugin ??= registerPlugin<AssetCapturePlugin>('AssetCapture')
}
export async function getEnvironmentStatus() { return environment(await native().getEnvironmentStatus()) }
export async function openAccessibilitySettings() { await native().openAccessibilitySettings() }
export async function openAppDetailsSettings() { await native().openAppDetailsSettings() }
export async function requestAddTile() { return native().requestAddTile() }
export async function disableAccessibilityService() { return native().disableAccessibilityService() }
export async function startCaptureSession() {
  // Empty targets enable cash and 000857 only.
  await native().startCaptureSession({ targetCodes: [] })
}
export async function getCaptureDraft() { return decodeCaptureDraft(await native().getCaptureDraft()) }
export async function clearCaptureDraft() { await native().clearCaptureDraft() }
