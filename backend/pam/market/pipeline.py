"""Bounded fetch retries and failure isolation for sequential collector items."""

from concurrent.futures import CancelledError
from math import isfinite
import time

from django.core.exceptions import ValidationError
import httpx

from pam.jobs import collection_context
from pam.jobs.formal_collection_scope import CollectionStopped
from pam.jobs.health import JobFailure
from .collection_reports import BudgetUnavailable


ITEM_ERRORS = (ValueError, ValidationError, httpx.HTTPError, KeyError)
_GUARD_FAILURES = frozenset({
    'COLLECTION_WORKER_EXPIRED',
    'COLLECTION_SEND_DEADLINE',
    'FORMAL_COLLECTION_CALLBACK_WINDOW',
    'FORMAL_COLLECTION_SCOPE_CHANGED',
    'FORMAL_SINGLE_ROUND_PAUSED',
    'Independent collection callback window expired.',
    'Official product summary callback window expired.',
    'Confirmed source callback exceeds its admitted hourly opportunity.',
    'Trial NAV daily attempt budget exhausted.',
    'Trial STOP requested.',
})


def check_item_failure(error):
    """Propagate worker capability or budget failures from a caught item error."""
    collection_context.check()
    if (isinstance(error, (BudgetUnavailable, CollectionStopped, CancelledError))
            or isinstance(error, ValueError) and error.args
            and isinstance(error.args[0], str) and error.args[0] in _GUARD_FAILURES
            or isinstance(error, JobFailure) and error.category != 'SOURCE_FAILED'):
        raise error


def retry_transient(fn, *, attempts=2, delay_seconds=4.0, retryable=(httpx.HTTPError,),
                    sleep=time.sleep, reserve_seconds=0.05, can_retry=None):
    """Retry an admitted fetch on a configured exception or SOURCE_FAILED.

    Reserve part of the worker window when sleeping. The fetch still owns its
    admission checks, and can_retry can enforce a stricter per-round limit.
    """
    if (type(attempts) is not int or attempts < 1
            or not isfinite(delay_seconds) or delay_seconds < 0
            or not isfinite(reserve_seconds) or reserve_seconds < 0):
        raise ValueError('Invalid collector retry bounds.')
    collection_context.check()
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except (*retryable, JobFailure) as error:
            check_item_failure(error)
            if attempt == attempts or can_retry is not None and not can_retry():
                raise
            remaining = collection_context.remaining_seconds()
            delay = delay_seconds if remaining is None else min(delay_seconds, max(0, remaining - reserve_seconds))
            if delay:
                sleep(delay)
            collection_context.check()
            if can_retry is not None and not can_retry():
                raise


def run_items_isolated(items, handler, *, on_error=None, on_success=None, errors=ITEM_ERRORS):
    """Run each item once, reporting recoverable failures via on_error(item, error).

    on_success(item, result) and on_error run outside the handler's recovery
    boundary so a failed checkpoint or failure record propagates to the caller.
    """
    for item in items:
        collection_context.check()
        try:
            result = handler(item)
        except (*errors, JobFailure) as error:
            check_item_failure(error)
            if on_error is not None:
                on_error(item, error)
        else:
            collection_context.check()
            if on_success is not None:
                on_success(item, result)
