"""Immutable bond identity/history and exact conversion with integer-only SQL."""
from django.db import migrations
from pam.core.immutability import immutable_sql

SQL = []
for table, key in (("accounts_bondinstrument", "id"), ("accounts_bondholdingrevision", "revision_id")):
    SQL.extend(immutable_sql(table, key))

SQL.extend([
    """CREATE TRIGGER accounts_bond_code_guard BEFORE INSERT ON accounts_bondinstrument
    WHEN typeof(NEW.bond_code)!='text' OR length(NEW.bond_code) NOT BETWEEN 1 AND 32
      OR NEW.bond_code GLOB '*[^A-Z0-9._-]*' OR substr(NEW.bond_code,1,1) GLOB '[^A-Z0-9]'
    BEGIN SELECT RAISE(ABORT,'INVALID_BOND_IDENTITY'); END;""",
    """CREATE TRIGGER accounts_bond_holding_no_delete BEFORE DELETE ON accounts_bondholding
    BEGIN SELECT RAISE(ABORT,'IMMUTABLE_RECORD'); END;""",
    """CREATE TRIGGER accounts_bond_holding_no_replace BEFORE INSERT ON accounts_bondholding
    WHEN EXISTS(SELECT 1 FROM accounts_bondholding WHERE id=NEW.id)
    BEGIN SELECT RAISE(ABORT,'IMMUTABLE_RECORD'); END;""",
    """CREATE TRIGGER accounts_bond_holding_safe_insert BEFORE INSERT ON accounts_bondholding
    WHEN (SELECT recursive_triggers FROM pragma_recursive_triggers)!=1 OR NEW.archived_at IS NOT NULL
    BEGIN SELECT RAISE(ABORT,'INVALID_BOND_HOLDING_INSERT'); END;""",
    """CREATE TRIGGER accounts_bond_holding_archive_only BEFORE UPDATE ON accounts_bondholding
    WHEN NEW.id IS NOT OLD.id OR NEW.owner_id IS NOT OLD.owner_id OR NEW.instrument_id IS NOT OLD.instrument_id
      OR NEW.created_at IS NOT OLD.created_at OR OLD.archived_at IS NOT NULL OR NEW.archived_at IS NULL
      OR NOT EXISTS(SELECT 1 FROM accounts_bondholdingrevision r JOIN accounts_accountconfirmation c ON c.id=r.confirmation_id
          WHERE r.holding_id=OLD.id AND r.operation='ARCHIVE' AND c.purpose='HOLDING_ARCHIVE_V1'
          AND c.confirmed_at=NEW.archived_at AND NOT EXISTS(SELECT 1 FROM accounts_bondholdingrevision n WHERE n.previous_revision_id=r.revision_id))
    BEGIN SELECT RAISE(ABORT,'INVALID_BOND_IDENTITY_MUTATION'); END;""",
    """CREATE TRIGGER accounts_bond_revision_guard BEFORE INSERT ON accounts_bondholdingrevision
    WHEN NEW.logical_entity_id!=NEW.holding_id OR NEW.previous_revision_id=NEW.revision_id
      OR typeof(NEW.face_amount_minor)!='integer' OR typeof(NEW.total_cost_minor)!='integer'
      OR (NEW.original_units_scaled IS NOT NULL AND typeof(NEW.original_units_scaled)!='integer')
      OR (NEW.face_value_per_unit_minor IS NOT NULL AND typeof(NEW.face_value_per_unit_minor)!='integer')
      OR NEW.as_of_date IS NULL OR NEW.source_timezone IS NOT 'Asia/Shanghai' OR NEW.calendar_id IS NOT NULL
      OR NEW.source_reference IS NOT NULL OR NEW.evidence_reference IS NOT NULL
      OR NOT EXISTS(SELECT 1 FROM accounts_bondholding h JOIN accounts_accountconfirmation c ON c.id=NEW.confirmation_id
          WHERE h.id=NEW.holding_id AND h.owner_id=c.owner_id AND c.module='bond' AND h.archived_at IS NULL
          AND NEW.as_of_date=c.as_of_date AND NEW.created_at=c.confirmed_at
          AND ((NEW.operation='ARCHIVE' AND c.purpose='HOLDING_ARCHIVE_V1') OR (NEW.operation!='ARCHIVE' AND c.purpose='MANUAL_CONFIRMATION_V1')))
      OR (NEW.previous_revision_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM accounts_bondholdingrevision p
          JOIN accounts_accountconfirmation old ON old.id=p.confirmation_id JOIN accounts_accountconfirmation new ON new.id=NEW.confirmation_id
          WHERE p.revision_id=NEW.previous_revision_id AND p.holding_id=NEW.holding_id AND p.operation!='ARCHIVE'
            AND new.published_generation>old.published_generation))
      OR (NEW.quantity_basis='UNITS_CONVERSION' AND NOT EXISTS(SELECT 1 FROM accounts_accountconfirmation s
          JOIN accounts_accountconfirmation c ON c.id=NEW.confirmation_id
          WHERE s.id=NEW.unit_source_confirmation_id AND s.owner_id=c.owner_id AND s.module='bond'
          AND s.published_generation<=c.published_generation AND (s.id=c.id OR EXISTS(SELECT 1 FROM accounts_bondholdingrevision p
            WHERE p.revision_id=NEW.previous_revision_id AND p.unit_source_confirmation_id=s.id
            AND p.original_units_scaled=NEW.original_units_scaled AND p.face_value_per_unit_minor=NEW.face_value_per_unit_minor
            AND p.face_amount_minor=NEW.face_amount_minor))))
      OR (NEW.operation='ARCHIVE' AND NOT EXISTS(SELECT 1 FROM accounts_bondholdingrevision p
          WHERE p.revision_id=NEW.previous_revision_id AND p.quantity_basis=NEW.quantity_basis
          AND p.face_amount_minor=NEW.face_amount_minor AND p.total_cost_minor=NEW.total_cost_minor
          AND p.original_units_scaled IS NEW.original_units_scaled AND p.face_value_per_unit_minor IS NEW.face_value_per_unit_minor
          AND p.unit_source_kind IS NEW.unit_source_kind AND p.unit_source_confirmation_id IS NEW.unit_source_confirmation_id))
    BEGIN SELECT RAISE(ABORT,'INVALID_BOND_REVISION'); END;""",
])

