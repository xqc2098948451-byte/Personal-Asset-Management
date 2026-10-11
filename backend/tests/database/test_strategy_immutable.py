"""Actual SQLite seed, protection and historical references."""

from datetime import timedelta
import importlib
import json
from uuid import uuid4

import pytest
from django.core.exceptions import ValidationError
from django.db import connection, IntegrityError
from django.db.models.deletion import ProtectedError

from tests.strategy_fixtures import candidate


def test_initial_seed_exact_and_no_invented_configuration(strategy_disk):
    from pam.core.transactions import read_generation
    from pam.strategy.models import StrategyVersion, StrategyActivation, StrategyParameter, GoalDefinition
    from pam.strategy.schema import normalize_candidate, content_hash
    from pam.strategy.service import current_activation, configuration
    assert StrategyVersion.objects.count() == StrategyActivation.objects.count() == GoalDefinition.objects.count() == 1
    version = current_activation().strategy_version
    config = configuration(version)
    assert config == normalize_candidate(candidate())
    assert version.content_hash == content_hash(config)
    assert version.parent_version_id is None
    assert version.source == "INITIAL"
    assert version.authority == "PRODUCT_BASELINE_V1"
    assert version.change_summary == {"kind": "INITIAL PRODUCT_BASELINE_V1", "changes": []}
    assert read_generation() == 0
    assert StrategyParameter.objects.count() == len(candidate()["parameters"])
    goal = version.goal
    assert goal.target_assets_minor is goal.planning_return_scaled is goal.annual_contribution_minor is None
    assert goal.monthly_living_expense_minor is None


def test_seed_function_safe_when_explicitly_reinvoked(strategy_disk):
    from django.apps import apps
    migration = importlib.import_module("pam.strategy.migrations.0002_product_baseline_seed")
    with connection.schema_editor() as editor:
        migration.seed_strategy(apps, editor)
    from pam.strategy.models import StrategyVersion, StrategyActivation
    assert StrategyVersion.objects.count() == StrategyActivation.objects.count() == 1


@pytest.mark.parametrize("model_name", ["StrategyVersion", "StrategyParameter", "GoalDefinition", "StrategyActivation"])
def test_orm_and_raw_sql_update_delete_rejected(strategy_disk, model_name):
    from pam.core.errors import ImmutableRecord
    from pam.strategy import models
    model = getattr(models, model_name)
    row = model.objects.first()
    for action in (lambda: row.save(), lambda: row.delete(), lambda: model.objects.filter(pk=row.pk).update(),
                   lambda: model.objects.filter(pk=row.pk).delete(), lambda: model.objects.bulk_update([row], ["id"])):
        with pytest.raises(ImmutableRecord):
            action()
    table = model._meta.db_table
    pk = row.pk.hex
    with connection.cursor() as cursor:
        for sql in (f'UPDATE "{table}" SET id=id WHERE id=%s', f'DELETE FROM "{table}" WHERE id=%s'):
            with pytest.raises(IntegrityError, match="IMMUTABLE_RECORD"):
                cursor.execute(sql, [pk])
        columns = [field.column for field in model._meta.local_fields]
        column_sql = ",".join(f'"{column}"' for column in columns)
        # SQLite may run the insert schema/chain guard before the PK replacement guard.
        with pytest.raises(IntegrityError):
            cursor.execute(f'INSERT OR REPLACE INTO "{table}" ({column_sql}) SELECT {column_sql} FROM "{table}" WHERE id=%s', [pk])
    assert model.objects.filter(pk=row.pk).exists()


def test_protected_relationships_and_unique_parameter_keys(strategy_disk):
    from pam.strategy.models import StrategyVersion, StrategyParameter
    version = StrategyVersion.objects.first()
    with pytest.raises(ProtectedError):
        StrategyVersion._base_manager.filter(pk=version.pk).delete()
    parameter = StrategyParameter.objects.first()
    with pytest.raises(ValidationError):
        StrategyParameter.objects.create(strategy_version=version, key=parameter.key,
            value_type=parameter.value_type, unit=parameter.unit,
            canonical_value=parameter.canonical_value, scaled_value=parameter.scaled_value)


@pytest.mark.parametrize("bad", ["unknown_key", "wrong_unit", "float_storage", "wrong_scaled", "negative_weight"])
def test_raw_parameter_insert_guards(strategy_disk, bad):
    from pam.strategy.models import StrategyVersion
    from pam.core.values import utc_now
    # New parent with no rows lets SQL scalar guards be tested independently of UNIQUE.
    version = StrategyVersion.objects.create(content_hash="a" * 64, change_summary={"kind": "USER_CHANGE", "changes": []},
        parent_version=StrategyVersion.objects.first(), source="USER_CHANGE", authority=None,
        preview_id=uuid4(), idempotency_key="synthetic-guard", request_hash="b" * 64, published_generation=1,
        effective_at=utc_now())
    key, unit, canonical, scaled = "allocation.equity.lower", "fraction", '"0.55"', 550000
    if bad == "unknown_key":
        key = "unknown"
    elif bad == "wrong_unit":
        unit = "percent"
    elif bad == "float_storage":
        canonical = "0.55"
    elif bad == "wrong_scaled":
        scaled = 550001
    else:
        canonical, scaled = '"-0.1"', -100000
    with connection.cursor() as cursor, pytest.raises(IntegrityError):
        cursor.execute('INSERT INTO strategy_strategyparameter (id,strategy_version_id,key,value_type,unit,canonical_value,scaled_value) VALUES (%s,%s,%s,%s,%s,%s,%s)',
                       [uuid4().hex, version.pk.hex, key, "decimal", unit, canonical, scaled])


def test_activation_chain_no_branch_or_timestamp_rewrite(strategy_disk):
    from pam.strategy.models import StrategyActivation
    activation = StrategyActivation.objects.first()
    with pytest.raises(ValidationError):
        StrategyActivation.objects.create(strategy_version=activation.strategy_version,
            previous_activation=activation, effective_at=activation.effective_at - timedelta(seconds=1))
