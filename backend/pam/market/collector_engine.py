"""Common execution for admitted sources and durable collector checkpoints."""

from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import date
from hashlib import sha256

from django.core.exceptions import ValidationError
import httpx

from pam.core.transactions import run_short_write
from pam.core.values import require_utc
from . import pipeline
from .contracts import canonical
from .registry import SourceSpec, register_source


SOURCE_ERRORS = (ValueError, TypeError, KeyError, UnicodeError, ArithmeticError, ValidationError, httpx.HTTPError)


@dataclass(frozen=True)
class CollectionFailure:
    item: object
    error: Exception


@dataclass(frozen=True)
class CapturePolicy:
    binding_error: str
    retry_attempts: int = 1
    validate_response: Callable | None = None


def _noop():
    pass


def archive_body(store, body, publish, *, write_guard, readback_error, state_error,
                 commit=None, before_staging=None):
    """Hold the storage lock through DB publication of verified SHA-256 bytes."""
    from .body_intents import _durable_write, storage_lock
    from .models import RawBody

    identity = sha256(body).hexdigest()
    with storage_lock():
        if before_staging is not None:
            before_staging(identity)
        store.write(body)
        if store._read_bytes(identity) != body:
            raise ValueError(readback_error)

        def save():
            write_guard()
            raw, _ = RawBody.objects.get_or_create(
                content_hash=identity, defaults={'size': len(body), 'availability': 'PRESENT'})
            if raw.size != len(body) or raw.availability != 'PRESENT':
                raise ValueError(state_error)
            return publish(raw)

        return _durable_write(save, _commit=commit)


def upsert_nav_observation(source, evidence, contract, nav, *, created_at=None,
                           correction_of=None, respect_corrections=False):
    from .models import EvidenceParse, Observation
    from .observations import correction_predecessors

    payload = nav.payload()
    digest = sha256(canonical(payload).encode()).hexdigest()
    siblings = list(Observation.objects.filter(source=source, semantic_key=contract.key, as_of_date=nav.as_of_date))
    matches = [row for row in siblings if row.payload_hash == digest]
    if respect_corrections:
        superseded = correction_predecessors(siblings)
        matches = [row for row in matches if row.pk not in superseded
                   and (correction_of is None or row.previous_identity == correction_of)]
        row = max(matches, key=lambda item: item.nav_revision, default=None)
    else:
        row = next(iter(matches), None)
    inserted = row is None
    if inserted:
        timestamps = {} if created_at is None else {'created_at': created_at}
        row = Observation.objects.create(source=source, evidence=evidence, kind='nav', retention_class='B',
            semantic_key=contract.key, as_of_date=nav.as_of_date, calendar_id=contract.spec.calendar_id,
            source_timezone=contract.spec.timezone, payload=payload, payload_hash=digest,
            previous_identity=correction_of, nav_revision=max((item.nav_revision for item in siblings), default=-1) + 1,
            **timestamps)
    EvidenceParse.objects.create(evidence=evidence, observation_identity=row.pk)
    return row, siblings, inserted


def publish_observed_nav(source, evidence, contract, nav, manager, *, previous=None,
                         created_at=None, scoped_retirement=False):
    """Append or reuse a normalized source observation inside a fenced write."""
    from .adapters.fund_nav import OWNER
    from .models import ActiveScope, SourceValidationRecord
    from .observations import select_latest

    if previous is None:
        previous = select_latest(source.pk, contract.key)
    row, siblings, inserted = upsert_nav_observation(source, evidence, contract, nav, created_at=created_at)
    ActiveScope.objects.get_or_create(owner_id=OWNER, source=source, semantic_key=contract.key,
        defaults={'reference': f'NAV_SCOPE:{source.pk}:{contract.key}'})
    selection = select_latest(source.pk, contract.key)
    manager._protect_current(selection.rows, conflict=selection.status == 'CONFLICT')
    if scoped_retirement:
        manager._retire_superseded(affected_rows=(*previous.rows, *siblings))
    else:
        manager._retire_superseded()
    previous_day = max((item.as_of_date for item in previous.rows), default=date.min)
    SourceValidationRecord.objects.create(source=source, evidence=evidence, access_success=True, parse_success=True,
        new_data_date=row.as_of_date if row.as_of_date > previous_day and selection.status == 'ACCEPTED' else None,
        validation_status='NOT_VALIDATED')
    return row, selection.status, previous_day, inserted


