import { ApiError } from '../../api/client'

type Message = readonly [reason: string, action: string]
const reload = '请重新读取最新资料后再操作'
const preview = '请核对最新资料后重新预览'
const checkInput = '请核对输入后重试'
const checkCash = '请核对余额记录与实际业务日期'
const checkSchedule = '请核对资料日期及合同还款计划'
const rebase = '请刷新基线并核对保留的草稿'
const login = '请重新登录'
const assertion: Message = ['登录已失效或没有访问权限', login]
const stale: Message = ['资料版本已变更', rebase]
const cashAccount: Message = ['所选现金账户已不可用', '请核对现金账户并重新选择']
const invalidInput: Message = ['请求未被接受，提交内容未通过校验', checkInput]
const cashBaseline: Message = ['尚未建立现金余额基线', '请先在现金页校对余额']
const insufficient: Message = ['可用现金不足', '请核对余额及实际付款金额，必要时更换资金账户']
const messages: Readonly<Record<string, Message>> = {
  AUTH_REQUIRED: assertion, SESSION_EXPIRED: assertion, OWNER_REQUIRED: assertion,
  ACCOUNT_SESSION_CHANGED: ['当前账户会话已变化', login],
  CSRF_FAILED: ['提交安全校验未通过', '请刷新页面后重新确认'],
  FORBIDDEN: ['当前账户没有操作权限', '请核对当前账户及其权限'],
  NOT_FOUND: ['所请求的记录已不可用', reload],
  INVALID_REQUEST: invalidInput, REQUEST_REJECTED: invalidInput,
  INVALID_EXACT_VALUE: ['数值格式、单位或精度未通过校验', checkInput],
  INVALID_IDEMPOTENCY_KEY: ['请求标识无效', '请重新生成确认请求'],
  IDEMPOTENCY_CONFLICT: ['该请求标识已用于不同的提交内容', '请先核对原操作结果'],
  STALE_GENERATION: stale, STALE_REVISION: stale, STALE_FINANCIAL_REVISION: stale,
  INVALID_PREVIEW: ['预览已过期或无法核验', '请重新生成预览'],
  PREVIEW_EXPIRED: ['预览已过期', '请重新生成预览'],
  PREVIEW_ABANDONED: ['原预览已撤回', '请重新生成预览'],
  PREVIEW_OWNER_OR_HASH_DIFFERS: ['确认内容与原预览不一致', preview],
  CASH_BASELINE_UNSET: cashBaseline,
  SALARY_BASELINE_REQUIRED: ['缺少当日尚未使用的工资入账前余额校对', '请先校对入账前余额，再登记工资'],
  CASHFLOW_DATE_BEFORE_LATEST: ['提交日期早于最近现金记录', checkCash],
  CASHFLOW_DATE_IN_FUTURE: ['现金业务日期晚于北京时间当天', '请选择实际发生日期'],
  INVALID_CASHFLOW_DATE: ['现金业务日期无效', checkCash],
  INVALID_CASHFLOW_AMOUNT: ['现金业务金额无效', '请核对实际发生的金额'],
  INVALID_CASHFLOW_REQUEST: invalidInput,
  INVALID_CASHFLOW_TRANSITION: ['现金账本无法登记本笔款项', '请先核对现金余额及本期登记状态'],
  INVALID_CASHFLOW_RECONCILIATION: ['余额校对与现金流水不匹配', '请核对余额和对应流水后重试'],
  INVALID_CASH_CALIBRATION: ['余额校对资料未通过校验', '请核对日期、各账户余额及已付支出'],
  ALL_CASH_ACCOUNTS_REQUIRED: ['余额校对缺少现金账户', '请重新读取账户列表并逐一填写余额'],
  UNSUPPORTED_CASH_CURRENCY: ['现金账户币种超出支持范围', '请使用人民币账户'],
  CASH_ACCOUNT_REVISION_REQUIRED: ['缺少现金账户的最新版本依据', reload],
  SETTLEMENT_CASH_ACCOUNT_UNAVAILABLE: cashAccount, DCA_CASH_ACCOUNT_UNAVAILABLE: cashAccount,
  INSUFFICIENT_SETTLEMENT_CASH: insufficient,
  SETTLEMENT_CASH_RANGE: ['结算后的现金余额超出可保存范围', '请核对账户余额和本次结算金额'],
  CASH_ACCOUNT_NONZERO: ['现金账户余额尚未归零', '请先校对该账户余额，归零后再删除'],
  CASH_ACCOUNT_BOUND_TO_DCA: ['该现金账户仍绑定着生效中的定投计划', '请先在「定投扣款管理」中更换或解绑扣款账户'],
  CASH_ACCOUNT_ARCHIVED: ['此账户已归档', '请刷新账户列表'],
  CASH_PENDING_RECONCILIATION_REQUIRED: ['仍有待校对的模拟扣款', '请先关联实际投资或撤销待确认模拟'],
  CASH_SIMULATION_DATE_CLOSED: ['所选日期无法执行模拟定投', '请核对开放日和定投计划'],
  CASH_SIMULATION_PLAN_UNAVAILABLE: ['模拟定投计划已不可用', '请刷新并核对定投计划'],
  CASH_SIMULATION_UNSET: ['尚未找到待处理的模拟定投', '请重新读取扣款流水'],
  DCA_PLAN_REMOVED: ['此计划已删除', '请刷新计划列表'],
  DCA_DATE_BEFORE_CURRENT: ['最新计划的事实日期晚于本次操作日期', '请核对计划日期'],
  DCA_DEDUCTION_NOT_REVERSIBLE: ['这笔定投扣款无法撤销', '请核对扣款流水和实际投资的关联状态'],
  DCA_FEE_REQUIRES_REVIEW: ['定投费用尚未核验', '请核对适用费率后重试'],
  DCA_SCHEDULE_REQUIRES_REVIEW: ['定投日期缺少有效日历依据', '请核对开放日及计划日期'],
  DCA_SOURCE_REVIEW_REQUIRED: ['定投缺少已核验的来源资料', '请核对基金公告及适用条款'],
  DCA_PURCHASE_TERMS_REQUIRED: ['缺少定投申购条款', '请补全渠道及申购规则'],
  INVALID_DCA_PURCHASE_TERMS: ['定投申购条款未通过校验', '请核对申购渠道、费率和限额'],
  SALARY_ALREADY_RECORDED: ['该期间工资已登记入账', '请查看现金流水'],
  SALARY_ALREADY_INCLUDED: ['该期间工资已计入余额', '请查看余额校对记录'],
  SALARY_CASH_ACCOUNT_REQUIRED: ['尚未设置工资入账账户', '请先设置并保存工资入账账户'],
  SALARY_ACCOUNT_COMMAND_REQUIRED: ['工资入账需要关联现金账户', '请使用工资入账入口登记'],
  EXPLICIT_DATED_SALARY_STATUS_REQUIRED: ['未确认余额是否包含所选日期对应的工资', '请选择实际工资状态后保存'],
  FIXED_EXPENSE_ALREADY_SETTLED: ['本期支出已结清', '请查看该期付款记录'],
  PAYMENT_ALREADY_RECORDED: ['本期付款已登记', '请查看该期付款记录'],
  FIXED_EXPENSE_UNAVAILABLE: ['该固定支出已不可用', '请刷新固定支出列表'],
  INVALID_MONTHLY_EXPENSE_CALIBRATION: ['支出明细或付款依据未通过校验', '请核对支出项目、金额和余额校对依据'],
  EXPLICIT_EXPENSE_SETTLEMENT_REQUIRED: ['本次操作缺少明确的付款确认', '请核实实际付款后再登记'],
  INVALID_PAYMENT_FACTS: ['付款资料未通过校验', '请核对付款日期、实付金额及付款账户'],
  INVALID_OBLIGATION_ID: ['未找到对应的支出或负债项目', reload],
  INVALID_FINANCIAL_STATE: ['财务预测资料未通过校验', checkSchedule],
  FINANCIAL_DATE_IN_FUTURE: ['资料日期晚于北京时间当天', checkSchedule],
  FINANCIAL_DATE_BEFORE_CURRENT: ['资料日期早于当前有效版本', checkSchedule],
  INVALID_INSTALLMENT_SCHEDULE: ['合同还款计划未通过校验', checkSchedule],
  INVALID_INSTALLMENT_INDEX: ['还款期次无效', '请按最新还款计划选择期次'],
  INVALID_LIABILITY_PRINCIPAL: ['归还本金未通过校验', '请核对还款凭据及剩余本金'],
  LIABILITY_PRINCIPAL_REQUIRED: ['缺少本期归还的本金', '请核对本期归还的本金和剩余本金'],
  LIABILITY_UNAVAILABLE: ['该负债合同已不可用', reload],
  LIABILITY_INSTALLMENT_OUT_OF_SEQUENCE: ['还款期次与当前计划不一致', '请刷新还款计划并按顺序确认'],
  LIABILITY_INSTALLMENT_AMOUNT_MISMATCH: ['实付金额或本金与已保存的本期本息不符', '请核对合同还款计划及实际付款凭据'],
  SETTLEMENT_DATE_IN_FUTURE: ['实际结算日期不能晚于北京时间当天', '请按真实成交或回款日期填写'],
  SETTLEMENT_AFTER_AS_OF: ['结算日期晚于本次资料日期', '请核对结算和资料日期'],
  SETTLEMENT_BOND_LOTS_MISMATCH: ['购买批次与实际交易不一致', '请核对各批次成交记录并重新预览'],
  INVALID_PURCHASE_LOTS: ['买入批次资料不完整或无效', '请逐笔核对批次日期、数量和金额'],
  PURCHASE_LOTS_BALANCE_MISMATCH: ['买入批次合计与当前持仓不一致', '请核对批次合计及持仓数量'],
  INVALID_LOT_ALLOCATION: ['批次分摊未通过校验', '请核对各批次的实际成交数量'],
  SELL_EXCEEDS_HOLDING: ['卖出份额超过当前持仓', '请核对最新持仓和实际成交份额'],
  SELL_QUANTITY_MISMATCH: ['卖出数量与持仓变动不一致', '请核对成交数量后重新预览'],
  BUY_QUANTITY_OR_COST_MISMATCH: ['买入数量或成本与成交不一致', '请核对成交凭据后重新预览'],
  BOND_FACE_MINOR_PRECISION: ['债券卖出份额最多填写四位小数', '请核对成交面额精度'],
  QUANTITY_CONVERSION_MISMATCH: ['填写的数量与换算后的面额不一致', '请核对数量、面额及单位'],
  INVALID_REDUCTION_QUANTITY: ['减仓份额必须大于零且小于当前持仓', '请核对剩余份额，全部卖出请使用清仓操作'],
  HOLDING_NOT_CLEARED: ['持仓仍有份额、成本或在途项目', '请完成清仓和校对后再操作'],
  HOLDING_UNAVAILABLE_FOR_SETTLEMENT: ['当前持仓已变化', reload],
  EXISTING_HOLDING_REQUIRED: ['本次交易缺少可关联的持仓', '请重新选择持仓'],
  HOLDING_PENDING_SETTLEMENT: ['此基金还有待核验的模拟扣款', '请先处理相应的扣款流水'],
  SETTLEMENT_PENDING_POSITION: ['该持仓还有在途金额或份额', '请先完成在途校对'],
  HOLDING_ACTIVE_INDEPENDENT_PLAN: ['此基金还有启用的定投计划', '请先停用或删除计划'],
  INVALID_FULL_CLOSE: ['清仓资料未通过校验', '请核对全部成交份额、净到账金额和收款账户'],
  INVESTMENT_CONFIRMATION_REQUIRED: ['投资变动缺少实际结算确认', '请通过交易结算入口提交实际成交资料'],
  ACTUAL_INVESTMENT_CONFIRMATION_REQUIRED: ['缺少实际投资确认', '请先核对真实成交并关联对应的持仓'],
  BOND_SETTLEMENT_REQUIRED: ['债券持仓变动缺少结算资料', '请填写实际成交或回款凭据'],
  SINGLE_INVESTMENT_SETTLEMENT_REQUIRED: ['一次只能确认一笔投资结算', '请逐笔提交实际交易'],
  EXISTING_SETTLEMENT_IDENTITY_FIXED: ['现有结算的关联标识无法更改', '请重新读取原结算记录'],
  INVALID_SETTLEMENT_FACT: ['结算事实未通过校验', '请核对日期、实际金额及关联持仓'],
  INVALID_SETTLEMENT_KIND: ['结算类型无效', '请按实际交易选择结算类型'],
  INVALID_SETTLEMENT_MODULE_OR_KIND: ['结算类型与资产不匹配', '请核对资产和交易类型'],
  INVALID_SETTLEMENT_AMOUNT_OR_KIND: ['结算金额或类型未通过校验', '请核对实际成交或回款金额及交易类型'],
  INVALID_SETTLEMENT_OPERATION: ['结算操作未通过校验', preview],
  COUPON_QUANTITY_MUST_BE_ZERO: ['付息结算的份额变化须为零', '请核对交易类型及回款凭据'],
  COUPON_MUST_NOT_CHANGE_HOLDING: ['付息结算与持仓变动不一致', '请核对付息金额与持仓数量'],
  PROPORTIONAL_COST_MISMATCH: ['剩余成本与减仓比例不一致', '请核对成交份额后重新预览'],
  DERIVED_FUND_COST_OUT_OF_RANGE: ['计算出的基金成本超出可保存范围', '请核对报告金额和持仓份额'],
  INVALID_REPORTED_FUND_VALUE: ['基金报告金额未通过校验', '请核对来源凭据及金额'],
  REPORTED_FUND_COST_MISMATCH: ['填写的基金成本与报告金额不一致', '请核对报告中的成本依据'],
  HISTORICAL_FUND_CHECK_REQUIRED: ['缺少对应日期的基金核验依据', '请先核对该日的基金资料'],
  INVALID_DATED_FUND_CHECK: ['按日期核验的基金依据无效', '请重新选择日期并核验基金资料'],
  INVALID_FUND_CHECK_DATE: ['基金核验日期无效', '请填写有效的事实日期'],
  STALE_FUND_CHECK_BASIS: ['基金核验依据已变更', '请重新核验基金资料后再预览'],
}

