"""SQLite protections for accepted records. Invoke from each concrete table's migration."""

from .values import require_identifier


def immutable_sql(table, primary_key="id"):
    """Block PK replacement; require recursive triggers for every other UNIQUE conflict."""
    require_identifier(table)
    require_identifier(primary_key)
    return [
        f'CREATE TRIGGER "{table}_no_update" BEFORE UPDATE ON "{table}" '
        "BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_RECORD'); END;",
        f'CREATE TRIGGER "{table}_no_delete" BEFORE DELETE ON "{table}" '
        "BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_RECORD'); END;",
        f'CREATE TRIGGER "{table}_no_replace" BEFORE INSERT ON "{table}" '
        f'WHEN EXISTS (SELECT 1 FROM "{table}" WHERE "{primary_key}" = NEW."{primary_key}") '
        "BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_RECORD'); END;",
        f'CREATE TRIGGER "{table}_safe_insert" BEFORE INSERT ON "{table}" '
        "WHEN (SELECT recursive_triggers FROM pragma_recursive_triggers) != 1 "
        "BEGIN SELECT RAISE(ABORT, 'UNSAFE_IMMUTABILITY_CONFIGURATION'); END;",
    ]