class CollectorEngine:
    """Run transport outside writes and reuse the source's immutable stores."""

    def __init__(self, policy, *, store, clock, slot=None, claim_guard=_noop,
                 write_guard=_noop, commit=run_short_write):
        self.policy = policy
        self.store = store
        self.clock = clock
        self.slot = slot
        self.claim_guard = claim_guard
        self.write_guard = write_guard
        self.commit = commit

    def fetch(self, operation, *, can_retry=None):
        if self.policy.retry_attempts == 1:
            return operation()
        return pipeline.retry_transient(operation, attempts=self.policy.retry_attempts, can_retry=can_retry)

    def bind(self, response, *, urls, earliest):
        require_utc(response.fetched_at)
        if (response.url not in urls or not earliest <= response.fetched_at <= self.clock()
                or self.policy.validate_response is not None and not self.policy.validate_response(response)):
            raise ValueError(self.policy.binding_error)
        return response

    def archive_capture(self, response, *, url=None):
        from .fund_return_store import archive_evidence

        return archive_evidence(body=response.body, url=url or response.url, captured_at=response.fetched_at,
                                store=self.store, write_guard=self.write_guard, _commit=self.commit)

    def capture(self, response, *, url, earliest, before_archive=_noop):
        self.bind(response, urls=(url,), earliest=earliest)
        before_archive()
        return self.archive_capture(response, url=url)

    def archive_source(self, source, response, request, *, parser_version, day=None, archive=None):
        if archive is None:
            from .evidence import archive

        return archive(source, self.store, response.body, fetched_at=response.fetched_at,
                       mime_type=response.headers['content-type'], request_path=request.path,
                       parser_version=parser_version, as_of_date=day)

    def source(self, spec: SourceSpec):
        return self.commit(lambda: register_source(spec))

    def claim(self, key, **options):
        from .fund_return_store import claim_slot_attempt

        return claim_slot_attempt(key, self.slot, guard=self.claim_guard, clock=self.clock,
                                  commit=self.commit, **options)

    def finish(self, attempt, evidence, *, status, reason, **options):
        from .fund_return_store import finish_slot_attempt

        return finish_slot_attempt(attempt, evidence, status=status, reason=reason,
                                   guard=self.write_guard, clock=self.clock, commit=self.commit, **options)

    @staticmethod
    def checkpoint(context, key, checkpoint, operation, *, count, day):
        from pam.jobs.collection_diagnostics import record, request_item, stage
        from pam.jobs.scheduler import BatchResult, commit_publication
        from pam.jobs.collection_context import COMMIT_RESERVE, remaining_seconds

        def measure(value):
            return BatchResult(candidates=count, accepted=count, skipped=int(count == 0))

        with request_item(key.partition(':')[2]) if count else nullcontext(), stage('persist') if count else nullcontext():
            remaining_seconds(reserve=COMMIT_RESERVE)
            published, value = commit_publication(context, key, checkpoint, operation, measure)
            if count and published:
                record('persist', 'OK', count=count, business_date=day)
        return value

    @staticmethod
    def isolate(items, operation, *, on_failure, on_success=None, errors=pipeline.ITEM_ERRORS):
        pipeline.run_items_isolated(items, operation, errors=errors,
                                    on_error=lambda item, error: on_failure(CollectionFailure(item, error)),
                                    on_success=on_success)

    publish_nav = staticmethod(publish_observed_nav)
