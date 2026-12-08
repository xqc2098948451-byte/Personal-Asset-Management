export const bondQuoteSources = [
  'SOURCE05', 'SOURCE05_ICBC', 'SOURCE05_BOC', 'SOURCE05_CCB', 'SOURCE05_BOCOM', 'SOURCE05_CMB',
] as const

export const bondQuoteScopes = [
  'ABC_0002_BOND_QUOTES', 'ICBC_0001_BOND_QUOTES', 'BOC_0003_BOND_QUOTES',
  'CCB_0004_BOND_QUOTES', 'BOCOM_0171_BOND_QUOTES', 'CMB_0172_BOND_QUOTES',
] as const

export const bondQuoteBudgetSkips = bondQuoteSources.map(source => `${source}_BUDGET_UNAVAILABLE`)
export const bondCollectionName = '柜台债券报价与资料补齐（6 家银行）'
export const bondCollectionSchedule = '柜台债券交易日 09:30–17:30，每小时 :30'