# u=a*10^6+b, p=q*10^6+r. Verify face=a*p+b*q+(b*r)/10^6.
# b*q <= INT64_MAX and b*r < 10^12. Guard a*p before multiplying,
# then subtract each nonnegative term from face to avoid sum overflow/REAL.
u, p, f = 'NEW.original_units_scaled', 'NEW.face_value_per_unit_minor', 'NEW.face_amount_minor'
a, b, q, r = f'({u}/1000000)', f'({u}%1000000)', f'({p}/1000000)', f'({p}%1000000)'
SQL.append(f"""CREATE TRIGGER accounts_bond_conversion_guard BEFORE INSERT ON accounts_bondholdingrevision
    WHEN NEW.quantity_basis='UNITS_CONVERSION' AND CASE
      WHEN typeof({u})!='integer' OR typeof({p})!='integer' OR typeof({f})!='integer'
        OR {u}<0 OR {p}<0 OR {f}<0 THEN 1
      WHEN {p}>0 AND {a}>9223372036854775807/{p} THEN 1
      ELSE NOT ({b}*{r}%1000000=0 AND {f}>={a}*{p}
        AND {f}-{a}*{p}>={b}*{q} AND {f}-{a}*{p}-{b}*{q}=({b}*{r})/1000000) END
    BEGIN SELECT RAISE(ABORT,'BOND_QUANTITY_CONVERSION_MISMATCH'); END;""")


class Migration(migrations.Migration):
    dependencies = [("accounts", "0004_bond_manual_facts")]
    operations = [migrations.RunSQL(statement) for statement in SQL]
