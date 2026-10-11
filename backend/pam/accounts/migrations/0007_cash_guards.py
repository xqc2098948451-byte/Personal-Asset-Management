"""Immutable cash categories, accepted linear histories and manual-only confirmation."""

from django.db import migrations
from pam.core.immutability import immutable_sql


SQL = []
for table, key in (("accounts_cashposition", "id"), ("accounts_cashpositionrevision", "revision_id")):
    SQL.extend(immutable_sql(table, key))

SQL.extend([
    """CREATE TRIGGER accounts_cash_confirmation_guard BEFORE INSERT ON accounts_accountconfirmation
    WHEN NEW.module='cash' AND NEW.purpose IS NOT 'MANUAL_CONFIRMATION_V1'
    BEGIN SELECT RAISE(ABORT,'INVALID_CASH_CONFIRMATION_PURPOSE'); END;""",
    """CREATE TRIGGER accounts_cash_revision_guard BEFORE INSERT ON accounts_cashpositionrevision
    WHEN NEW.logical_entity_id!=NEW.position_id OR NEW.previous_revision_id=NEW.revision_id
      OR typeof(NEW.amount_minor)!='integer'
      OR NEW.as_of_date IS NULL OR NEW.source_timezone IS NOT 'Asia/Shanghai' OR NEW.calendar_id IS NOT NULL
      OR NEW.source_reference IS NOT NULL OR NEW.evidence_reference IS NOT NULL
      OR NOT EXISTS(SELECT 1 FROM accounts_cashposition p JOIN accounts_accountconfirmation c ON c.id=NEW.confirmation_id
          WHERE p.id=NEW.position_id AND p.owner_id=c.owner_id AND c.module='cash'
          AND c.purpose='MANUAL_CONFIRMATION_V1' AND NEW.as_of_date=c.as_of_date AND NEW.created_at=c.confirmed_at
          AND (p.cash_kind='PENDING_ALLOCATION' OR (NEW.intended_asset_class IS NULL AND NEW.intended_equity_bucket IS NULL)))
      OR (NEW.previous_revision_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM accounts_cashpositionrevision p
          JOIN accounts_accountconfirmation old ON old.id=p.confirmation_id
          JOIN accounts_accountconfirmation new ON new.id=NEW.confirmation_id
          WHERE p.revision_id=NEW.previous_revision_id AND p.position_id=NEW.position_id
            AND new.published_generation>old.published_generation))
    BEGIN SELECT RAISE(ABORT,'INVALID_CASH_REVISION'); END;""",
])


class Migration(migrations.Migration):
    dependencies = [("accounts", "0006_cash_manual_facts")]
    operations = [migrations.RunSQL(statement) for statement in SQL]
