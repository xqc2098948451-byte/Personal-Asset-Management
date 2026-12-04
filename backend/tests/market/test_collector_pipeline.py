from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import httpx
import pytest

from pam.jobs import collection_context
from pam.jobs.market_refresh import MarketJobFailure
from pam.market import pipeline
from pam.market.collection_reports import BudgetUnavailable


@pytest.mark.parametrize('error', [httpx.ReadTimeout('temporary'), MarketJobFailure('SOURCE_FAILED')])
def test_transient_failure_retries_once(error):
    fetch = Mock(side_effect=[error, 'captured'])
    sleep = Mock()

    assert pipeline.retry_transient(fetch, sleep=sleep) == 'captured'
    assert fetch.call_count == 2
    sleep.assert_called_once_with(4.0)


def test_permanent_item_failures_are_isolated():
    errors = [ValueError('malformed response'), httpx.ReadTimeout('still unavailable')]
    fetch = Mock(side_effect=[errors[1], errors[1]])
    on_error = Mock()
    processed = []

    def handle(item):
        if item == 'malformed':
            raise errors[0]
        if item == 'unavailable':
            pipeline.retry_transient(fetch, delay_seconds=0)
        processed.append(item)

    pipeline.run_items_isolated(
        ['malformed', 'unavailable', 'next'], handle, on_error=on_error,
    )

    assert processed == ['next']
    assert fetch.call_count == 2
    assert [call.args for call in on_error.call_args_list] == list(zip(
        ['malformed', 'unavailable'], errors,
    ))


def test_retry_delay_preserves_window_reserve(monkeypatch):
    start = now = datetime(2026, 12, 4, tzinfo=timezone.utc)
    monkeypatch.setattr(collection_context, 'utc_now', lambda: now)
    fetch = Mock(side_effect=[httpx.ReadTimeout('temporary'), 'captured'])

    def sleep(seconds):
        nonlocal now
        now += timedelta(seconds=seconds)

    with collection_context.worker_context(
        'fund-nav', start, start + timedelta(seconds=77), lambda: None,
    ):
        assert pipeline.retry_transient(fetch, reserve_seconds=75, sleep=sleep) == 'captured'
    assert now == start + timedelta(seconds=2)


def test_retry_rechecks_admission_after_waiting():
    error = httpx.ReadTimeout('temporary')
    fetch = Mock(side_effect=error)
    can_retry = Mock(side_effect=[True, False])
    sleep = Mock()

    with pytest.raises(httpx.ReadTimeout) as caught:
        pipeline.retry_transient(fetch, can_retry=can_retry, sleep=sleep)

    assert caught.value is error
    fetch.assert_called_once_with()
    sleep.assert_called_once_with(4.0)


def test_worker_expiry_during_retry_bypasses_item_failure_callback(monkeypatch):
    start = now = datetime(2026, 12, 4, tzinfo=timezone.utc)
    until = start + timedelta(seconds=1)
    monkeypatch.setattr(collection_context, 'utc_now', lambda: now)
    fetch = Mock(side_effect=httpx.ReadTimeout('temporary'))
    on_error = Mock()

    def sleep(_seconds):
        nonlocal now
        now = until

    with collection_context.worker_context('fund-nav', start, until, lambda: None):
        with pytest.raises(ValueError, match='COLLECTION_WORKER_EXPIRED'):
            pipeline.run_items_isolated(
                ['fund', 'next'], lambda _: pipeline.retry_transient(fetch, sleep=sleep),
                on_error=on_error,
            )
    fetch.assert_called_once_with()
    on_error.assert_not_called()


@pytest.mark.parametrize('error', [
    BudgetUnavailable('SOURCE_BUDGET_HOST_BACKOFF'),
    ValueError('COLLECTION_SEND_DEADLINE'),
    MarketJobFailure('TRIAL_SCOPE_REJECTED'),
])
def test_guard_failures_stop_the_round_without_retry(error):
    fetch = Mock(side_effect=error)
    on_error = Mock()

    with pytest.raises(type(error)) as caught:
        pipeline.run_items_isolated(
            ['fund', 'next'], lambda _: pipeline.retry_transient(fetch), on_error=on_error,
        )
    assert caught.value is error
    fetch.assert_called_once_with()
    on_error.assert_not_called()
