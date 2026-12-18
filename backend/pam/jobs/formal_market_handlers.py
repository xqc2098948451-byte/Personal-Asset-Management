"""Compose the original public collectors under a formal run capability."""

from datetime import date
from functools import partial
from pathlib import Path

from django.utils import timezone

from pam.core.transactions import run_short_write
from pam.market.bond_quotes import OwnerTimezonePolicy
from pam.market.collection_reports import write_collection_report
from pam.market.confirmed_bonds import ConfirmedBondCollectors
from pam.market.evidence import BodyStore
from pam.market.fund_live_collectors import LiveFundCollectors
from pam.market.official_transport import GenericOfficialSourceTransport
from pam.market.quote_navigation import make_navigation_capture
from pam.market.retention import OwnerRegistry
from pam.market.source_policy import SourceCoordinator

from .collection_context import check as check_worker
from .collection_entry import fx_handler, serial_bond, yield_handler
from .collection_schedule import ANNOUNCEMENT_GROUP_JOBS, ANNOUNCEMENT_JOB, FX_JOB, ROLLING_ANNOUNCEMENT_JOBS
from .collection_scope import optional_handlers
from .collection_tasks import scoped_handler
from .fund_product_summary import product_summary_handler
from .job_registry import JobRegistry, JobSpec
from .models import JobRun
from .scheduler import _check_context


ABC_BROWSER = Path('/opt/pam-wu042/chromium-1248/chrome-headless-shell-linux64/chrome-headless-shell')


def _bond_handler(store, scope_checker, reporter, owner_ids):
    def run(context):
        coordinator = SourceCoordinator()
        slot = JobRun.objects.values_list('scheduled_slot', flat=True).get(pk=context.ref.run_id)
        coordinator._bind_approved_slot(slot)
        transport = GenericOfficialSourceTransport(coordinator, wait_for_quote_host=True)

        def capture(profile):
            return make_navigation_capture(store, binary=ABC_BROWSER, transport=transport, profile_id=profile.profile_id)

        collector = ConfirmedBondCollectors(
            store, OwnerRegistry(), scope_checker=scope_checker, clock=timezone.now, quote_capture_factory=capture,
            reporter=reporter, timezone_policy=OwnerTimezonePolicy(date(2026, 10, 19), None),
            reference_enrichment=True, reference_owner_ids=owner_ids,
        )
        collector.reference_missing_only = True

        def references(ctx):
            from pam.market.bond_metric_store import refresh_metrics

            outcome = collector.contracts(ctx)
            refresh_metrics(store, at=timezone.now(), guard=lambda: scope_checker(ctx, 'publication'),
                            write_guard=lambda: _check_context(ctx), progress_guard=check_worker)
            return outcome

        return serial_bond(collector.quotes, references)(context)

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

    announcement = partial(fund_handler, 'constraints')
    specs = []
    if profile.announcement_split_from is not None:
        announcement = partial(fund_handler, 'monitor_constraints')
        specs.extend(JobSpec(key, partial(fund_handler, 'constraints', group=group))
                     for key, group in ANNOUNCEMENT_GROUP_JOBS.items())
    if getattr(profile, 'rolling_announcement_from', None) is not None:
        announcement = partial(fund_handler, 'monitor_constraints', group='US_EQUITY')
        specs.extend(JobSpec(key, partial(fund_handler, 'monitor_constraints', group=group))
                     for key, group in ROLLING_ANNOUNCEMENT_JOBS.items())
    if getattr(profile, 'portfolio_binding', None):
        from pam.market import fund_portfolio_policy as policy
        from pam.market.fund_portfolio_collection import run_refresh
        from .collection_tasks import scheduled_collector

        def portfolios(context, inputs):
            return run_refresh(owner_ids=owner_ids(), **inputs)

        handler = scheduled_collector(profile, portfolios, scope=policy, scope_checker=scope_checker,
                                      body_error='PORTFOLIO_BODY_ROOT', recheck=False)
        specs.append(JobSpec(policy.JOB, lambda: handler))
    if profile.fx_enabled:
        specs.append(JobSpec(FX_JOB, partial(fx_handler, scope_checker, store)))
    specs.extend((
        JobSpec('fund-nav-refresh', partial(fund_handler, 'nav')),
        JobSpec('fund-universe-refresh', partial(fund_handler, 'universe')),
        JobSpec(ANNOUNCEMENT_JOB, announcement),
        JobSpec('fund-product-summary-refresh',
                partial(product_summary_handler, None, store, OwnerRegistry(), scope_checker=scope_checker)),
        JobSpec('bond-quote-refresh', partial(_bond_handler, store, scope_checker, reporter, owner_ids)),
        JobSpec('yield-curve-refresh', partial(yield_handler, profile, scope_checker=scope_checker)),
    ))
    handlers = JobRegistry(specs).bind()
    handlers.update(optional_handlers(profile, formal=True, scope_checker=scope_checker, owner_ids=owner_ids))
    JobRegistry.require_exact(handlers, profile.job_keys, 'FORMAL_MARKET_HANDLER_SET')
    return {key: scoped_handler(handler, scope_checker) for key, handler in handlers.items()}
