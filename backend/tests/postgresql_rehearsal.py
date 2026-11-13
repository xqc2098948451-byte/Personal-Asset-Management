"""Run once on a freshly migrated local synthetic database with PostgreSQL settings."""

import json
from hashlib import sha256
from pathlib import Path
from time import time

import django


def check_accounts_and_valuation():
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.db import connection, DatabaseError, transaction
    from django.test import Client

    from pam.accounts.models import HoldingRevision
    from pam.calculation.publication import calculate, capture_inputs, publish, StaleGenerationRetryable
    from pam.core.models import CoreAudit
    from pam.core.transactions import bump_generation, read_generation
    from pam.core.values import utc_now
    from pam.market.retention import OwnerRegistry
    from pam.calculation.inputs import register_owners
    from pam.strategy.service import current_activation
    from tests.account_fixtures import accept, candidate, commit_body, post

    owner = get_user_model().objects.get(username="owner")
    settings.ALLOWED_HOSTS = ["testserver"]
    client = Client(enforce_csrf_checks=True)
    client.force_login(owner)
    session = client.session
    session["_pam_started_at"] = session["_pam_last_seen"] = time()
    session.save()
    assert client.get("/auth/csrf/").status_code == 200

    before = read_generation()
    audits = CoreAudit.objects.count()
    facts = HoldingRevision.objects.count()
    change = candidate(code="SYNTH-PG-EQUITY", dca=False)
    confirmation, binding = accept(client, change, key="postgresql-rehearsal-holding")
    replay = post(client, "/api/v1/manual-confirmations/commit/", commit_body(binding),
                  key="postgresql-rehearsal-holding")
    assert replay.status_code == 200 and replay.json()["data"]["id"] == confirmation["id"]
    assert HoldingRevision.objects.count() == facts + 1
    assert CoreAudit.objects.count() == audits + 1
    assert read_generation() == before + 1
    for statement in (
        "UPDATE accounts_holdingrevision SET units_scaled=units_scaled",
        "DELETE FROM core_coreaudit",
        "TRUNCATE TABLE accounts_holdingrevision",
        "SELECT key FROM pam_private.market_capability_key",
    ):
        try:
            with transaction.atomic(), connection.cursor() as cursor:
                cursor.execute(statement)
        except DatabaseError as error:
            assert getattr(error.__cause__, "sqlstate", None) in {"23514", "42501"}
        else:
            raise AssertionError("A protected direct database operation succeeded")

    owners = OwnerRegistry()
    register_owners(owners)
    version = current_activation().strategy_version_id
    when = utc_now()
    args = dict(owner_id=owner.pk, strategy_version_id=version, valuation_date=when.date(),
                valuation_at=when, owners=owners, data_status="FRESH")
    stale = calculate(capture_inputs(**args))
    bump_generation()
    try:
        publish(stale, owners=owners)
    except StaleGenerationRetryable:
        pass
    else:
        raise AssertionError("A stale capture was published")
    current = calculate(capture_inputs(**args))
    result = publish(current, owners=owners)
    assert publish(current, owners=owners).replayed
    response = client.get("/api/v1/overview/")
    assert response.status_code == 200 and response.json()["run_id"] == str(result.run_id)
    assert client.get("/api/v1/system/health/").status_code == 200
    client.logout()


