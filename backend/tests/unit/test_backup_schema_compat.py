"""Explicitly allowed historical backup migration prefixes."""
from django.db.migrations.loader import MigrationLoader

from pam.backup.schema_compat import (CASH_DETAILS_MIGRATION, DCA_MIGRATION, METRIC_MIGRATION,
    REFERENCE_MIGRATION, STRATEGY_V2_MIGRATION, FUND_DISCLOSURE_MIGRATION, trusted_migrations)


def test_trusted_backup_prefixes_preserve_dca_and_bond_history():
    current = set(MigrationLoader(None).disk_migrations)
    assert {CASH_DETAILS_MIGRATION, DCA_MIGRATION, METRIC_MIGRATION,
        REFERENCE_MIGRATION, STRATEGY_V2_MIGRATION} <= current

    def manifest(rows):
        return [list(row) for row in sorted(rows)]

    for missing in (set(), {FUND_DISCLOSURE_MIGRATION}, {FUND_DISCLOSURE_MIGRATION,METRIC_MIGRATION}, {FUND_DISCLOSURE_MIGRATION,METRIC_MIGRATION, REFERENCE_MIGRATION}):
        assert trusted_migrations(manifest(current - missing))
        assert trusted_migrations(manifest(current - missing - {STRATEGY_V2_MIGRATION}))
        assert trusted_migrations(manifest(current - missing - {CASH_DETAILS_MIGRATION}))
        assert trusted_migrations(manifest(current - missing - {DCA_MIGRATION, CASH_DETAILS_MIGRATION}))
        assert not trusted_migrations(manifest(current - missing - {DCA_MIGRATION}))

    assert not trusted_migrations(manifest(current - {REFERENCE_MIGRATION}))
    assert not trusted_migrations(manifest(current - {METRIC_MIGRATION}))
    assert not trusted_migrations(manifest(current - {DCA_MIGRATION, CASH_DETAILS_MIGRATION, REFERENCE_MIGRATION}))
    assert not trusted_migrations(manifest(current - {('accounts', '0007_cash_guards')}))
