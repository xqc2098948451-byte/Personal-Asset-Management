/** Reviewed WU-005/006/007 wire contract; monetary values remain exact text. */
import type { PurchaseTerms } from '../fund-fees/contracts'
import type { BondBankCode } from '../../api/bond-banks'
export type ManualModule = 'equity' | 'gold' | 'bond' | 'cash'
export type ManualAction = { kind: 'holding-add' | 'dca-add' } |
  { kind: 'holding-edit' | 'dca-edit'; holdingId: string } | { kind: 'dca-remove'; planId: string }
export type EquityBucket = 'sp500' | 'nasdaq100' | 'china_low_vol_dividend'
export type CashKind = 'EMERGENCY' | 'INVESTMENT' | 'PENDING_ALLOCATION' | 'FIXED_EXPENSE'
export type ExactValue = { value: string; unit: 'CNY' | 'fund_units' | 'bond_units'; scale: 2 | 6 }
export type InTransit = { kind: 'NONE' } | { kind: 'AMOUNT' | 'UNITS'; value: ExactValue;
  included_in_total_cost: 'YES' | 'NO' | 'UNKNOWN'; included_in_cash: 'YES' | 'NO' | 'UNKNOWN';
  attribution: 'HOLDING' | 'CASH' | 'UNKNOWN' | 'CONFLICT' }
export type BondQuantity = { basis: 'DIRECT_FACE_AMOUNT'; face_amount: ExactValue } | {
  basis: 'UNITS_CONVERSION'; face_amount: ExactValue; original_units: ExactValue;
  face_value_per_unit: ExactValue; unit_source: { kind: 'USER_MANUAL' } }
export type IntendedAsset = { asset_class: 'equity' | 'bond' | 'gold'; equity_bucket: EquityBucket | null } | null
export type FundChange = { operation: 'CREATE' | 'REVISE'; holding_id: string; units: ExactValue;
  total_cost: ExactValue; in_transit: InTransit; fund_code?: string; bucket?: EquityBucket | null;
  reported?: { market_value: ExactValue; unrealized_pl: ExactValue; nav_date: string | null } }
export type BondPurchaseLot = { settlement_date: string | null; face_amount: ExactValue; total_cost: ExactValue }
export type BondChange = { operation: 'CREATE' | 'REVISE'; holding_id: string; quantity: BondQuantity;
  total_cost: ExactValue; bond_code?: string; bank_code?: BondBankCode; purchase_lots?: BondPurchaseLot[] | null }
export type CashChange = { operation: 'CREATE' | 'REVISE'; position_id: string; amount: ExactValue;
  currency: 'CNY'; intended_asset: IntendedAsset; cash_kind?: CashKind; storage_label?: string | null; planned_use?: string | null }
export type ArchiveChange = { operation: 'ARCHIVE' } & ({ holding_id: string } | { position_id: string })
export type ManualChange = FundChange | BondChange | CashChange | ArchiveChange
type DcaFields = { amount: ExactValue; purchase_terms?: PurchaseTerms; frequency: { schema_version: 1; kind: 'DAILY' | 'WORKDAY' | 'WEEKLY' | 'MONTHLY' };
  active: boolean; effective_date: string }
export type DcaEdit = DcaFields & ({ operation: 'CREATE' | 'REVISE'; holding_id: string; plan_id?: never; fund_code?: never } |
  { operation: 'CREATE'; plan_id: string; fund_code: string; holding_id?: never } |
  { operation: 'REVISE'; plan_id: string; holding_id?: never; fund_code?: never })
export type DcaChange = DcaEdit | ({ operation: 'REMOVE'; plan_id: string; holding_id?: never; fund_code?: never } & Partial<Record<keyof DcaFields, never>>)
export function dcaIdentity(value: DcaChange): string { return value.plan_id ?? value.holding_id }
export type CarrySelection = { holding_id: string; confirmation_id: string; include_dca: boolean } |
  { position_id: string; confirmation_id: string }