const fieldNames: Readonly<Record<string, string>> = {
  as_of: '资料日期', as_of_date: '业务日期', base_generation: '资料代次', base_revision: '资料版本',
  base_revisions: '原始记录版本', amount: '金额', kind: '业务类型', module: '资产类别', label: '项目名称',
  holding_id: '持仓', holding_revision: '持仓版本', position_id: '账户', cash_revision: '现金记录版本',
  cash_position_id: '现金账户', cash_revision_id: '现金账户版本', salary_cash_position_id: '工资入账账户',
  'accounts.revision_id': '现金账户版本', 'accounts.amount': '账户余额',
  currency: '币种', quantity: '交易数量', 'quantity.face_amount': '债券面额', scale: '小数精度',
  'quantity.original_units': '原始交易数量', 'quantity.face_value_per_unit': '每单位面额',
  idempotency_key: '请求标识', settled: '付款状态', expense_id: '支出项目', debt_id: '负债合同',
  simulation_id: '模拟定投扣款', actual_revision_id: '实际成交记录版本', plan_id: '定投计划',
  installment_index: '还款期次', principal_minor: '本期归还本金', payment_minor: '本期还款金额',
  'liabilities.principal_minor': '剩余本金', 'liabilities.payment_minor': '每期还款额', liabilities: '负债明细',
  salary_day: '工资入账日', salary_minor: '工资金额', salary_in_balance: '工资是否计入余额',
  fixed_expense_minor: '固定支出金额', monthly_dca_minor: '月度定投金额', remaining_dca_minor: '剩余定投金额',
  expense_budget: '支出预算', payload: '提交资料',
}
const numeric = (value: unknown): string | undefined => {
  const scalar = typeof value === 'number' && Number.isFinite(value) ? String(value) : value
  return typeof scalar === 'string' && /^-?\d{1,24}(?:\.\d{1,12})?$/.test(scalar) ? scalar : undefined
}
const date = (value: unknown) => typeof value === 'string' && /^\d{4}-\d{2}(?:-\d{2})?$/.test(value) ? value : undefined
const fieldName = (value: unknown) => typeof value === 'string' && /^[\w.[\]]{1,80}$/.test(value)
  ? (Object.hasOwn(fieldNames, value) ? fieldNames[value] : value) : undefined

