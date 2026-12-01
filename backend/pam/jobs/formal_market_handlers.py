"""Compose the original public collectors under a formal run capability."""

from datetime import date
from functools import wraps
from pathlib import Path

from django.utils import timezone

from pam.core.transactions import run_short_write
from pam.market.bond_quotes import OwnerTimezonePolicy
from pam.market.collection_reports import write_collection_report
from pam.market.confirmed_bonds import ConfirmedBondCollectors
from pam.market.evidence import BodyStore
from pam.market.fund_live_collectors import LiveFundCollectors
from pam.market.gold_scope import JOB_KEYS as GOLD_JOB_KEYS
from pam.market.official_transport import GenericOfficialSourceTransport
from pam.market.quote_navigation import make_navigation_capture
from pam.market.retention import OwnerRegistry
from pam.market.source_policy import SourceCoordinator

from .calendars import calendar_handler
from .collection_context import check as check_worker
from .collection_entry import fx_handler, serial_bond, yield_handler
from .collection_schedule import ANNOUNCEMENT_GROUP_JOBS, ANNOUNCEMENT_JOB, FX_JOB, ROLLING_ANNOUNCEMENT_JOBS
from .dividend_fees import dividend_fee_handler
from .dividend_nav import dividend_nav_handler
from .dividend_returns import dividend_return_handler
from .fund_product_summary import product_summary_handler
from .fund_returns import return_handler
from .gold import gold_handler
from .market_refresh import MarketJobFailure
from .models import JobRun
from .scheduler import _check_context


ABC_BROWSER = Path('/opt/pam-wu042/chromium-1248/chrome-headless-shell-linux64/chrome-headless-shell')


def _bond_handler(store, scope_checker, reporter, owner_ids):
    def run(context):
        coordinator = SourceCoordinator()
        slot = JobRun.objects.values_list('scheduled_slot', flat=True).get(pk=context.ref.run_id)
        coordinator._bind_approved_slot(slot)
        capture = make_navigation_capture(store, binary=ABC_BROWSER, transport=GenericOfficialSourceTransport(coordinator))
        collector = ConfirmedBondCollectors(
            store, OwnerRegistry(), scope_checker=scope_checker, clock=timezone.now, quote_capture=capture,
            reporter=reporter, timezone_policy=OwnerTimezonePolicy(date(2026, 10, 19), None),
            reference_enrichment=True, reference_owner_ids=owner_ids,
        )
        collector.reference_missing_only = True

        def quotes(ctx):
            try:
                return collector.quotes(ctx)
            except MarketJobFailure as exc:
                failure = getattr(capture, 'last_failure', None)
                if exc.category != 'SOURCE_CAPTURE_FAILED' or not failure:
                    raise
                reason = failure['reason']
                if reason == 'CDP_TIMEOUT' and failure['last_cdp_method'] == 'Page.navigate':
                    raise MarketJobFailure('SOURCE05_NAV_TIMEOUT') from None
                category = {
                    'CDP_TIMEOUT': 'SOURCE05_CDP_TIMEOUT', 'UI_CAPTURE_TIMEOUT': 'SOURCE05_UI_TIMEOUT',
                    'QUOTE_WIRE_TIMEOUT': 'SOURCE05_WIRE_TIMEOUT', 'QUOTE_HTTP_STATUS': 'SOURCE05_HTTP_STATUS',
                    'QUOTE_SCHEMA_SECURITY': 'SOURCE05_SCHEMA_REJECTED', 'CLOSE_UNKNOWN': 'SOURCE05_CLOSE_UNKNOWN',
                }.get(reason)
                if category:
                    raise MarketJobFailure(category) from None
                raise

        def references(ctx):
            from pam.market.bond_metric_store import refresh_metrics

            outcome = collector.contracts(ctx)
            refresh_metrics(store, at=timezone.now(), guard=lambda: scope_checker(ctx, 'publication'),
                            write_guard=lambda: _check_context(ctx), progress_guard=check_worker)
            return outcome

        return serial_bond(quotes, references)(context)

    return run


def build_formal_market_handlers(profile):
    """Build only public jobs. The formal runtime owns admission and scheduling."""
    body_root = profile.data_root / 'raw-bodies'
    if not body_root.is_dir() or body_root.is_symlink():
        raise ValueError('FORMAL_MARKET_BODY_ROOT')
    scope_checker = profile.check_job_scope
    owner_ids = profile.owner_ids
    store = BodyStore(body_root)

    def reporter(context, report):
        scope_checker(context, 'publication')
        return write_collection_report(profile, context, report)

    def fund_handler(operation, **scope):
        def run(context):
            def initialize():
                _check_context(context)
                return LiveFundCollectors(store, OwnerRegistry(), scope_checker=scope_checker, clock=timezone.now,
                                          reporter=reporter)

            # First-slot fund workers share the same durable NAV protection owner.
            funds = run_short_write(initialize, idempotent=True, max_attempts=3)
            if operation == 'nav':
                funds.collection_owner_ids = owner_ids()
            return getattr(funds, operation)(context, **scope)

        return run

    def authorized(handler):
        @wraps(handler)
        def run(context):
            scope_checker(context, 'callback')
            result = handler(context)
            scope_checker(context, 'publication')
            return result

        return run

    guard = {'scope_checker': scope_checker}
    book_scope = {'owner_ids': owner_ids, **guard}
    handlers = {
        'fund-nav-refresh': fund_handler('nav'),
        'fund-universe-refresh': fund_handler('universe'),
        ANNOUNCEMENT_JOB: fund_handler('constraints'),
        'fund-product-summary-refresh': product_summary_handler(None, store, OwnerRegistry(), **guard),
        'fund-return-refresh': return_handler(profile, **guard),
        'dividend-nav-refresh': dividend_nav_handler(profile, **book_scope),
        'dividend-metadata-refresh': dividend_nav_handler(profile, metadata=True, **guard),
        'dividend-return-refresh': dividend_return_handler(profile, **guard),
        'dividend-fee-refresh': dividend_fee_handler(profile, **guard),
        'bond-quote-refresh': _bond_handler(store, scope_checker, reporter, owner_ids),
        'yield-curve-refresh': yield_handler(profile, **guard),
        'calendar-refresh': calendar_handler(profile, **guard),
        **{key: gold_handler(profile, key, **book_scope) for key in (*GOLD_JOB_KEYS, 'gold-metadata-refresh')},
    }
    if profile.announcement_split_from is not None:
        handlers[ANNOUNCEMENT_JOB] = fund_handler('monitor_constraints')
        handlers.update({key: fund_handler('constraints', group=group)
                         for key, group in ANNOUNCEMENT_GROUP_JOBS.items()})
    if getattr(profile, 'rolling_announcement_from', None) is not None:
        handlers[ANNOUNCEMENT_JOB] = fund_handler('monitor_constraints', group='US_EQUITY')
        handlers.update({key: fund_handler('monitor_constraints', group=group)
                         for key, group in ROLLING_ANNOUNCEMENT_JOBS.items()})
    if profile.fx_enabled:
        handlers[FX_JOB] = fx_handler(scope_checker, store)
    if handlers.keys() != profile.job_keys:
        raise ValueError('FORMAL_MARKET_HANDLER_SET')
    return {key: authorized(handler) for key, handler in handlers.items()}
