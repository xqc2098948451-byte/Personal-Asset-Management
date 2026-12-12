"""Strategy v4 and cash archive migrations must preserve each other's guards."""


def test_strategy_v4_survives_cash_archive_upgrade():
    from pam.core.postgresql_guards import CASH_ARCHIVE_GUARD, STRATEGY_GUARDS, _compiled_guards

    def catalog(**options):
        return {guard.name: guard for guard in _compiled_guards(asset_removal=True, **options)}

    strategy = catalog(strategy_v4=True)
    cash = catalog(cash_archive=True)
    combined = catalog(strategy_v4=True, cash_archive=True)
    for name in STRATEGY_GUARDS:
        assert combined[name] == strategy[name]
        assert combined[name].body != cash[name].body
    assert combined[CASH_ARCHIVE_GUARD] == cash[CASH_ARCHIVE_GUARD]
    assert combined[CASH_ARCHIVE_GUARD].function == strategy[CASH_ARCHIVE_GUARD].function
    assert combined[CASH_ARCHIVE_GUARD].body != strategy[CASH_ARCHIVE_GUARD].body


def test_reserve_horizon_preserves_v4_guard_identity_and_backup_prefix():
    from django.db.migrations.loader import MigrationLoader
    from pam.backup.schema_compat import trusted_migrations
    from pam.core.postgresql_guards import RESERVE_HORIZON, _compiled_guards

    old = _compiled_guards(strategy_v4=True)
    new = _compiled_guards(strategy_v4=True, reserve9=True)
    assert [g.function for g in old] == [g.function for g in new]
    assert [g.name for g, h in zip(old, new, strict=True) if g.body != h.body] == ['strategy_parameter_schema_guard']
    current = set(MigrationLoader(None).disk_migrations)
    index = ('strategy', '0010_fmsa_fetched_index')
    assert index in current
    assert trusted_migrations([list(key) for key in sorted(current - {index})])
    assert trusted_migrations([list(key) for key in sorted(current - {index, RESERVE_HORIZON})])
    assert not trusted_migrations([list(key) for key in sorted(current - {RESERVE_HORIZON})])
    assert not trusted_migrations([list(key) for key in sorted(current - {('strategy', '0008_capital_state')})])