function detailText(details: NonNullable<ApiError['details']>) {
  const latest = date(details.latest_date), submitted = date(details.submitted_date), period = date(details.period)
  const available = numeric(details.available_amount), required = numeric(details.required_amount)
  const expected = numeric(details.expected_installment), installment = numeric(details.submitted_installment ?? details.installment_index)
  const currentGeneration = numeric(details.current_generation), submittedGeneration = numeric(details.submitted_generation)
  const field = fieldName(details.field)
  const missing = Array.isArray(details.missing_fields) ? details.missing_fields.map(fieldName).filter(Boolean) : []
  const scale = numeric(details.allowed_scale ?? details.expected_scale)
  const unit = details.expected_unit === 'CNY' ? '人民币'
    : details.expected_unit === 'fund_units' ? '基金份额' : undefined
  return [
    latest && `最近记录日期 ${latest}`, submitted && `提交日期 ${submitted}`, period && `所属期间 ${period}`,
    available && `可用金额 ${available} 元`, required && `应付金额 ${required} 元`,
    expected ? `应确认第 ${expected} 期` : details.expected_installment === null ? '还款计划中已无待确认期次' : undefined,
    installment && `本次提交第 ${installment} 期`, currentGeneration && `当前代次 ${currentGeneration}`,
    submittedGeneration && `提交代次 ${submittedGeneration}`, field && `涉及字段「${field}」`,
    missing.length ? `缺少「${missing.join('、')}」` : undefined, unit && `应使用${unit}`, scale && `允许小数位数 ${scale}`,
  ].filter(Boolean).join('，')
}

