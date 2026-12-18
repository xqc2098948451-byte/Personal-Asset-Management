"""Schedule the existing market retention handler under formal collection admission."""
from datetime import time, timedelta, timezone
from uuid import UUID

from django.utils import timezone as django_timezone

from pam.core.transactions import run_short_write
from pam.market.formal_collection_window import SHANGHAI, slot_allowed

from .formal_collection_scope import SETTING_KEY, require_collection
from .health import JobFailure, StorageHealth, log_event
from .lease import assert_fence
from .market_retention import JOB_KEY, MarketDataRetentionJob
from .models import JobDefinition, JobRun
from .scheduler import _check_context, begin_run, finish_run

OPEN = time(5, 30)
CLOSE = time(6, 5)
POLICY_VERSION = 'FORMAL-PUBLIC-COLLECTION-V1'


def _slot(local):
    return local.replace(hour=OPEN.hour, minute=OPEN.minute, second=0, microsecond=0).astimezone(timezone.utc)


def _definition_fields(profile):
    local = profile.active_from.astimezone(SHANGHAI)
    start = _slot(local)
    if start < profile.active_from:
        start += timedelta(days=1)
    return dict(handler_key=JOB_KEY, enabled=True, config_version=1, config={'cleanup_enabled': True},
                version_bindings={SETTING_KEY: 1}, start_at=start, interval_seconds=86400,
                missed_policy='LATEST', misfire_grace_seconds=2100, max_attempts=3)


def prepare_retention(profile):
    fields = _definition_fields(profile)
    definition, _ = JobDefinition.objects.get_or_create(job_key=JOB_KEY, defaults=fields)
    if any(getattr(definition, key) != value for key, value in fields.items()):
        raise JobFailure('FORMAL_RETENTION_JOB_SCOPE')
    return definition


def _service(profile, context):
    from pam.calculation import inputs
    from pam.history import replay, snapshots
    from pam.market import calendar_store, fund_disclosure_store, fund_portfolio_store, fund_product_summary_store, fund_return_store
    from pam.market.adapters.bond_contracts import register_bond_owners
    from pam.market.adapters.fund_nav import FundNAVAdapter
    from pam.market.body_intents import register_source05_validation_owner
    from pam.market.bond_quote_store import OWNER as QUOTE_OWNER, BondQuoteStore
    from pam.market.calendar_models import CalendarDocument
    from pam.market.evidence import BodyStore
    from pam.market.purchase_constraint_store import PurchaseConstraintStore
    from pam.market.retention import OwnerRegistry, RetentionService
    from pam.market.universe_store import UniverseStore

    body_root = profile.data_root / 'raw-bodies'
    if not body_root.is_dir() or body_root.is_symlink():
        raise JobFailure('FORMAL_RETENTION_BODY_ROOT')
    store = BodyStore(body_root)
    owners = OwnerRegistry()

    def calendar_owner(reference):
        if reference == '__protection_scope__':
            return True
        prefix, _, identity = reference.partition(':')
        if prefix == 'CALENDAR_DOCUMENT':
            calendar_store.validate_document(CalendarDocument.objects.get(pk=UUID(identity)))
            return True

    def bind():
        run = _check_context(context)
        if run.definition.job_key != JOB_KEY or any(
                getattr(run.definition, key) != value for key, value in _definition_fields(profile).items()):
            raise JobFailure('FORMAL_RETENTION_JOB_SCOPE')
        FundNAVAdapter(store, owners, validation_mode='NORMAL_V2')
        UniverseStore(store, owners)
        PurchaseConstraintStore(store, owners)
        owners.register(QUOTE_OWNER, BondQuoteStore(store, owners).resolve)
        owners.resolvers[calendar_store.OWNER] = calendar_owner
        register_source05_validation_owner(owners)
        register_bond_owners(owners)
        fund_disclosure_store.register_owner(owners)
        fund_portfolio_store.register_owner(owners)
        fund_product_summary_store.register_history_owner(owners)
        fund_return_store.register_history_owner(owners)
        inputs.register_owners(owners)
        snapshots.register_owners(owners)
        replay.register_owners(owners)

    run_short_write(bind)
    return RetentionService(store, owners)


class FormalRetention:
    def __init__(self, profile, token, definition, logger):
        self.profile, self.token, self.definition, self.logger = profile, token, definition, logger
        self.storage = StorageHealth()
        self.next_check = None

    def _guard(self, slot):
        from pam.market.formal_reference_schedule import storage_stop_requested
        from .formal_collection_scope import STOP_MARKER

        now = django_timezone.now()
        local = now.astimezone(SHANGHAI)
        stop = self.profile.operations_root / STOP_MARKER
        if (not OPEN <= local.time() < CLOSE or _slot(local) != slot
                or storage_stop_requested(self.profile.operations_root) or stop.exists() or stop.is_symlink()
                or not slot_allowed(self.profile.operations_root, slot)):
            raise JobFailure('FORMAL_RETENTION_WINDOW')
        return now

    def tick(self, at):
        from .formal_collection_runtime import verify_live_host

        local = at.astimezone(SHANGHAI)
        # Leave time for a normal attempt before the 06:05 backup.
        if not OPEN <= local.time() < time(6, 4) or self.next_check is not None and at < self.next_check:
            return
        slot = _slot(local)
        self.next_check = at + timedelta(seconds=30)
        definition = self.definition
        if slot < definition.start_at or not slot_allowed(self.profile.operations_root, slot):
            return
        current = JobRun.objects.filter(definition=definition, scheduled_slot=slot).first()
        if current is not None and (current.status not in ('QUEUED', 'FAILED')
                or current.attempt >= definition.max_attempts or current.error_category == 'VERSION_CHANGED'):
            return
        # A durable filesystem prune intent can only be completed by its original run.
        resume = JobRun.objects.filter(definition=definition, scheduled_slot__lt=slot, status='FAILED',
            attempt__lt=definition.max_attempts, checkpoint__pending_body__isnull=False
        ).exclude(error_category='VERSION_CHANGED').order_by('scheduled_slot').first()
        if require_collection(at) != self.profile:
            raise JobFailure('FORMAL_RETENTION_SCOPE_CHANGED')
        verify_live_host(self.profile)
        self._guard(slot)
        context = begin_run(definition.pk, resume.scheduled_slot if resume else slot, self.token)
        try:
            service = _service(self.profile, context)
            outcome = MarketDataRetentionJob(service, clock=django_timezone.now, policy_version=POLICY_VERSION,
                progress_guard=lambda: self._guard(slot))(context)
            finish_run(context, succeeded=outcome.complete)
            if outcome.complete and resume is None:
                self.next_check = slot + timedelta(days=1)
        except Exception as exc:
            category = self.storage.classify(exc)
            finish_run(context, succeeded=False, error_category=category, error=exc)
            log_event(self.logger, 'job_failed', job_key=JOB_KEY, run_id=str(context.ref.run_id), error_category=category)
