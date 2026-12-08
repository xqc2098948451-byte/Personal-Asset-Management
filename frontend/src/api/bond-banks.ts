import { oneOf } from '../features/read/decode'

export const bondBanks = {
  ICBC: '工商银行', ABC: '农业银行', BOC: '中国银行', CCB: '建设银行', BOCOM: '交通银行', CMB: '招商银行',
} as const
export type BondBankCode = keyof typeof bondBanks
export const defaultBondBank: BondBankCode = 'ABC'
export const bondBankOptions = (Object.keys(bondBanks) as BondBankCode[]).map(value => ({ value, name: bondBanks[value] }))
export const isBondBankCode = (value: unknown): value is BondBankCode => typeof value === 'string' && Object.hasOwn(bondBanks, value)
const decodeBankCode = oneOf(...bondBankOptions.map(option => option.value))
export const bondBankCode = (value: unknown): BondBankCode => value === undefined ? defaultBondBank : decodeBankCode(value)
