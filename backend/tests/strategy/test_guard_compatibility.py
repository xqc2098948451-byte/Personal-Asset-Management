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
