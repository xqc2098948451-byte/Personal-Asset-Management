/** Synthetic preview matching the Python dataclasses and reconciler response. */
export function statementPreview(channel = 'PDF_UPLOAD') {
  const date = '2026-10-12'
  const holdingId = 'd0ef976a-fed8-43a6-8b38-67ca547e2ef7'
  const agency = 'AGENCY_EFUND_DIRECT', bank = 'AGENCY_CCB'
  const fund = '000307', cash = 'FUND_EXT_1234567890ABCDEF'
  const fundName = '易方达示例指数基金', cashName = '易方达示例货币基金'
  const tx = {
    normalized_fund_key: fund, sales_agency: agency, confirmation_date: date, confirm_status: 'CONFIRMED',
    confirmed_shares: '5.00', amount: '12.34', external_cashflow_effect: false, fee: '0.01', unit_nav: '2.466',
    tx_type: 'DCA_PURCHASE', amount_basis: 'GROSS', pairing_status: null, pair_id: null,
  }
  const pam = {
    fund_key: fund, deduction_id: '1', deduction_date: date, confirm_date: date, amount: '12.34', fee: '0.01',
    shares: '5.000000', nav: '2.466', status: 'CONFIRMED',
  }
  const matched = { fund_key: fund, sales_agency: agency, statement: tx, pam, status: 'MATCHED', differences: [], unavailable: [] }
  const transfer = (tx_type: string, sales_agency: string) => ({
    ...matched, sales_agency, status: 'STATEMENT_ONLY', pam: null,
    statement: { ...tx, tx_type, sales_agency, amount: '0', amount_basis: 'ZERO_AMOUNT', fee: '0',
      unit_nav: null, pairing_status: 'PAIRED', pair_id: 4 },
  })
  const group = (sales_agency: string, agency_label: string) => ({
    fund_key: fund, fund_name: fundName, sales_agency, agency_label, pam_holding_id: holdingId, pam_module: 'equity',
    shares: '10.00', market_value: '24.66', dca_plans: [{ module: 'equity', amount: '12.34' }],
    holdings: [{ normalized_fund_key: fund, sales_agency, shares: '10.00', market_value: '24.66',
      nav_date: date, unit_nav: '2.466' }],
  })
  return {
    schema_version: 'fund-statement-preview-v1', request_id: 'synthetic-preview', data_generation: 10,
    data: {
      parser_id: 'efund_pdf_v1', channel, account_alias: 'ACCT_SYNTHETIC', period_start: '2026-10-01', period_end: '2026-10-31',
      agency_labels: { [agency]: '易方达财富', [bank]: '中国建设银行' },
      reported_totals: { market_value: '49.33', shares: null },
      warnings: [
        { code: 'TOTAL_MISMATCH', field: 'market_value', computed: '49.32', reported: '49.33' },
        { code: 'UNMAPPED_FUND_CODE', field: cash, computed: null, reported: null },
      ],
      summary: { matched: 1, differences: 1, ambiguous: 0, pam_only: 1, statement_only: 3,
        custody_pairs: 1, dividends: 1, money_market_count: 1 },
      agency_groups: [group(agency, '易方达财富'), group(bank, '中国建设银行'),
        { fund_key: cash, fund_name: cashName, sales_agency: agency, agency_label: '易方达财富',
          pam_holding_id: null, pam_module: null, shares: null, market_value: null, holdings: [], dca_plans: [] }],
      tx_diffs: [
        { ...matched, status: 'DIFFERENCE', differences: ['amount', 'fee'], statement: { ...tx, tx_type: 'PURCHASE' },
          pam: { ...pam, amount: '12.35', fee: '0.02', deduction_id: '2' } },
        matched,
        { ...matched, status: 'STATEMENT_ONLY', fund_key: cash, pam: null,
          statement: { ...tx, normalized_fund_key: cash, tx_type: 'REDEMPTION', amount_basis: 'UNKNOWN' } },
        transfer('CUSTODY_TRANSFER_OUT', bank), transfer('CUSTODY_TRANSFER_IN', agency),
        { ...matched, status: 'PAM_ONLY', statement: null, sales_agency: null,
          pam: { ...pam, deduction_id: '3', confirm_date: null, nav: null, fee: null, shares: null, status: 'PENDING_NAV' } },
      ],
      dividend_diffs: [{ fund_key: fund, sales_agency: agency, mode: 'REINVEST', confirm_date: date,
        confirm_status: 'CONFIRMED', shares: '2.01', amount: '4.96', already_reflected_note: 'MAY_ALREADY_BE_INCLUDED_IN_UNITS' }],
      holding_comparison: [{ fund_key: fund, fund_name: fundName, status: 'DIFFERENCE',
        statement_units: '20.00', statement_market_value: '49.32', pam_units: '19.000000', pam_market_value: '46.85',
        pam_as_of: date, pam_valuation_date: date, pam_module: 'equity', holding_id: holdingId,
        cost_basis_flag: 'COST_BASIS_NOT_IN_STATEMENT' }],
    },
  }
}
