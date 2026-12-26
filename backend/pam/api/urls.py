"""WU024 asset and WU025 risk/goal GET resources under the existing v1 prefix."""
from functools import wraps

from .common import endpoint_path
from . import overview, holdings, equity, bonds, gold, cash, risk, goals, history
from . import export, performance, portfolio_trial
from . import history_mutations
from . import system, system_monitor, monitor_impact, bond_market, calendars
from . import quote_diagnostic
from .daily_references import daily_references
from . import fund_checks
from . import fund_statements
from .fund_fees import fund_fees
from .fund_returns import fund_returns
from .fund_product_summary import fund_product_summary
from .dividend_research import dividend_research
from .dividend_returns import dividend_returns
from .gold_pool import gold_pool
from .purchase_monitor import purchase_monitor
from .purchase_overrides import purchase_overrides
from .finance import financial_state, coverage, coverage_timeline, installment_preview, settle_expense, repay_liability
from . import bond_trial
from . import dca_deductions

def _read_without_heartbeat(handler):
    """Successful polling reads must not extend the DB-backed idle timeout."""
    @wraps(handler)
    def read(request):
        response = handler(request)
        # OwnerSessionMiddleware has already validated the session. Preserve
        # normal middleware handling for logout, expiry and rejected requests.
        if request.method == 'GET' and response.status_code == 200 and hasattr(request, 'session'):
            request.session.modified = False
        return response
    return read


