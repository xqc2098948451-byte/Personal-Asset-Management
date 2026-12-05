"""WU024 asset and WU025 risk/goal GET resources under the existing v1 prefix."""
from django.urls import path, re_path
from . import overview, holdings, equity, bonds, gold, cash, risk, goals, history
from . import history_mutations
from . import system, bond_market, calendars
from . import quote_diagnostic
from .daily_references import daily_references
from . import fund_checks
from .fund_fees import fund_fees
from .fund_returns import fund_returns
from .fund_product_summary import fund_product_summary
from .dividend_research import dividend_research
from .dividend_returns import dividend_returns
from .gold_pool import gold_pool
from .purchase_monitor import purchase_monitor
from .purchase_overrides import purchase_overrides
from .finance import financial_state, coverage, installment_preview, settle_expense, repay_liability
from . import bond_trial
from . import dca_deductions

app_name = 'asset_read'
urlpatterns = [
    path('finance/state/', financial_state, name='financial-state'),
    path('finance/installments/preview/', installment_preview, name='installment-preview'),
    path('finance/expenses/settle/', settle_expense, name='expense-settlement'),
    path('finance/liabilities/repay/', repay_liability, name='liability-repayment'),
    path('finance/coverage/', coverage, name='financial-coverage'),
    path('bonds/trial/context/', bond_trial.context, name='bond-trial-context'),
    path('bonds/trial/', bond_trial.calculate, name='bond-trial'),
    path('fund-product-summary/', fund_product_summary, name='fund-product-summary'),
    path('equity/dividend-research/', dividend_research, name='dividend-research'),
    path('equity/dividend-returns/', dividend_returns, name='dividend-returns'),
    path('fund-fees/', fund_fees, name='fund-fees'),
    path('fund-purchase-monitor/', purchase_monitor, name='fund-purchase-monitor'),
    path('market-references/', daily_references, name='market-references'),
    path('system/health/', system.health, name='system-health'),
    path('system/settings/', system.settings, name='system-settings'),
    # Use the managed-account middleware's system-settings access policy. The
    # capture keeps reversing the ordinary settings URL unambiguous.
    re_path(r'^system/(?P<resource>purchase-overrides)/$', purchase_overrides, name='system-settings'),
    path('holdings/<uuid:holding_id>/fund-check/', fund_checks.holding_day, name='holding-fund-check'),
    path('system/fund-checks/', fund_checks.fund_checks, name='fund-checks'),
    path('calendars/', calendars.calendar_metadata, name='calendars'),
    path('history/', history.history_list, name='history-list'),
    path('history/snapshots/<uuid:id>/', history.snapshot_detail, name='history-snapshot'),
    path('history/reports/<uuid:id>/', history.report_detail, name='history-report'),
    path('history/snapshots/<uuid:id>/amendments/preview/', history_mutations.snapshot_preview, name='history-snapshot-preview'),
    path('history/snapshots/<uuid:id>/amendments/commit/', history_mutations.snapshot_commit, name='history-snapshot-commit'),
    path('history/reports/<uuid:id>/amendments/preview/', history_mutations.report_preview, name='history-report-preview'),
    path('history/reports/<uuid:id>/amendments/commit/', history_mutations.report_commit, name='history-report-commit'),
    path('overview/', overview.overview, name='overview'),
    path('holdings/', holdings.holdings, name='holdings'),
    path('equity/', equity.equity, name='equity'),
    path('equity/fund-pool/', equity.fund_pool, name='fund-pool'),
    path('equity/fund-returns/', fund_returns, name='fund-returns'),
    path('bonds/', bonds.bonds, name='bonds'),
    path('bonds/market-data/', bond_market.market_data, name='bond-market-data'),
    path('bonds/quotes/', bonds.quotes, name='bond-quotes'),
    path('bonds/quote-diagnostic/', quote_diagnostic.diagnostic, name='bond-quote-diagnostic'),
    path('bonds/cashflows/', bonds.cashflows, name='bond-cashflows'),
    path('gold/', gold.gold, name='gold'),
    path('gold/fund-pool/', gold_pool, name='gold-fund-pool'),
    path('cash/', cash.cash, name='cash'),
    path('cash/calibration/', cash.calibrate, name='cash-calibration'),
    path('cash/calibration-context/', cash.calibration_context, name='cash-calibration-context'),
    path('cash/events/', cash.record_event, name='cash-event'),
    path('cash/salary/credit/', cash.credit_salary, name='salary-credit'),
    path('cash/command-context/', cash.command_context, name='cash-command-context'),
    path('cash/dca-deductions/', dca_deductions.deductions, name='cash-dca-deductions'),
    path('cash/dca-bindings/', dca_deductions.binding, name='cash-dca-binding'),
    path('cash/dca-deductions/<uuid:deduction_id>/reverse/', dca_deductions.reverse, name='cash-dca-reverse'),
    path('risk/', risk.risk, name='risk'),
    path('goals/', goals.goals, name='goals'),
]
