"""Database enforcement: immutable history, same-identity chains and archive-only identity mutation."""

from django.db import migrations
from pam.core.immutability import immutable_sql

SQL = []
for table, key in (("accounts_fundinstrument", "id"), ("accounts_accountconfirmation", "id"),
    ("accounts_holdingrevision", "revision_id"), ("accounts_dcaplan", "id"), ("accounts_dcaplanrevision", "revision_id")):
    SQL.extend(immutable_sql(table, key))

SQL.extend([
    """CREATE TRIGGER accounts_holding_no_delete BEFORE DELETE ON accounts_holding
    BEGIN SELECT RAISE(ABORT,'IMMUTABLE_RECORD'); END;""",
    """CREATE TRIGGER accounts_holding_no_replace BEFORE INSERT ON accounts_holding
    WHEN EXISTS(SELECT 1 FROM accounts_holding WHERE id=NEW.id)
    BEGIN SELECT RAISE(ABORT,'IMMUTABLE_RECORD'); END;""",
    """CREATE TRIGGER accounts_holding_safe_insert BEFORE INSERT ON accounts_holding
    WHEN (SELECT recursive_triggers FROM pragma_recursive_triggers)!=1
    BEGIN SELECT RAISE(ABORT,'UNSAFE_IMMUTABILITY_CONFIGURATION'); END;""",
    """CREATE TRIGGER accounts_holding_archive_only BEFORE UPDATE ON accounts_holding
    WHEN NEW.id IS NOT OLD.id OR NEW.owner_id IS NOT OLD.owner_id OR NEW.fund_id IS NOT OLD.fund_id
      OR NEW.module IS NOT OLD.module OR NEW.bucket IS NOT OLD.bucket OR NEW.created_at IS NOT OLD.created_at
      OR OLD.archived_at IS NOT NULL OR NEW.archived_at IS NULL
      OR NOT EXISTS(SELECT 1 FROM accounts_holdingrevision r JOIN accounts_accountconfirmation c ON c.id=r.confirmation_id
          WHERE r.holding_id=OLD.id AND r.operation='ARCHIVE' AND c.purpose='HOLDING_ARCHIVE_V1'
          AND c.confirmed_at=NEW.archived_at AND NOT EXISTS(SELECT 1 FROM accounts_holdingrevision next WHERE next.previous_revision_id=r.revision_id))
    BEGIN SELECT RAISE(ABORT,'INVALID_HOLDING_IDENTITY_MUTATION'); END;""",
    """CREATE TRIGGER accounts_fund_code_guard BEFORE INSERT ON accounts_fundinstrument
    WHEN typeof(NEW.fund_code)!='text' OR length(NEW.fund_code) NOT BETWEEN 1 AND 32
      OR NEW.fund_code GLOB '*[^A-Z0-9._-]*' OR substr(NEW.fund_code,1,1) GLOB '[^A-Z0-9]'
    BEGIN SELECT RAISE(ABORT,'INVALID_FUND_IDENTITY'); END;""",
    """CREATE TRIGGER accounts_confirmation_guard BEFORE INSERT ON accounts_accountconfirmation
    WHEN NEW.period NOT GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]' OR substr(NEW.period,6,2) NOT BETWEEN '01' AND '12'
      OR substr(NEW.period,1,4)='0000'
      OR typeof(NEW.published_generation)!='integer' OR NEW.published_generation<1
      OR NEW.published_generation!=(SELECT data_generation FROM core_systemstate)
      OR length(NEW.content_hash)!=64 OR NEW.content_hash GLOB '*[^0-9a-f]*'
      OR length(NEW.request_hash)!=64 OR NEW.request_hash GLOB '*[^0-9a-f]*'
      OR length(NEW.idempotency_key) NOT BETWEEN 1 AND 128 OR NEW.idempotency_key GLOB '*[^A-Za-z0-9._:-]*'
      OR (NEW.carry_from_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM accounts_accountconfirmation c
          WHERE c.id=NEW.carry_from_id AND c.owner_id=NEW.owner_id AND c.module=NEW.module AND c.period<NEW.period))
    BEGIN SELECT RAISE(ABORT,'INVALID_ACCOUNT_CONFIRMATION'); END;""",
    """CREATE TRIGGER accounts_holding_revision_guard BEFORE INSERT ON accounts_holdingrevision
    WHEN NEW.logical_entity_id!=NEW.holding_id OR NEW.previous_revision_id=NEW.revision_id
      OR typeof(NEW.units_scaled)!='integer' OR typeof(NEW.total_cost_minor)!='integer'
      OR (NEW.pending_amount_minor IS NOT NULL AND typeof(NEW.pending_amount_minor)!='integer')
      OR (NEW.pending_units_scaled IS NOT NULL AND typeof(NEW.pending_units_scaled)!='integer')
      OR NEW.as_of_date IS NULL OR NEW.source_timezone IS NOT 'Asia/Shanghai'
      OR NEW.source_reference IS NOT NULL OR NEW.evidence_reference IS NOT NULL
      OR NOT EXISTS(SELECT 1 FROM accounts_holding h JOIN accounts_accountconfirmation c ON c.id=NEW.confirmation_id
          WHERE h.id=NEW.holding_id AND h.owner_id=c.owner_id AND h.module=c.module AND h.archived_at IS NULL
          AND NEW.as_of_date=c.as_of_date AND NEW.created_at=c.confirmed_at
          AND ((NEW.operation='ARCHIVE' AND c.purpose='HOLDING_ARCHIVE_V1') OR (NEW.operation!='ARCHIVE' AND c.purpose='MANUAL_CONFIRMATION_V1')))
      OR (NEW.previous_revision_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM accounts_holdingrevision p
          JOIN accounts_accountconfirmation old ON old.id=p.confirmation_id
          JOIN accounts_accountconfirmation new ON new.id=NEW.confirmation_id
          WHERE p.revision_id=NEW.previous_revision_id AND p.holding_id=NEW.holding_id AND p.operation!='ARCHIVE'
            AND new.published_generation>old.published_generation))
      OR (NEW.pending_kind!='NONE' AND NEW.conflict_status != CASE WHEN
          NEW.attribution IN ('UNKNOWN','CONFLICT') OR NEW.included_in_total_cost='UNKNOWN' OR NEW.included_in_cash='UNKNOWN'
          OR (NEW.included_in_total_cost='YES' AND NEW.included_in_cash='YES')
          OR (NEW.attribution='HOLDING' AND NEW.included_in_cash='YES')
          OR (NEW.attribution='CASH' AND NEW.included_in_total_cost='YES') THEN 'CONFLICT' ELSE 'CLEAR' END)
    BEGIN SELECT RAISE(ABORT,'INVALID_HOLDING_REVISION'); END;""",
    """CREATE TRIGGER accounts_dca_revision_guard BEFORE INSERT ON accounts_dcaplanrevision
    WHEN NEW.logical_entity_id!=NEW.plan_id OR NEW.previous_revision_id=NEW.revision_id
      OR typeof(NEW.amount_minor)!='integer' OR NEW.active NOT IN (0,1) OR typeof(NEW.active)!='integer'
      OR NEW.as_of_date IS NULL OR NEW.source_timezone IS NOT 'Asia/Shanghai'
      OR NEW.source_reference IS NOT NULL OR NEW.evidence_reference IS NOT NULL
      OR NOT EXISTS(SELECT 1 FROM accounts_dcaplan p JOIN accounts_holding h ON h.id=p.holding_id
          JOIN accounts_accountconfirmation c ON c.id=NEW.confirmation_id
          WHERE p.id=NEW.plan_id AND h.owner_id=c.owner_id AND h.module=c.module AND h.archived_at IS NULL
          AND NEW.as_of_date=c.as_of_date AND NEW.created_at=c.confirmed_at
          AND (c.purpose='MANUAL_CONFIRMATION_V1' OR (c.purpose='HOLDING_ARCHIVE_V1' AND NEW.active=0)))
      OR (NEW.previous_revision_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM accounts_dcaplanrevision p
          JOIN accounts_accountconfirmation old ON old.id=p.confirmation_id
          JOIN accounts_accountconfirmation new ON new.id=NEW.confirmation_id
          WHERE p.revision_id=NEW.previous_revision_id AND p.plan_id=NEW.plan_id AND new.published_generation>old.published_generation))
    BEGIN SELECT RAISE(ABORT,'INVALID_DCA_REVISION'); END;""",
])


class Migration(migrations.Migration):
    dependencies = [("accounts", "0001_initial"), ("core", "0001_initial"), ("strategy", "0003_immutable_guards")]
    # Irreversible for accepted facts; recovery uses reviewed forward repair, never historical deletion.
    operations = [migrations.RunSQL(statement) for statement in SQL]