app_name = 'asset_read'
urlpatterns = [
    endpoint_path('portfolio/trial/scenarios/', portfolio_trial.scenarios, name='portfolio-scenarios', methods=('post',)),
    endpoint_path('equity/overlap/', equity.overlap, name='equity-overlap', methods=('post',)),
    endpoint_path('equity/portfolio-disclosures/', _read_without_heartbeat(equity.portfolio_disclosures),
                  name='equity-portfolio-disclosures'),
    endpoint_path('fund-statements/preview/', fund_statements.preview, name='fund-statement-preview', methods=('post',)),
    endpoint_path('portfolio/trial/plan/', _read_without_heartbeat(portfolio_trial.plan),
                  name='portfolio-trial-plan', methods=('get', 'post')),
    endpoint_path('portfolio/trial/', portfolio_trial.trial, name='portfolio-trial', methods=('post',)),
    endpoint_path('finance/state/', financial_state, name='financial-state', methods=('get', 'post')),
    endpoint_path('finance/installments/preview/', installment_preview, name='installment-preview', methods=('post',)),
    endpoint_path('finance/expenses/settle/', settle_expense, name='expense-settlement', methods=('post',)),
    endpoint_path('finance/liabilities/repay/', repay_liability, name='liability-repayment', methods=('post',)),
    endpoint_path('finance/coverage/', coverage, name='financial-coverage'),
    endpoint_path('finance/coverage/timeline/', _read_without_heartbeat(coverage_timeline), name='financial-coverage-timeline'),
    endpoint_path('bonds/trial/context/', bond_trial.context, name='bond-trial-context'),
    endpoint_path('bonds/trial/', bond_trial.calculate, name='bond-trial', methods=('post',)),
    endpoint_path('fund-product-summary/', fund_product_summary, name='fund-product-summary'),
    endpoint_path('equity/dividend-research/', dividend_research, name='dividend-research'),
    endpoint_path('equity/dividend-returns/', dividend_returns, name='dividend-returns'),
    endpoint_path('fund-fees/', fund_fees, name='fund-fees'),
    endpoint_path('fund-purchase-monitor/', purchase_monitor, name='fund-purchase-monitor'),
    endpoint_path('market-references/', daily_references, name='market-references'),
    endpoint_path('system/health/', system.health, name='system-health'),
    endpoint_path('system/monitor/timeline/', system_monitor.timeline, name='system-monitor-timeline'),
    endpoint_path('system/monitor/lineage/', monitor_impact.lineage, name='system-monitor-lineage'),
    # Previously: Share the monitor ACL name. Keep runs last so reverse('asset_read:system-monitor-runs') remains stable.
    endpoint_path('system/monitor/sources/', system_monitor.sources, name='system-monitor-sources'),
    endpoint_path('system/monitor/runs/', system_monitor.runs, name='system-monitor-runs'),
    endpoint_path('system/monitor/runs/<uuid:run_id>/', system_monitor.run_detail, name='system-monitor-run-detail'),
    endpoint_path('system/settings/', system.settings, name='system-settings'),
    # Use the managed-account middleware's system-settings access policy. The
    # capture keeps reversing the ordinary settings URL unambiguous.
    endpoint_path(r'^system/(?P<resource>purchase-overrides)/$', purchase_overrides, name='system-settings', methods=('get', 'post'), regex=True),
    endpoint_path('holdings/<uuid:holding_id>/fund-check/', fund_checks.holding_day, name='holding-fund-check'),
    endpoint_path('system/fund-checks/', fund_checks.fund_checks, name='fund-checks'),
    endpoint_path('calendars/', calendars.calendar_metadata, name='calendars'),
    endpoint_path('history/', history.history_list, name='history-list'),
    endpoint_path('history/snapshots/<uuid:id>/', history.snapshot_detail, name='history-snapshot'),
    endpoint_path('history/reports/<uuid:id>/', history.report_detail, name='history-report'),
    endpoint_path('history/snapshots/<uuid:id>/amendments/preview/', history_mutations.snapshot_preview, name='history-snapshot-preview', methods=('post',)),
    endpoint_path('history/snapshots/<uuid:id>/amendments/commit/', history_mutations.snapshot_commit, name='history-snapshot-commit', methods=('post',)),
    endpoint_path('history/reports/<uuid:id>/amendments/preview/', history_mutations.report_preview, name='history-report-preview', methods=('post',)),
    endpoint_path('history/reports/<uuid:id>/amendments/commit/', history_mutations.report_commit, name='history-report-commit', methods=('post',)),
    endpoint_path('overview/bootstrap/', overview.bootstrap, name='overview-bootstrap'),
    endpoint_path('overview/', overview.overview, name='overview'),
    endpoint_path('performance/', performance.performance, name='performance'),
    endpoint_path('export/', export.export_ledger, name='export'),
    endpoint_path('holdings/', holdings.holdings, name='holdings'),
    endpoint_path('equity/', equity.equity, name='equity'),
    endpoint_path('equity/fund-pool/', equity.fund_pool, name='fund-pool'),
    endpoint_path('equity/fund-returns/', fund_returns, name='fund-returns'),
    endpoint_path('bonds/', bonds.bonds, name='bonds'),
    endpoint_path('bonds/market-data/', bond_market.market_data, name='bond-market-data'),
    endpoint_path('bonds/quotes/', bonds.quotes, name='bond-quotes'),
    endpoint_path('bonds/quote-diagnostic/', quote_diagnostic.diagnostic, name='bond-quote-diagnostic'),
    endpoint_path('bonds/cashflows/', bonds.cashflows, name='bond-cashflows'),
    endpoint_path('gold/', gold.gold, name='gold'),
    endpoint_path('gold/fund-pool/', gold_pool, name='gold-fund-pool'),
    endpoint_path('cash/', cash.cash, name='cash'),
    endpoint_path('cash/reconciliation/', _read_without_heartbeat(cash.reconciliation), name='cash-reconciliation'),
    endpoint_path('cash/calibration/', cash.calibrate, name='cash-calibration', methods=('post',)),
    endpoint_path('cash/calibration-context/', cash.calibration_context, name='cash-calibration-context'),
    endpoint_path('cash/events/', cash.record_event, name='cash-event', methods=('post',)),
    endpoint_path('cash/salary/credit/', cash.credit_salary, name='salary-credit', methods=('post',)),
    endpoint_path('cash/command-context/', cash.command_context, name='cash-command-context'),
    endpoint_path('cash/dca-deductions/', dca_deductions.deductions, name='cash-dca-deductions'),
    endpoint_path('cash/dca-bindings/', dca_deductions.binding, name='cash-dca-binding', methods=('post',)),
    endpoint_path('cash/dca-deductions/<uuid:deduction_id>/reverse/', dca_deductions.reverse, name='cash-dca-reverse', methods=('post',)),
    endpoint_path('risk/', risk.risk, name='risk'),
    endpoint_path('goals/', goals.goals, name='goals'),
]