const readFailures: Readonly<Record<string, Message>> = {
  READ_TIMEOUT: ['资料读取超时', '请重试读取，已有内容保留'],
  INCONSISTENT_RUN: ['数据批次或策略不一致', '请重新读取后查看'],
  CURRENT_ASSESSMENT_UNAVAILABLE: ['当前估值暂不可用', '请重试读取，也可通过录入入口提交事实'],
  INVALID_RESPONSE: ['返回数据不符合已发布合同', '请重新读取后重试'],
  INVALID_BASE_REVISIONS: ['未取得记录的版本依据', reload],
}

/** Use the caller's recovery action when a write may already have committed. */
export function formatError(error: unknown, nextAction?: string): string {
  const render = ([reason, action]: Message, details = '') =>
    `${reason}${details ? `（${details}）` : ''}，${(nextAction ?? action).replace(/。$/, '')}。`
  if (!(error instanceof ApiError)) return render(['网络或数据读取失败', '请稍后重试'])
  const { code, status, details } = error
  if (status >= 400 && status < 500) {
    const rejected: Message = status === 409 ? ['当前资料与请求存在业务冲突', reload]
      : status === 401 ? assertion : status === 403 ? messages.FORBIDDEN! : status === 404 ? messages.NOT_FOUND! : invalidInput
    const businessCode = code === 'INVALID_CASHFLOW_TRANSITION' &&
      (details?.reason === 'SALARY_BASELINE_REQUIRED' || details?.reason === 'INSUFFICIENT_SETTLEMENT_CASH') ? details.reason : code
    const entry = Object.hasOwn(messages, businessCode) ? messages[businessCode]!
      : code === 'INVALID_RESPONSE' ? readFailures.INVALID_RESPONSE! : rejected
    const scoped: Message = entry === insufficient && details?.balance_scope === 'cash_account'
      ? ['所选现金账户的可用余额不足', entry[1]]
      : entry === insufficient && details?.balance_scope === 'cash_book' ? ['现金账本的可用余额不足', entry[1]] : entry
    return render(scoped, details ? detailText(details) : '')
  }
  if (Object.hasOwn(readFailures, code)) return render(readFailures[code]!)
  if (status >= 500) return render(['服务暂时不可用', '请稍后重试'], /^[A-Z][A-Z_0-9]{0,127}$/.test(code) ? code : '')
  return render(['网络或数据读取失败', '请稍后重试'])
}
