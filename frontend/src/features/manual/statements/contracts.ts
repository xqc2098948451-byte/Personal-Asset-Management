import { bool, day, decimal, dictionary, integer, invalid, list, nullable, oneOf, record, shape, text,
  type Decoder } from '../../read/decode'

// The preview is versioned and ephemeral. Reject unexpected fields, including raw PDF metadata.
function exact<S extends Record<string, Decoder<unknown>>>(schema: S) {
  const decode = shape(schema)
  const size = Object.keys(schema).length
  return (value: unknown) => {
    const input = record(value)
    if (Object.keys(input).length !== size || Object.keys(input).some(key => !Object.hasOwn(schema, key))) invalid()
    return decode(input)
  }
}
const required = (value: unknown) => text(value).trim() ? text(value) : invalid()
const pattern = (re: RegExp) => (value: unknown) => re.test(text(value)) ? text(value) : invalid()
const quantity = (value: unknown) => decimal(value).startsWith('-') ? invalid() : decimal(value)
const date = (value: unknown) => day(value).startsWith('0000') ? invalid() : day(value)
const agency = pattern(/^AGENCY_[A-Z0-9_]{1,32}$/)
const position = { normalized_fund_key: pattern(/^(?:[0-9]{6}|FUND_[A-Z0-9_]{1,32})$/), sales_agency: agency }
const fundModule = oneOf('equity', 'gold')
const pamModule = nullable(oneOf('equity', 'gold', 'cash'))
const status = oneOf('MATCHED', 'DIFFERENCE', 'PAM_ONLY', 'STATEMENT_ONLY', 'AMBIGUOUS')
const confirmStatus = oneOf('CONFIRMED', 'FAILED', 'PENDING', 'UNKNOWN')
const field = oneOf('amount', 'fee', 'shares', 'nav', 'confirm_date')
const absent = (value: unknown) => value === null ? null : invalid()
const unmapped = exact({ code: oneOf('UNMAPPED_FUND_CODE'), field: pattern(/^FUND_EXT_[0-9A-F]{16}$/),
  computed: absent, reported: absent })
const mismatch = exact({ code: oneOf('TOTAL_MISMATCH'), field: oneOf('market_value', 'shares'),
  computed: quantity, reported: quantity })
const warning = (value: unknown) => record(value).code === 'TOTAL_MISMATCH' ? mismatch(value) : unmapped(value)

const agencyGroup = exact({
  fund_key: required, fund_name: nullable(required), sales_agency: agency, agency_label: nullable(required),
  pam_holding_id: nullable(required), pam_module: pamModule, shares: nullable(quantity), market_value: nullable(quantity),
  holdings: list(exact({ ...position, shares: quantity, market_value: quantity,
    nav_date: nullable(date), unit_nav: nullable(quantity) })),
  dca_plans: list(exact({ module: fundModule, amount: quantity })),
})
const statement = exact({
  ...position, confirmation_date: date, confirm_status: confirmStatus, confirmed_shares: quantity,
  amount: quantity, external_cashflow_effect: bool, fee: quantity, unit_nav: nullable(quantity),
  tx_type: oneOf('PURCHASE', 'DCA_PURCHASE', 'REDEMPTION', 'CUSTODY_TRANSFER_IN', 'CUSTODY_TRANSFER_OUT',
    'DIVIDEND_REINVEST', 'CASH_DIVIDEND', 'UNSUPPORTED'),
  amount_basis: oneOf('GROSS', 'NET', 'ZERO_AMOUNT', 'UNKNOWN'),
  pairing_status: nullable(oneOf('PENDING_PAIRING', 'PAIRED')), pair_id: nullable(integer),
})
const pam = exact({
  fund_key: required, deduction_id: required, deduction_date: date, confirm_date: nullable(date),
  amount: quantity, fee: nullable(quantity), shares: nullable(quantity), nav: nullable(quantity),
  status: oneOf('CONFIRMED', 'PENDING_NAV'),
})
const transaction = exact({
  fund_key: required, sales_agency: nullable(agency), statement: nullable(statement), pam: nullable(pam),
  status, differences: list(field), unavailable: list(field),
})
function txDiff(value: unknown) {
  const row = transaction(value)
  const { statement: tx, pam, status, differences, unavailable } = row
  if (!tx && !pam || (tx?.sales_agency ?? null) !== row.sales_agency
      || tx && tx.normalized_fund_key !== row.fund_key || pam && pam.fund_key !== row.fund_key) invalid()
  if (status === 'PAM_ONLY' && tx || status === 'STATEMENT_ONLY' && pam
      || (status === 'MATCHED' || status === 'DIFFERENCE') && !(tx && pam)
      || (status === 'DIFFERENCE') !== (differences.length > 0)
      || status === 'MATCHED' && unavailable.length
      || new Set([...differences, ...unavailable]).size !== differences.length + unavailable.length) invalid()
  if (tx && ((tx.pairing_status === 'PAIRED') !== (tx.pair_id !== null) || tx.pair_id === 0
      || tx.pairing_status && !tx.tx_type.startsWith('CUSTODY_TRANSFER_')
      || tx.pair_id && (tx.confirm_status !== 'CONFIRMED' || tx.external_cashflow_effect))) invalid()
  return row
}
const dividend = exact({
  fund_key: required, sales_agency: agency, mode: oneOf('REINVEST', 'CASH', 'UNKNOWN'),
  confirm_date: date, confirm_status: confirmStatus, shares: quantity, amount: quantity,
  already_reflected_note: nullable(oneOf('MAY_ALREADY_BE_INCLUDED_IN_UNITS')),
})
const comparison = exact({
  fund_key: required, fund_name: nullable(required), status, statement_units: nullable(quantity),
  statement_market_value: nullable(quantity), pam_units: nullable(quantity), pam_market_value: nullable(quantity),
  pam_as_of: nullable(date), pam_valuation_date: nullable(date), pam_module: pamModule, holding_id: nullable(required),
  cost_basis_flag: nullable(oneOf('COST_BASIS_NOT_IN_STATEMENT')),
})
const preview = exact({
  schema_version: oneOf('fund-statement-preview-v1'), request_id: required, data_generation: integer,
  data: exact({
    parser_id: pattern(/^[a-z][a-z0-9_]{0,47}$/), channel: oneOf('PDF_UPLOAD', 'EML_ATTACHMENT', 'WECHAT_DOWNLOAD'),
    account_alias: pattern(/^ACCT_[A-Z0-9_]{1,32}$/), period_start: date, period_end: date,
    agency_labels: dictionary(required), reported_totals: nullable(exact({ market_value: quantity, shares: nullable(quantity) })),
    warnings: list(warning),
    summary: exact({ matched: integer, differences: integer, pam_only: integer, statement_only: integer,
      ambiguous: integer, custody_pairs: integer, dividends: integer, money_market_count: integer }),
    agency_groups: list(agencyGroup), tx_diffs: list(txDiff), dividend_diffs: list(dividend),
    holding_comparison: list(comparison),
  }),
})
export function decodeStatementPreview(value: unknown) {
  const result = preview(value)
  if (result.data.period_start > result.data.period_end) invalid()
  Object.keys(result.data.agency_labels).forEach(agency)
  return result
}
export type StatementData = ReturnType<typeof preview>['data']
export type TxDiff = ReturnType<typeof txDiff>
export type DiffField = ReturnType<typeof field>