export type FundingSource = { kind: 'HISTORICAL'; anchor_id?: string } |
  { kind: 'PENDING_INVESTMENT'; simulation_id: string } | { kind: 'DCA_RESERVE'; deduction_id: string }
type FundingRecord = { id: string; date: string; code: string; amount_minor: string }
export interface ManualCandidate {
  schema_version: 1; module: ManualModule; period: string; as_of: string;
  fund_check_basis?: string; funding_source?: FundingSource;
  changes: ManualChange[]; carry_forward: CarrySelection[]; dca_changes: DcaChange[]
}
export type Fact = Record<string, unknown> & { revision_id: string; confirmation_id: string; as_of_date: string;
  holding_id?: string; position_id?: string; archived?: boolean }
export interface ConfirmationRecord {
  historical_only?: boolean; id: string; module: ManualModule; period: string; as_of_date: string; confirmed_at: string;
  preview_id: string; content_hash: string; published_generation: number
}
export type BaseRevisions = Record<string, { holding_revision: string | null; dca_revision: string | null } | { cash_revision: string }>
type PlanFact = Record<string, unknown> & { plan_id: string; holding_id: string | null; fund_code: string; module: string }
export interface ManualContext {
  schema_version: 1; module: ManualModule; period: string; data_generation: number;
  holdings?: Fact[]; cash_positions?: Fact[]; dca_plans?: PlanFact[]; removed_dca_plans?: PlanFact[];
  base_revisions: BaseRevisions; last_confirmation: ConfirmationRecord | null; previous_period: string;
  funding_options?: { baseline_date: string | null; anchor: { id: string; as_of: string } | null;
    pending: FundingRecord[]; reserves: FundingRecord[] };
  previous_period_facts: Fact[]; carry_forward_candidates: Array<Record<string, unknown> & {
    confirmation_id: string; holding_id?: string; position_id?: string; include_dca_available?: boolean }>
}
type ReportedFundInput = Omit<FundChange, 'total_cost' | 'reported'> & Required<Pick<FundChange, 'reported'>>
export type PreviewCandidate = Omit<ManualCandidate, 'changes'> & { changes: Array<ManualChange | ReportedFundInput> }
export interface PreviewRequest { candidate: PreviewCandidate; base_revisions: BaseRevisions; base_generation: number }
export type ChangeSummary = Record<string, Array<{ holding_id?: string; plan_id?: string; fund_code?: string; position_id?: string;
  operation: string; old: Record<string, unknown> | null; new: Record<string, unknown> | null; carry_forward?: boolean;
  cashflow_reconciliation_required?: boolean }>>
export interface ConfirmationPreview extends PreviewRequest {
  candidate: ManualCandidate
  fund_check?: { mode: 'HISTORICAL' | 'CURRENT'; comparison: import('../settings/fund-checks').FundCheck['comparison'] }
  preview_id: string; content_hash: string; preview_binding: string; expires_at: number;
  change_summary: ChangeSummary; high_impact: Array<{ reason: string; holding_id?: string; position_id?: string }>;
  challenge: string | null
}
export type CommitRequest = Pick<ConfirmationPreview, 'candidate' | 'base_revisions' | 'base_generation' |
  'preview_id' | 'content_hash' | 'preview_binding' | 'challenge'>
/** WU-029 owns this minimal client option; consumers never set arbitrary headers. */
export interface ManualTransport {
  request<T = unknown>(path: string, options?: { method?: 'GET' | 'POST'; body?: unknown; idempotencyKey?: string }): Promise<T>
}
export const money = (value = ''): ExactValue => ({ value, unit: 'CNY', scale: 2 })
export const fundUnits = (value = ''): ExactValue => ({ value, unit: 'fund_units', scale: 6 })
export function identity(value: ManualChange | CarrySelection): string {
  return 'position_id' in value ? value.position_id : value.holding_id
}
export function facts(context: ManualContext): Fact[] { return context.cash_positions ?? context.holdings ?? [] }
export { copyDraft as copy } from '../commands/intent'