def check_scheduled_collection(store_root):
    from datetime import timedelta

    from django.utils import timezone

    from pam.jobs.lease import FenceLost, LeaseUnavailable, assert_fence
    from pam.jobs.models import JobBatch, JobDefinition, JobRun
    from pam.jobs.market_refresh import MarketRefreshJobs
    from pam.jobs.scheduler import SchedulerRuntime
    from pam.core.transactions import run_short_write
    from pam.market.evidence import BodyStore
    from pam.market.models import Observation
    from pam.market.retention import OwnerRegistry
    from tests.collector.test_fund_nav import Client, contract, html

    when = timezone.now()
    business_day = (when - timedelta(days=1)).date()
    feed = contract()
    client = Client(body=html(feed.code, day=business_day.isoformat()), fetched_at=when)
    handlers = MarketRefreshJobs(BodyStore(store_root), OwnerRegistry(), nav_client=client).handlers()
    job = JobDefinition.objects.create(job_key="postgresql-rehearsal-fixture", handler_key="fund-nav-refresh",
        start_at=when - timedelta(seconds=1), interval_seconds=300, missed_policy="LATEST",
        config={"codes": [feed.code]})

    runtime = SchedulerRuntime(handlers=handlers)
    competing = SchedulerRuntime()
    try:
        runtime.prepare()
        token = runtime.token
        try:
            competing.prepare()
        except LeaseUnavailable:
            pass
        else:
            raise AssertionError("A competing scheduler acquired the database")
        runtime._tick(job.pk)
        runtime._tick(job.pk)
        run = JobRun.objects.get(definition=job)
        assert run.status == "SUCCEEDED" and run.last_success_data_date == business_day
        assert JobBatch.objects.filter(run=run).count() == 1
        assert Observation.objects.filter(source__identifier=feed.spec.identifier, as_of_date=business_day).count() == 1
        assert client.calls == [(feed.spec.identifier, feed.spec.paths[0])]
    finally:
        competing.close()
        runtime.close()
    try:
        run_short_write(lambda: assert_fence(token))
    except FenceLost:
        pass
    else:
        raise AssertionError("A released scheduler token remained valid")


def check_source_budget():
    from pam.market.models import SourceRefreshAttempt, SourceRefreshState
    from pam.market.source_policy import configure_policy, PolicyRejected, SourceCoordinator
    from tests.collector.test_source_refresh_policy import Clock, PROFILE

    configure_policy("bond_refresh", expected_version=1, enabled=True)
    coordinator = SourceCoordinator(clock=Clock())
    attempt = coordinator.acquire_one_shot(PROFILE)
    assert SourceRefreshAttempt.objects.get(pk=attempt.opportunity_id).phase == "RESERVED"
    assert SourceRefreshState.objects.filter(pending_id=attempt.opportunity_id).count() == 3
    try:
        coordinator.acquire_one_shot(PROFILE)
    except PolicyRejected as error:
        assert str(error) == "PENDING"
    else:
        raise AssertionError("A second same-source reservation succeeded")


def check_restored_data(store_root):
    from pam.accounts.models import HoldingRevision
    from pam.calculation.models import ValuationRun
    from pam.core.transactions import read_transaction
    from pam.jobs.lease import LeaseUnavailable, require_scheduler_enabled
    from pam.jobs.models import JobBatch, JobRun
    from pam.market.evidence import BodyStore
    from pam.market.models import Observation
    from tests.collector.test_fund_nav import contract, html

    with read_transaction():
        holding = HoldingRevision.objects.get(holding__fund__fund_code="SYNTH-PG-EQUITY")
        assert ValuationRun.objects.filter(owner_id=holding.holding.owner_id).exists()
        run = JobRun.objects.get(definition__job_key="postgresql-rehearsal-fixture", status="SUCCEEDED")
        assert JobBatch.objects.filter(run=run).count() == 1
        feed = contract()
        observation = Observation.objects.get(source__identifier=feed.spec.identifier,
                                              as_of_date=run.last_success_data_date)
        body = html(feed.code, day=run.last_success_data_date.isoformat())
        digest = sha256(body).hexdigest()
        assert observation.evidence.body_id == digest
        assert BodyStore(store_root).read(digest) == body
    try:
        require_scheduler_enabled()
    except LeaseUnavailable:
        return
    raise AssertionError("Restored scheduler admission is unexpectedly open")


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("body_store", type=Path)
    parser.add_argument("--restored-readback", action="store_true")
    args = parser.parse_args()
    django.setup()
    from django.conf import settings
    from pam.config.postgresql_preflight import verify_local_database

    if settings.SETTINGS_MODULE != "pam.config.postgresql_settings":
        raise SystemExit("Use the local PostgreSQL rehearsal settings.")
    if args.restored_readback:
        from pam.config.wsgi import application

        assert callable(application)
        check_restored_data(args.body_store)
        print(json.dumps({"restored_business_readback": True, "restored_scheduler_denied": True}))
        return
    guards = verify_local_database()
    check_accounts_and_valuation()
    check_scheduled_collection(args.body_store)
    check_source_budget()
    print(json.dumps({"guard_catalog": guards, "holding_write_and_replay": True,
        "valuation_stale_rejected_and_current_published": True, "system_read": True,
        "scheduled_fixture_published_once": True, "source_budget_pending_rejected": True}))


if __name__ == "__main__":
    main()
