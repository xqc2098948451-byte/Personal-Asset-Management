import { day, decimal, invalid, list, nullable, shape, type Decoded } from './decode'

const value = nullable(decimal)
const dayFields = { business_date: day, total_assets: value, net_worth: value, debt_principal: value,
  equity: value, bond: value, gold: value, cash: value }
const dailyPoint = shape(dayFields)
export type DailyAssetPoint = Decoded<typeof dailyPoint>
export type AssetCategory = Exclude<keyof DailyAssetPoint, 'business_date' | 'debt_principal'>

export function dailySeries(input: unknown) {
  if (input === undefined) return []
  const points = list(dailyPoint)(input)
  if (points.some((point, index) => index > 0 && point.business_date <= points[index - 1]!.business_date)) return invalid()
  return points
}

export const overviewDelta = (input: unknown) => input === undefined ? null : nullable(dailyPoint)(input)

export function assetDelta<K extends 'equity' | 'bond' | 'gold' | 'cash'>(key: K) {
  return (input: unknown) => {
    if (input == null) return null
    const decoded = shape({ business_date: day, [key]: value })(input)
    return decoded as { business_date: string } & Record<K, string | null>
  }
}
