"""PostgreSQL equivalents of the final SQLite application trigger inventory."""

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re


GUARD_WRITE_LOCK = 734091729156225713
SOURCE_DIGEST = "e5b4275a0c58e85f4bab56d7bb7c55d1fdb4861bb18bdef74096c0aba3cc03e5"
SOURCE_FILE = Path(__file__).with_name("data") / "postgresql_sqlite_guards_v1.json"
ORDER_DIGEST = "476f9c9df0809d00e9782221eee2daa604d079d4ab7b5c544b5c0a9c340e178c"
ORDER_FILE = SOURCE_FILE.with_name("postgresql_sqlite_trigger_order_v1.json")
DATED_OUTCOME_GUARDS = frozenset(('zz_accounts_dated_resolution_guard', 'zz_accounts_dated_preview_guard',
                                 'zz_accounts_dated_confirmation_guard'))
ASSET_REMOVAL_GUARDS = frozenset(('accounts_cash_confirmation_guard', 'accounts_cash_revision_guard',
                                 'accounts_dca_revision_guard', 'accounts_settlement_exact'))
IDENTIFIER = r"[a-z][a-z0-9_]{0,62}"
QUOTED_IDENTIFIER = rf'"?{IDENTIFIER}"?'
STRING = r"'(?:[^']|'')*'"
NORMALIZE_SOURCE = re.compile(rf"{STRING}|--[^\r\n]*|\s+")
TRIGGER = re.compile(
    rf"CREATE TRIGGER (?P<name>{QUOTED_IDENTIFIER}) (?P<timing>BEFORE|AFTER) "
    rf"(?P<event>INSERT|UPDATE|DELETE)(?: OF (?P<column>{IDENTIFIER}))? "
    rf"ON (?P<table>{QUOTED_IDENTIFIER})(?: WHEN (?P<predicate>.*?))? "
    r"BEGIN (?P<body>.*) END;?"
)
RAISE = re.compile(rf"SELECT RAISE\(ABORT,\s*(?P<message>{STRING})\)")
CONDITIONAL_RAISE = re.compile(rf"SELECT CASE WHEN (?P<predicate>.*) THEN RAISE\(ABORT,\s*(?P<message>{STRING})\) END")
RECURSION_CHECK = re.compile(r"\(SELECT recursive_triggers FROM pragma_recursive_triggers\)\s*!=\s*1")
BUSINESS_GENERATION = re.compile(
    r"UPDATE jobs_systemsetting SET version=version\+1,\s*value=json_set\(value,\s*'\$\.generation',\s*"
    r"json_extract\(value,\s*'\$\.generation'\)\s*\+\s*1\) WHERE key='collection-business-generation-v1'"
)
MARKET_GENERATION = re.compile(
    r"UPDATE market_marketstate SET (?P<column>data_generation|protection_generation)=(?P=column)\+1 WHERE id=1"
)
EVENT_TYPES = {"INSERT": 4, "DELETE": 8, "UPDATE": 16}
# The in-flight policy guard reads this mutable table, which has no source trigger of its own.
GUARD_DEPENDENCIES = {"market_sourcerefreshattempt"}


def advisory_lock_holder(cursor, key):
    """Identify the current holder of a fixed bigint advisory lock."""
    cursor.execute("""
        SELECT l.pid, a.application_name
          FROM pg_catalog.pg_locks l
          JOIN pg_catalog.pg_stat_activity a ON a.pid = l.pid
         WHERE l.locktype = 'advisory' AND l.granted AND l.objsubid = 1
           AND l.database = (SELECT oid FROM pg_catalog.pg_database WHERE datname = current_database())
           AND l.classid = %s AND l.objid = %s AND l.pid <> pg_backend_pid()
         LIMIT 1
    """, [key >> 32, key & 0xffffffff])
    return cursor.fetchone()


def lock_postgresql_guard_writes(connection, *, on_wait=None):
    """Serialize protected writes before an application transaction takes a snapshot."""
    if connection.vendor != "postgresql" or connection.get_autocommit():
        raise ValueError("PostgreSQL guard writes require an explicit transaction")
    waiting = False
    with connection.cursor() as cursor:
        cursor.execute("SHOW transaction_isolation")
        if cursor.fetchone() != ("read committed",):
            raise ValueError("PostgreSQL guard writes require READ COMMITTED")
        if on_wait is not None:
            cursor.execute("SELECT pg_catalog.pg_try_advisory_xact_lock(%s)", [GUARD_WRITE_LOCK])
            if cursor.fetchone()[0]:
                return
            waiting = True
    if waiting:
        # Isolate diagnostic failures so lock acquisition can still proceed.
        from django.db import DatabaseError, transaction

        try:
            with transaction.atomic(using=connection.alias), connection.cursor() as cursor:
                on_wait(advisory_lock_holder(cursor, GUARD_WRITE_LOCK))
        except DatabaseError:
            on_wait(None)
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_catalog.pg_advisory_xact_lock(%s)", [GUARD_WRITE_LOCK])


@dataclass(frozen=True)
class Guard:
    table: str
    name: str
    timing: str
    event: str
    column: str | None
    predicates: tuple[str, ...]
    body: str

    @property
    def trigger_name(self):
        # PostgreSQL fires peer triggers alphabetically. Keep the migration's SQLite order.
        # New outcome checks precede older peers in SQLite. Keep the original PostgreSQL identities.
        prefix = "f" if self.name in DATED_OUTCOME_GUARDS else "g"
        name = f"{prefix}{_source_order()[self.name]:03d}_{self.name}"
        if len(name) > 63:
            raise ValueError(f"Rehearsal PostgreSQL guard identifier is too long: {self.name}")
        return name

    @property
    def function(self):
        # Preserve the installed trigger's function identity when applying the
        # equivalent native-JSONB implementation to an existing database.
        body = _legacy_bond_quote_guard().body if self.name == 'market_bond_quote_side_guard' else self.body
        if self.name == 'accounts_financial_state_chain':
            # This identity is derived from migration 0017. The observer has no Django ORM.
            return "pam_guard_rule_aefaf0b034258c0285c235be"
        if self.name in ASSET_REMOVAL_GUARDS or self.name == 'accounts_cashflow_exact':
            body = _original_asset_removal_guard_bodies()[self.name]
        if self.name in STRATEGY_GUARDS:
            body = _original_strategy_guard_bodies()[self.name]
        if self.name in BOND_BANK_GUARDS:
            body = _original_bond_bank_guard_bodies()[self.name]
        return "pam_guard_rule_" + sha256(body.encode()).hexdigest()[:24]

    @property
    def event_type(self):
        return EVENT_TYPES[self.event] | 1 | (2 if self.timing == "BEFORE" else 0)


@dataclass(frozen=True)
class Function:
    name: str
    arguments: str
    result: str
    body: str
    language: str = "plpgsql"
    volatility: str = "VOLATILE"


def _sql_function(name, arguments, result, body):
    return Function("pam_guard_" + name, arguments, result, body, "sql", "IMMUTABLE")


LOCK_FUNCTION = Function("pam_guard_write_lock", "", "trigger", f"""BEGIN
    IF current_setting('transaction_isolation') <> 'read committed' THEN
        RAISE EXCEPTION USING ERRCODE = '25001', MESSAGE = 'PostgreSQL guard writes require READ COMMITTED';
    END IF;
    PERFORM pg_advisory_xact_lock({GUARD_WRITE_LOCK});
    RETURN NULL;
END;""")
TRUNCATE_FUNCTION = Function("pam_guard_no_truncate", "", "trigger", """BEGIN
    RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'PROTECTED_TABLE_TRUNCATE';
END;""")
SUPPORT_FUNCTIONS = (
    LOCK_FUNCTION,
    TRUNCATE_FUNCTION,
    _sql_function("identity", "item anyelement", "text", """
        SELECT CASE WHEN pg_typeof(item) = 'uuid'::regtype THEN replace(item::text, '-', '') ELSE item::text END
    """),
    _sql_function("typeof", "item anyelement", "text", """
        SELECT CASE WHEN item IS NULL THEN 'null'
            WHEN pg_typeof(item) IN ('smallint'::regtype, 'integer'::regtype, 'bigint'::regtype, 'boolean'::regtype) THEN 'integer'
            WHEN pg_typeof(item) IN ('text'::regtype, 'varchar'::regtype, 'uuid'::regtype,
                'date'::regtype, 'timestamp with time zone'::regtype, 'timestamp without time zone'::regtype) THEN 'text'
            WHEN pg_typeof(item) = 'bytea'::regtype THEN 'blob'
            ELSE 'real' END
    """),
    _sql_function("substr", "value text, start_at integer, take integer", "text", """
        SELECT substr(value, CASE WHEN start_at < 0 THEN greatest(1, length(value) + start_at + 1) ELSE start_at END, take)
    """),
    _sql_function("substr", "value text, start_at integer", "text", """
        SELECT substr(value, CASE WHEN start_at < 0 THEN greatest(1, length(value) + start_at + 1) ELSE start_at END)
    """),
    _sql_function("instr", "value text, needle text", "integer", "SELECT strpos(value, needle)"),
    _sql_function("json_quote", "value text", "text", "SELECT coalesce(to_json(value)::text, 'null')"),
    _sql_function("json_type", "value json", "text", """
        SELECT CASE json_typeof(value)
            WHEN 'string' THEN 'text'
            WHEN 'boolean' THEN value::text
            WHEN 'number' THEN CASE WHEN value::text ~ '^-?[0-9]+$' THEN 'integer' ELSE 'real' END
            ELSE json_typeof(value) END
    """),
    _sql_function("json_integer_range", "value json", "text", """
        SELECT CASE WHEN public.pam_guard_json_type(value) = 'integer'
                    AND (value::text)::numeric BETWEEN -9223372036854775808 AND 9223372036854775807
               THEN 'integer' ELSE 'real' END
    """),
    _sql_function("json_number", "value json", "numeric", """
        SELECT CASE WHEN json_typeof(value) = 'number' THEN (value::text)::numeric END
    """),
    _sql_function("json_text", "value json", "text", """
        SELECT CASE WHEN json_typeof(value) = 'string' THEN value #>> '{}' END
    """),
    _sql_function("json_each", "document json", "TABLE(key text, value text, type text, raw_value json, ordinal bigint)", """
        SELECT entry.key, entry.value #>> '{}', public.pam_guard_json_type(entry.value),
               entry.value, entry.ordinal
        FROM json_each(CASE WHEN json_typeof($1) = 'object' THEN $1 ELSE '{}'::json END)
             WITH ORDINALITY AS entry(key, value, ordinal)
        UNION ALL
        SELECT (entry.ordinal - 1)::text, entry.value #>> '{}',
               public.pam_guard_json_type(entry.value), entry.value, entry.ordinal
        FROM json_array_elements(CASE WHEN json_typeof($1) = 'array' THEN $1 ELSE '[]'::json END)
             WITH ORDINALITY AS entry(value, ordinal)
        UNION ALL
        SELECT NULL, $1 #>> '{}', public.pam_guard_json_type($1), $1, 1::bigint
        WHERE json_typeof($1) NOT IN ('object', 'array')
    """),
    _sql_function("json_array_length", "value json", "integer", """
        SELECT CASE WHEN value IS NULL THEN NULL
                    WHEN json_typeof(value) = 'array' THEN json_array_length(value) ELSE 0 END
    """),
    _sql_function("json_compact", "value text", "text", r"""
        SELECT string_agg(parts[1], '' ORDER BY ordinal)
        FROM regexp_matches(value, '"(?:[^"\\]|\\.)*"|[^[:space:]]', 'g')
             WITH ORDINALITY AS tokens(parts, ordinal)
    """),
    Function("pam_guard_datetime", "value text", "timestamptz", """BEGIN
        IF value IS NULL OR value !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}([ T][0-9]{2}:[0-9]{2})?' THEN
            RETURN NULL;
        END IF;
        RETURN value::timestamptz;
    EXCEPTION WHEN invalid_datetime_format OR datetime_field_overflow THEN
        RETURN NULL;
    END;""", volatility="STABLE"),
    _sql_function("julianday", "value timestamptz", "double precision", """
        SELECT 2440587.5 + round(extract(epoch FROM value) * 1000) / 86400000
    """),
    Function("pam_guard_julianday", "value text", "double precision", """
        SELECT public.pam_guard_julianday(public.pam_guard_datetime(value))
    """, "sql", "STABLE"),
    Function("pam_guard_utc_text", "value timestamptz", "text", """
        SELECT to_char(value AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS') ||
          CASE WHEN extract(microseconds FROM value)::int % 1000000 = 0 THEN ''
               ELSE to_char(value AT TIME ZONE 'UTC', '.US') END
        WHERE isfinite(value) AND extract(year FROM value AT TIME ZONE 'UTC') BETWEEN 1 AND 9999
    """, "sql", "STABLE"),
    Function("pam_guard_strftime", "pattern text, value timestamptz", "text", """
        SELECT to_char(value AT TIME ZONE 'UTC', 'MI:SS') WHERE pattern = '%M:%S' AND isfinite(value)
    """, "sql", "STABLE"),
    Function("pam_guard_strftime", "pattern text, value timestamptz, offset_spec text", "text", """
        SELECT to_char(value AT TIME ZONE INTERVAL '+08:00', 'HH24:MI:SS')
        WHERE pattern = '%H:%M:%S' AND offset_spec = '+8 hours' AND isfinite(value)
    """, "sql", "STABLE"),
    Function("pam_guard_strftime", "pattern text, value text, offset_spec text", "text", """
        SELECT to_char(public.pam_guard_datetime(value) AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')
        WHERE pattern = '%Y-%m-%d %H:%M:%S' AND offset_spec = '+0 seconds'
    """, "sql", "STABLE"),
)


def _normal_source(statement):
    return NORMALIZE_SOURCE.sub(lambda match: match[0] if match[0].startswith("'") else " ", statement).strip()


@lru_cache(maxsize=1)
def _sealed_source():
    with SOURCE_FILE.open(encoding="utf-8") as source:
        rows = tuple(tuple(row) for row in json.load(source))
    if _digest(rows) != SOURCE_DIGEST:
        raise ValueError("Rehearsal PostgreSQL guard manifest differs")
    return rows


def _digest(rows):
    return sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


@lru_cache(maxsize=1)
def _source_order():
    with ORDER_FILE.open(encoding="utf-8") as source:
        names = json.load(source)
    if _digest(names) != ORDER_DIGEST or set(names) != {name for _, name, _ in _source_guards()}:
        raise ValueError("Rehearsal PostgreSQL guard order manifest differs")
    return {name: order for order, name in enumerate([*names, *(name for _, name, _ in _bond_bank_additions())])}


ASSET_REMOVAL_MIGRATION = ('accounts', '0021_asset_removal')
CASH_ACCOUNT_SETTLEMENT_MIGRATION = ('accounts', '0023_cash_account_settlements')
BOND_BANK_GUARD_MIGRATION = ('market', '0038_chinabond_bank_guards')
BOND_BANK_GUARDS = frozenset({
    'market_rawbodywriteintent_insert_guard', 'market_bond_quote_snapshot_guard',
    'market_bond_quote_enrichment_origin', 'market_bond_quote_refresh_insert',
    'market_bond_quote_refresh_update', 'source_refresh_config_inflight_guard', 'source_refresh_config_version_guard',
})
# Frozen v2 admission identities for migration 0038. Extending the runtime
# registry requires a new guard revision before a new source can publish.
_BOND_BANK_BINDINGS = (
    ('SOURCE05', 'CHINABOND_ABC_0002'),
    ('SOURCE05_ICBC', 'CHINABOND_ICBC_0001'),
    ('SOURCE05_BOC', 'CHINABOND_BOC_0003'),
    ('SOURCE05_CCB', 'CHINABOND_CCB_0004'),
    ('SOURCE05_BOCOM', 'CHINABOND_BOCOM_0171'),
    ('SOURCE05_CMB', 'CHINABOND_CMB_0172'),
)
_BOND_POLICY_PARTITIONS = ','.join(
    f"'bond_refresh:{source}'" for source, _ in _BOND_BANK_BINDINGS if source != 'SOURCE05'
)
_BOND_MASTER_DELETE_GUARD = (
    'market_sourcerefreshpolicy', 'source_refresh_bond_master_delete_guard',
    "CREATE TRIGGER source_refresh_bond_master_delete_guard BEFORE DELETE ON market_sourcerefreshpolicy "
    f"WHEN OLD.policy_id='bond_refresh' AND EXISTS(SELECT 1 FROM market_sourcerefreshattempt "
    f"WHERE policy_id IN ({_BOND_POLICY_PARTITIONS})) "
    "BEGIN SELECT RAISE(ABORT,'Source policy has bank attempts'); END",
)
_NOTICE_OVERRIDE_TABLE = 'market_purchasenoticeoverride'


@lru_cache(maxsize=1)
def _bond_bank_additions():
    from .immutability import immutable_sql

    # 0037 already installs these on SQLite. Install their native equivalents
    # once on PostgreSQL so a fresh SQLite seed and native catalog agree.
    overrides = tuple((_NOTICE_OVERRIDE_TABLE, f'{_NOTICE_OVERRIDE_TABLE}_{suffix}', _normal_source(sql.rstrip(';')))
                      for suffix, sql in zip(('no_update', 'no_delete', 'no_replace', 'safe_insert'),
                                             immutable_sql(_NOTICE_OVERRIDE_TABLE), strict=True))
    return (_BOND_MASTER_DELETE_GUARD, *reversed(overrides))


@lru_cache(maxsize=1)
def asset_removal_source():
    """Guard revision installed by accounts.0021. The sealed v1 remains valid for older databases."""
    source = {name: sql for _, name, sql in _sealed_source() if name in ASSET_REMOVAL_GUARDS}
    source['accounts_cash_confirmation_guard'] = source['accounts_cash_confirmation_guard'].replace(
        "NEW.purpose IS NOT 'MANUAL_CONFIRMATION_V1'",
        "(NEW.purpose NOT IN ('MANUAL_CONFIRMATION_V1','HOLDING_ARCHIVE_V1') OR "
        "(NEW.purpose='HOLDING_ARCHIVE_V1' AND NEW.source_kind!='USER_MANUAL'))",
    )
    source['accounts_cash_revision_guard'] = source['accounts_cash_revision_guard'].replace(
        "c.purpose='MANUAL_CONFIRMATION_V1'",
        """c.purpose=CASE WHEN NEW.operation='ARCHIVE' THEN 'HOLDING_ARCHIVE_V1' ELSE 'MANUAL_CONFIRMATION_V1' END""",
    ).replace(
        'AND new.published_generation>old.published_generation',
        """AND new.published_generation>old.published_generation
          AND p.operation!='ARCHIVE'
          AND (NEW.operation!='ARCHIVE' OR (
            p.amount_minor=0 AND NEW.amount_minor=0 AND p.cash_kind!='FIXED_EXPENSE'
            AND NEW.as_of_date>=p.as_of_date AND NEW.cash_kind=p.cash_kind
            AND NEW.currency=p.currency AND NEW.storage_label IS p.storage_label
            AND NEW.planned_use IS p.planned_use AND NEW.intended_asset_class IS p.intended_asset_class
            AND NEW.intended_equity_bucket IS p.intended_equity_bucket
          ))""",
    )
    source['accounts_dca_revision_guard'] = source['accounts_dca_revision_guard'].replace(
        'AND new.published_generation>old.published_generation',
        """AND new.published_generation>old.published_generation
          AND (NEW.removed IS NULL OR (
            p.removed IS NULL AND NEW.as_of_date>=p.as_of_date
            AND NEW.amount_minor=p.amount_minor AND NEW.frequency_kind=p.frequency_kind
            AND NEW.frequency_schema_version=p.frequency_schema_version
            AND NEW.effective_date=p.effective_date AND NEW.purchase_terms IS p.purchase_terms
          ))""",
    )
    source['accounts_settlement_exact'] = source['accounts_settlement_exact'].replace(
        "BEGIN SELECT RAISE(ABORT,'INVALID_INVESTMENT_SETTLEMENT')",
        """OR (NEW.cash_position_revision_id IS NOT NULL AND (
          NEW.kind!='SELL' OR NOT EXISTS(
            SELECT 1 FROM accounts_cashpositionrevision r
            JOIN accounts_cashpositionrevision p ON p.revision_id=r.previous_revision_id
            JOIN accounts_cashposition s ON s.id=r.position_id
            JOIN accounts_accountconfirmation c ON c.id=r.confirmation_id
            JOIN accounts_accountconfirmation a ON a.id=NEW.confirmation_id
            WHERE r.revision_id=NEW.cash_position_revision_id AND r.position_id=p.position_id
              AND r.operation='REVISE' AND p.operation!='ARCHIVE' AND r.cash_kind!='FIXED_EXPENSE'
              AND s.owner_id=NEW.owner_id AND c.owner_id=NEW.owner_id AND c.module='cash'
              AND c.purpose='MANUAL_CONFIRMATION_V1'
              AND c.as_of_date=a.as_of_date AND c.confirmed_at=a.confirmed_at
              AND c.published_generation=a.published_generation+1
              AND r.amount_minor-p.amount_minor=NEW.amount_minor
          )))
        BEGIN SELECT RAISE(ABORT,'INVALID_INVESTMENT_SETTLEMENT')""",
    )
    return {name: _normal_source(sql) for name, sql in source.items()}


def _asset_removal_migrated(connection):
    return _migration_recorded(connection, ASSET_REMOVAL_MIGRATION)


def _migration_recorded(connection, migration):
    # The trial monitor passes a raw PostgreSQL connection through a catalog adapter.
    with connection.cursor() as cursor:
        cursor.execute("SELECT to_regclass('public.django_migrations') IS NOT NULL")
        if not cursor.fetchone()[0]:
            return False
        cursor.execute("""SELECT EXISTS (
            SELECT 1 FROM public.django_migrations WHERE app = %s AND name = %s
        )""", migration)
        return cursor.fetchone()[0]


@lru_cache(maxsize=1)
def cash_account_settlement_source():
    settlement = asset_removal_source()['accounts_settlement_exact'].replace(
        "NEW.kind!='SELL' OR NOT EXISTS", "NEW.kind NOT IN ('SELL','BUY') OR NOT EXISTS"
    ).replace("r.amount_minor-p.amount_minor=NEW.amount_minor",
        "r.amount_minor-p.amount_minor=CASE WHEN NEW.kind='BUY' THEN -NEW.amount_minor ELSE NEW.amount_minor END")
    cashflow = next(sql for _, name, sql in _sealed_source() if name == 'accounts_cashflow_exact')
    cashflow = cashflow.replace("BEGIN SELECT RAISE(ABORT,'INVALID_CASHFLOW_EVENT')",
        """OR (NEW.cash_position_revision_id IS NOT NULL AND NEW.deduplication_key IS NULL)
        OR (NEW.deduplication_key IS NOT NULL AND (
          NEW.amount_minor<=0 OR NOT (
            (NEW.kind='SALARY' AND NEW.cash_position_revision_id IS NOT NULL
              AND NEW.deduplication_key='salary:'||substr(CAST(NEW.as_of_date AS TEXT),1,7))
            OR (NEW.kind='EXPENSE' AND (NEW.deduplication_key LIKE 'fixed:%' OR NEW.deduplication_key LIKE 'debt:%'))
          )
          OR (NEW.cash_position_revision_id IS NOT NULL AND NOT EXISTS(
            SELECT 1 FROM accounts_cashpositionrevision r
            JOIN accounts_cashpositionrevision p ON p.revision_id=r.previous_revision_id
            JOIN accounts_cashposition s ON s.id=r.position_id
            JOIN accounts_accountconfirmation c ON c.id=r.confirmation_id
            WHERE r.revision_id=NEW.cash_position_revision_id AND r.position_id=p.position_id
              AND r.operation='REVISE' AND p.operation!='ARCHIVE' AND r.cash_kind!='FIXED_EXPENSE'
              AND s.owner_id=NEW.owner_id AND c.owner_id=NEW.owner_id AND c.module='cash'
              AND c.purpose='MANUAL_CONFIRMATION_V1'
              AND replace(c.idempotency_key,'-','')='paymentcash:'||replace(CAST(NEW.id AS TEXT),'-','')
              AND c.request_hash=NEW.request_hash AND c.as_of_date=NEW.as_of_date AND c.confirmed_at=NEW.created_at
              AND c.published_generation=NEW.published_generation
              AND r.cash_kind=p.cash_kind AND r.currency=p.currency AND r.storage_label IS p.storage_label
              AND r.planned_use IS p.planned_use AND r.intended_asset_class IS p.intended_asset_class
              AND r.intended_equity_bucket IS p.intended_equity_bucket
              AND r.amount_minor-p.amount_minor=CASE WHEN NEW.kind='SALARY' THEN NEW.amount_minor ELSE -NEW.amount_minor END
          ))
        ))
        BEGIN SELECT RAISE(ABORT,'INVALID_CASHFLOW_EVENT')""")
    return {'accounts_settlement_exact': _normal_source(settlement), 'accounts_cashflow_exact': _normal_source(cashflow)}


@lru_cache(maxsize=1)
def bond_bank_source():
    guards = {name: sql for _, name, sql in _sealed_source() if name in BOND_BANK_GUARDS}

    def replace(name, prior, revised):
        if guards[name].count(prior) != 1:
            raise ValueError(f'Unexpected ChinaBond guard anchor: {name}')
        guards[name] = guards[name].replace(prior, revised)

    def binding(alias):
        cases = ' '.join(f"WHEN '{source}' THEN '{profile}'" for source, profile in _BOND_BANK_BINDINGS)
        return (f"(json_extract({alias}.spec,'$.profile_id')=CASE {alias}.identifier {cases} END "
                f"AND json_extract({alias}.spec,'$.profile_version')='1' "
                f"AND json_extract({alias}.spec,'$.spec_kind')='RAW_EVIDENCE_V1')")

    for name, alias in (('market_bond_quote_snapshot_guard', 's'), ('market_bond_quote_enrichment_origin', 'src'),
                        ('market_bond_quote_refresh_insert', 's'), ('market_bond_quote_refresh_update', 's')):
        replace(name, f"{alias}.identifier='SOURCE05'", binding(alias))

    # The manifest must bind the same source as both the source FK and raw
    # evidence inside the existing NOT EXISTS check.
    snapshot = 'market_bond_quote_snapshot_guard'
    replace(snapshot, "OR json_extract(NEW.manifest,'$.source_binding[0]') IS NOT 'SOURCE05' ", '')
    replace(snapshot, "e.id=NEW.raw_evidence_id AND s.id=NEW.source_id",
            "e.id=NEW.raw_evidence_id AND s.id=NEW.source_id AND json_extract(NEW.manifest,'$.source_binding[0]')=s.identifier")

    v1 = "s.version='1' AND json_extract(s.spec,'$.validator_binding')='S05-REAL-OBSERVED-STRICT-v1'"
    v2 = "s.version='2' AND json_extract(s.spec,'$.validator_binding')='S05-REAL-OBSERVED-STRICT-v2'"
    replace('market_rawbodywriteintent_insert_guard', f"s.identifier='SOURCE05' AND ( ({v1}) OR ({v2}))",
            f"((s.identifier='SOURCE05' AND json_extract(s.spec,'$.profile_id')='CHINABOND_ABC_0002' AND {v1}) "
            f"OR ({binding('s')} AND {v2}))")

    # All banks still take configuration from the shared policy. Freeze its
    # configuration while any of its partitioned attempts owns a capability.
    replace('source_refresh_config_inflight_guard', 'policy_id=OLD.policy_id',
            f"(policy_id=OLD.policy_id OR (OLD.policy_id='bond_refresh' AND policy_id IN ({_BOND_POLICY_PARTITIONS})))")
    replace('source_refresh_config_version_guard', 'WHEN NEW.policy_id!=OLD.policy_id',
            f'WHEN OLD.policy_id IN ({_BOND_POLICY_PARTITIONS}) OR NEW.policy_id!=OLD.policy_id')
    return {name: _normal_source(sql) for name, sql in guards.items()}


RESERVE_HORIZON = ('strategy', '0009_reserve_horizon')
STRATEGY_V4 = ('strategy', '0007_asymmetric')
STRATEGY_GUARDS = frozenset({'strategy_parameter_schema_guard', 'strategy_group_switch_guard',
                             'strategy_benchmark_weight_guard'})


@lru_cache(maxsize=1)
def _original_strategy_guard_bodies():
    return {name: _compile(table, name, sql).body
            for table, name, sql in _sealed_source() if name in STRATEGY_GUARDS}


@lru_cache(maxsize=1)
def strategy_v4_source():
    from importlib import import_module
    transform = import_module('pam.strategy.migrations.0007_asymmetric').v4_guards
    return {name: _normal_source(sql) for name, sql in transform(
        {name: sql for _, name, sql in _sealed_source()}).items()}


def reserve_guard():
    sql = strategy_v4_source()['strategy_parameter_schema_guard']
    old = "NEW.canonical_value IN ('6','7','8')"
    if sql.count(old) != 1:
        raise ValueError('Unexpected reserve guard')
    return sql.replace(old, "NEW.canonical_value IN ('6','7','8','9')")


def _has_reserve_guard(rows):
    return any(name == 'strategy_parameter_schema_guard' and _normal_source(sql) == reserve_guard()
               for _, name, sql in rows)


def _has_strategy_v4(rows):
    name = 'strategy_group_switch_guard'
    return any(key == name and _normal_source(sql) == strategy_v4_source()[name] for _, key, sql in rows)


CASH_ARCHIVE_MIGRATION = ('accounts', '0025_cash_archive_guard')
CASH_ARCHIVE_GUARD = 'accounts_cash_confirmation_guard'


@lru_cache(maxsize=1)
def cash_archive_source():
    old = asset_removal_source()[CASH_ARCHIVE_GUARD]
    return _normal_source(old.replace("NEW.source_kind!='USER_MANUAL'", """(
        NEW.source_kind!='USER_MANUAL' OR NOT EXISTS(
            SELECT 1 FROM accounts_cashpositionrevision r
            JOIN accounts_cashposition p ON p.id=r.position_id
            WHERE p.owner_id=NEW.owner_id AND r.amount_minor=0 AND r.as_of_date<=NEW.as_of_date
              AND r.operation!='ARCHIVE' AND r.cash_kind!='FIXED_EXPENSE'
              AND NOT EXISTS(SELECT 1 FROM accounts_cashpositionrevision n WHERE n.previous_revision_id=r.revision_id)
        ))"""))


def _has_cash_archive_guard(rows):
    return any(name == CASH_ARCHIVE_GUARD and _normal_source(sql) == cash_archive_source()
               for _, name, sql in rows)


def _source_guards(source_triggers=None, *, asset_removal=False, cash_account_settlement=False,
                   bond_bank=False, strategy_v4=None, cash_archive=None, reserve9=None):
    if strategy_v4 is None and source_triggers is not None:
        strategy_v4 = _has_strategy_v4(source_triggers)
    if cash_archive is None and source_triggers is not None:
        cash_archive = _has_cash_archive_guard(source_triggers)
    expected = _sealed_source()
    replacements = asset_removal_source() if asset_removal else {}
    if cash_account_settlement:
        if not asset_removal:
            raise ValueError('Cash account settlement requires asset removal schema')
        replacements = {**replacements, **cash_account_settlement_source()}
    if bond_bank:
        replacements = {**replacements, **bond_bank_source()}
    if cash_archive:
        if not asset_removal:
            raise ValueError('Cash archive guard requires asset removal schema')
        replacements = {**replacements, CASH_ARCHIVE_GUARD: cash_archive_source()}
    if strategy_v4:
        replacements = {**replacements, **strategy_v4_source()}
        if reserve9 is None and source_triggers is not None:
            reserve9 = _has_reserve_guard(source_triggers)
        if reserve9:
            replacements['strategy_parameter_schema_guard'] = reserve_guard()
    expected = tuple((table, name, replacements.get(name, sql)) for table, name, sql in expected)
    if bond_bank:
        expected = tuple(sorted((*expected, *_bond_bank_additions())))
    if source_triggers is not None:
        actual = tuple(sorted((table, name, _normal_source(sql)) for table, name, sql in source_triggers))
        if actual != expected:
            raise ValueError("Rehearsal SQLite source trigger inventory differs")
        # An upgrade and a fresh migration can interleave guards on independent tables.
        names = [name for _, name, _ in source_triggers]
        expected_names = {name for _, name, _ in expected}
        order = [name for name in _source_order() if name in expected_names]
        new_names = DATED_OUTCOME_GUARDS | {name for table, name, sql in expected if table == 'accounts_datedfundcheck'}
        # 0020 recreates financial-table peers in their existing firing order.
        new_names |= {name for table, name, _ in expected if table == 'accounts_financialstaterevision'}
        if asset_removal:
            tables = {table for table, name, sql in expected if name in replacements or
                any(target in sql for target in ('accounts_dcaplanrevision', 'accounts_cashpositionrevision', 'accounts_investmentsettlement'))}
            new_names |= {name for table, name, _ in expected if table in tables}
        if cash_account_settlement:
            new_names |= {name for table, name, _ in expected if table == 'accounts_cashflowevent'}
        if bond_bank:
            banks = {table for table, name, _ in expected if name in BOND_BANK_GUARDS}
            banks.add(_NOTICE_OVERRIDE_TABLE)
            new_names |= {name for table, name, _ in expected if table in banks}
        if [name for name in names if name not in new_names] != [name for name in order if name not in new_names]:
            raise ValueError("Rehearsal SQLite source trigger order differs")
        for table in {table for table, name, _ in expected if name in new_names}:
            peers = {name for source_table, name, _ in expected if source_table == table}
            if table == _NOTICE_OVERRIDE_TABLE:
                # DELETE and UPDATE have one guard each. Only the two INSERT
                # guards have an observable relative firing order.
                peers = {name for name in peers if name.endswith(('_safe_insert', '_no_replace'))}
            expected_peers = sorted(peers, key=lambda name: (name not in DATED_OUTCOME_GUARDS, _source_order()[name]))
            if [name for name in names if name in peers] != expected_peers:
                raise ValueError("Rehearsal SQLite source trigger order differs")
    return expected


def _glob_regex(pattern):
    """All current SQLite glob patterns are literals using *, ?, or a character class."""
    parts = []
    for match in re.finditer(r"\[[^]]+\]|.", pattern):
        token = match[0]
        if token.startswith("["):
            parts.append(token)
        elif token in {"*", "?"}:
            parts.append(".*" if token == "*" else ".")
        else:
            parts.append(re.escape(token))
    return "^" + "".join(parts) + "$"


def _rewrite_json_calls(predicate):
    # The sealed inventory calls these functions with a single column and optional literal path.
    call = re.compile(
        r"\b(?P<func>json_extract|json_type|json_each|json_array_length)\("
        rf"(?P<column>(?:[A-Za-z][A-Za-z0-9_]*\.)?{IDENTIFIER})(?:,\s*(?P<path>{STRING}))?\)"
    )

    def rewrite(match):
        kind, column, path = match.group("func", "column", "path")
        segments = []
        if path:
            remaining = path[2:-1]
            while remaining:
                part = re.match(r'\.(?:"([^"]+)"|([a-zA-Z0-9_]+))|\[(\d+)\]', remaining)
                if part is None:
                    raise ValueError("Rehearsal unsupported PostgreSQL guard JSON path")
                segments.append(next(value for value in part.groups() if value is not None))
                remaining = remaining[part.end():]
        keys = ", ".join("'" + segment.replace("'", "''") + "'" for segment in segments)
        data = f"(({column})::json #> ARRAY[{keys}]::text[])" if segments else f"({column})::json"
        if kind == "json_extract":
            following = predicate[match.end():]
            # SQLite JSON scalars are dynamically typed. Only these comparisons use numbers.
            numeric = re.match(r"\s*(?:IS DISTINCT FROM\s+\d|<\s*\d|BETWEEN\s+\d)", following) or path == "'$.max_bytes'"
            helper = "json_number" if numeric else "json_text"
            if path in {"'$.provenance'", "'$.date_binding'"}:
                return f"({data})::jsonb"
            return f"public.pam_guard_{helper}({data})"
        return f"public.pam_guard_{kind}({data})"

    return call.sub(rewrite, predicate)


def _bond_quote_native_jsonb(statement):
    # The snapshot guard already requires a nonempty array. Stay in jsonb for
    # each side instead of serializing every candidate row and parsing it again
    # for each key comparison. Keep JSON string and SQL NULL semantics exact.
    old = "public.pam_guard_json_each(((s.manifest)::json #> ARRAY['sides']::text[])) p"
    if statement.count(old) != 1:
        raise ValueError('PostgreSQL bond quote side guard anchor differs')
    statement = statement.replace(old, "LATERAL pg_catalog.jsonb_array_elements("
        "CASE WHEN pg_catalog.jsonb_typeof(s.manifest->'sides') = 'array' "
        "THEN s.manifest->'sides' ELSE '[]'::jsonb END) AS p(value)")
    statement, count = re.subn(
        r"public\.pam_guard_json_text\(\(\(p\.value\)::json #> ARRAY\['([a-z_]+)'\]::text\[\]\)\)",
        lambda match: (f"(CASE WHEN pg_catalog.jsonb_typeof(p.value->'{match[1]}') = 'string' "
                       f"THEN p.value->>'{match[1]}' END)"), statement)
    if count != 14:
        raise ValueError('PostgreSQL bond quote side string bindings differ')
    provenance = "(((p.value)::json #> ARRAY['provenance']::text[]))::jsonb"
    if statement.count(provenance) != 1:
        raise ValueError('PostgreSQL bond quote side provenance binding differs')
    return statement.replace(provenance, "(p.value->'provenance')")


def _predicate(statement, name, *, native_bond_quote=True):
    statement = RECURSION_CHECK.sub("FALSE", statement)
    # PostgreSQL stores these columns as boolean and these CASE arms must be boolean.
    statement = re.sub(
        r"\b((?:[a-z]+\.)?(?:active|enabled|durable|initial))(?=\s*(?:NOT IN \(0,\s*1\)|=\s*[01]\b))",
        r"(\1)::int", statement, flags=re.IGNORECASE,
    )
    if name in {"accounts_bond_conversion_guard", "strategy_parameter_schema_guard"}:
        statement = re.sub(r"\b(THEN|ELSE) 1\b", r"\1 TRUE", statement)
    if name.startswith("jobs_"):
        statement = re.sub(r"OLD\.(generation|version|config_version) \+ 1", r"OLD.\1::numeric + 1", statement)
    statement = re.sub(r"\b(old|new)(?=[. ])", r"row_\1", statement)

    statement = re.sub(r"\bIS(?! (?:NOT )?NULL\b)( NOT)? ",
                       lambda match: "IS DISTINCT FROM " if match[1] else "IS NOT DISTINCT FROM ", statement)
    statement = re.sub(r"\b(NOT )?GLOB '([^']*)'",
                       lambda match: ("!~" if match[1] else "~") + " ('" + _glob_regex(match[2]) + "' COLLATE \"C\")",
                       statement)
    statement = re.sub(r"\bNOT LIKE\b", "NOT ILIKE", statement)
    statement = re.sub(r"\blength\(CAST\(([^()]+) AS BLOB\)\)", r"octet_length((\1)::text)", statement)
    statement = re.sub(r"\bAS REAL\b", "AS double precision", statement)
    statement = re.sub(r"\btypeof\((\w+\.\w+)\)", r"public.pam_guard_typeof(\1)", statement)
    statement = statement.replace("typeof(json_extract(ref.value, '$.version'))",
                                  "public.pam_guard_json_integer_range((ref.value::json #> ARRAY['version']))")
    if name == "accounts_financial_state_chain":
        statement = statement.replace("date(NEW.created_at,'+8 hours')", "(NEW.created_at AT TIME ZONE 'Asia/Shanghai')::date")
    if name == "core_coreaudit_payload_guard":
        statement = statement.replace("json_extract(ref.value, '$.version') < 1",
                                      "public.pam_guard_json_number(ref.value::json #> ARRAY['version']) < 1")

    statement = _rewrite_json_calls(statement)
    statement = re.sub(r"\bjson\((\w+\.\w+)\)", r"public.pam_guard_json_compact((\1)::text)", statement)
    statement = re.sub(r"\bjson_valid\((\w+\.\w+)\)\s*!=\s*1\b", r"((\1)::text IS NOT JSON)", statement)
    statement = re.sub(r"\bjson_valid\((\w+\.\w+)\)", r"((\1)::text IS JSON)", statement)
    statement = re.sub(r"\bjson_quote\(", "public.pam_guard_json_quote(", statement)
    statement = re.sub(r"\b(substr|instr|julianday|datetime)\(", r"public.pam_guard_\1(", statement)
    statement = re.sub(r"\bstrftime\(", "public.pam_guard_strftime(", statement)
    statement = re.sub(r"\b(date|time)\((\w+\.\w+),\s*'\+8 hours'\)",
                       r"((\2 AT TIME ZONE INTERVAL '+08:00')::\1)", statement)
    # SQLite time() discards fractional seconds and compares canonical HH:MM:SS text.
    statement = re.sub(r"\(\((\w+\.\w+) AT TIME ZONE INTERVAL '\+08:00'\)::time\)",
                       r"to_char(\1 AT TIME ZONE INTERVAL '+08:00', 'HH24:MI:SS')", statement)
    statement = re.sub(r"\bdate\((NEW\.quote_date)\)", r"(CASE WHEN isfinite(\1) THEN \1::text END)", statement)

    if name == "core_api_receipt_insert_guard":
        statement = re.sub(r"\bNEW\.(id|result_id)\b", r"replace(NEW.\1::text, '-', '')", statement)
        if "NEW.created_at" in statement:
            statement = statement.replace("NEW.created_at", "public.pam_guard_utc_text(NEW.created_at)")
            statement = "public.pam_guard_utc_text(NEW.created_at) IS NULL OR " + statement
    if name == "intraday_attempt_binding":
        statement = re.sub(r"\bNEW\.token\b", "public.pam_guard_identity(NEW.token)", statement)
    if name == "strategy_parameter_schema_guard":
        statement = statement.replace("value NOT BETWEEN 1 AND 12", "public.pam_guard_json_number(raw_value) NOT BETWEEN 1 AND 12")
        statement = statement.replace("a.key<b.key WHERE a.value>b.value", "a.ordinal<b.ordinal WHERE public.pam_guard_json_number(a.raw_value)>public.pam_guard_json_number(b.raw_value)")
        statement = statement.replace("count(DISTINCT value)", "count(DISTINCT public.pam_guard_json_number(raw_value))")
    if name in {"market_bond_quote_side_guard", "market_bond_quote_snapshot_guard"}:
        statement = re.sub(r"public\.pam_guard_json_compact\(\((NEW\.(?:field_provenance|date_binding))\)::text\)", r"\1::jsonb", statement)

    # Preserve SQLite's UUID spelling only where a UUID is passed to a text operation.
    statement = re.sub(r"(public\.pam_guard_substr\()(NEW\.(?:quote_id|raw_evidence_id))(?=,)",
                       r"\1replace(\2::text, '-', '')", statement)
    statement = re.sub(r"\bpam_market_allowed\((" + STRING + r"),\s*([\w.\"]+)\)",
                       r"public.pam_market_allowed(\1, public.pam_guard_identity(\2))", statement)
    statement = re.sub(r"\breplace\((p\.reference),\s*'-',\s*''\)", r"replace(\1::text,'-','')", statement)
    statement = re.sub(r"\b((?:q|e)\.id|\bid)\s*=\s*(replace\((?:i\.value|NEW\.target_identity),'-',''\))",
                       r"public.pam_guard_identity(\1)=\2", statement)
    statement = re.sub(r"(replace\(public\.pam_guard_json_text\([^]]*\][^,]*\),'-',''\))\s*(=|IS NOT DISTINCT FROM)\s*(NEW\.(?:id|maturity_revision_id)|e\.id)",
                       r"\1 \2 public.pam_guard_identity(\3)", statement)
    statement = re.sub(r"(replace\(p\.reference::text,'-',''\)=)(NEW\.snapshot_id|s\.id)",
                       r"\1public.pam_guard_identity(\2)", statement)

    text_bindings = {
        "market_bond_revision_provenance": ("document_date",),
        "market_bond_quote_side_guard": ("maturity_date",),
        "market_bond_quote_snapshot_guard": ("quote_date",),
        "daily_reference_snapshot_binding": ("business_date",),
        "market_purchase_fact_origin": ("source_id",),
        "market_universe_staged": ("assessment_cutoff", "publication_version_date"),
        "market_yieldbenchmarksnapshot_binding": ("business_date",),
    }
    for column in text_bindings.get(name, ()):
        statement = re.sub(rf"(IS (?:NOT )?DISTINCT FROM NEW\.{column})\b", r"\1::text", statement)
    if name == "market_bond_quote_side_guard":
        statement = re.sub(r"(=\s*NEW\.maturity_date)\b", r"\1::text", statement)
    if name == "product_summary_snapshot_binding":
        statement = statement.replace("((NEW.observed_at AT TIME ZONE INTERVAL '+08:00')::date)",
                                      "((NEW.observed_at AT TIME ZONE INTERVAL '+08:00')::date)::text")
    statement = re.sub(r'(\b(?:FROM|JOIN)\s+)("?(?:accounts|calculation|core|history|jobs|market|strategy)_[a-z0-9_]+"?)',
                       r"\1public.\2", statement)
    if name == 'market_bond_quote_side_guard' and native_bond_quote:
        statement = _bond_quote_native_jsonb(statement)
    return statement


def _raise(message):
    return f"RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = {message};"


def _compile(table, name, statement, *, native_bond_quote=True):
    match = TRIGGER.fullmatch(statement)
    if match is None or (match["table"].strip('"'), match["name"].strip('"')) != (table, name):
        raise ValueError(f"Rehearsal unsupported PostgreSQL guard statement: {name}")
    statements = match["body"].removesuffix(";").split("; ")
    predicates = []
    code = []
    for command in map(str.strip, statements):
        if condition := CONDITIONAL_RAISE.fullmatch(command):
            sql = _predicate(condition["predicate"], name, native_bond_quote=native_bond_quote)
            predicates.append(sql)
            code.append(f"IF ({sql}) THEN {_raise(condition['message'])} END IF;")
        elif rejection := RAISE.fullmatch(command):
            code.append(_raise(rejection["message"]))
        elif BUSINESS_GENERATION.fullmatch(command):
            code.append("UPDATE public.jobs_systemsetting SET version = version + 1, "
                        "value = jsonb_set(value, '{generation}', "
                        "to_jsonb((value->>'generation')::bigint + 1)) "
                        "WHERE key = 'collection-business-generation-v1';")
        elif update := MARKET_GENERATION.fullmatch(command):
            column = update["column"]
            code.append(f"UPDATE public.market_marketstate SET {column} = {column} + 1 WHERE id = 1;")
        else:
            raise ValueError(f"Rehearsal unsupported PostgreSQL guard body: {name}")
    if match["predicate"]:
        sql = _predicate(match["predicate"], name, native_bond_quote=native_bond_quote)
        predicates.append(sql)
        code = [f"IF ({sql}) THEN", *code, "END IF;"]
    code.append("RETURN OLD;" if match["event"] == "DELETE" else "RETURN NEW;")
    body = "\n".join(("BEGIN", *code, "END;"))
    return Guard(table, name, match["timing"], match["event"], match["column"], tuple(predicates), body)


@lru_cache(maxsize=8)
def _compiled_guards(asset_removal=False, cash_account_settlement=False, bond_bank=False, strategy_v4=False,
                     cash_archive=False, reserve9=False):
    return tuple(_compile(*row) for row in _source_guards(asset_removal=asset_removal,
        cash_account_settlement=cash_account_settlement, bond_bank=bond_bank, strategy_v4=strategy_v4, cash_archive=cash_archive, reserve9=reserve9))


@lru_cache(maxsize=1)
def _original_bond_bank_guard_bodies():
    return {name: _compile(table, name, sql).body
            for table, name, sql in _sealed_source() if name in BOND_BANK_GUARDS}


@lru_cache(maxsize=1)
def _original_asset_removal_guard_bodies():
    # PostgreSQL triggers are already bound to the function names derived from these bodies.
    return {name: _compile(table, name, sql).body
            for table, name, sql in _sealed_source()
            if name in ASSET_REMOVAL_GUARDS or name == 'accounts_cashflow_exact'}


@lru_cache(maxsize=1)
def _legacy_bond_quote_guard():
    source = next(row for row in _source_guards() if row[1] == 'market_bond_quote_side_guard')
    return _compile(*source, native_bond_quote=False)


@lru_cache(maxsize=1)
def _legacy_financial_guard():
    from importlib import import_module
    from django.conf import settings
    package = settings.MIGRATION_MODULES.get("accounts", "pam.accounts.migrations")
    source = import_module(".0017_financial_state", package=package).Migration.operations[-1].sql
    return _compile("accounts_financialstaterevision", "accounts_financial_state_chain", _normal_source(source))


def _functions(guards):
    functions = {Function(guard.function, "", "trigger", guard.body) for guard in guards}
    # SQL functions resolve their callees on definition. The compactor is used by json_text.
    support = sorted(SUPPORT_FUNCTIONS, key=lambda function: function.name != "pam_guard_json_compact")
    return (*support, *sorted(functions, key=lambda function: function.name))


def _trigger_inventory(guards):
    inventory = {(guard.table, guard.trigger_name): (guard.event_type, guard.column or "", guard.function)
                 for guard in guards}
    guarded_tables = {guard.table for guard in guards}
    for table in guarded_tables | GUARD_DEPENDENCIES:
        inventory[table, "pam_guard_serialize_writes"] = (30, "", LOCK_FUNCTION.name)
    for table in guarded_tables:
        inventory[table, "pam_guard_reject_truncate"] = (34, "", TRUNCATE_FUNCTION.name)
    return inventory


def _validate_predicates(cursor, guard):
    if not guard.predicates:
        return
    table = f'public."{guard.table}"'
    aliases = f"(SELECT ($1::{table}).*) AS old, (SELECT ($2::{table}).*) AS new"
    for predicate in guard.predicates:
        try:
            cursor.execute(f"PREPARE pam_guard_predicate ({table}, {table}) AS "
                           f"SELECT CASE WHEN ({predicate}) THEN TRUE ELSE FALSE END FROM {aliases}")
        except Exception as error:
            raise ValueError(f"Rehearsal PostgreSQL guard predicate rejected: {guard.name}") from error
        cursor.execute("DEALLOCATE pam_guard_predicate")


def install_postgresql_guards(connection, source_triggers=None):
    """Install a sealed rule set in the current transaction, or fail without partial DDL."""
    from django.db import transaction

    if connection.vendor != "postgresql":
        raise ValueError("Rehearsal guards require PostgreSQL")
    strategy_v4 = (_migration_recorded(connection, STRATEGY_V4) if source_triggers is None
                   else _has_strategy_v4(source_triggers))
    cash_archive = (_migration_recorded(connection, CASH_ARCHIVE_MIGRATION) if source_triggers is None
                    else _has_cash_archive_guard(source_triggers))
    reserve9 = (_migration_recorded(connection, RESERVE_HORIZON) if source_triggers is None else
                _has_reserve_guard(source_triggers))
    # Fresh rehearsals install from the frozen source before copying migration history.
    if source_triggers is None:
        asset_removal = _asset_removal_migrated(connection)
        cash_account_settlement = _migration_recorded(connection, CASH_ACCOUNT_SETTLEMENT_MIGRATION)
        bond_bank = _migration_recorded(connection, BOND_BANK_GUARD_MIGRATION)
    else:
        name = 'accounts_cash_revision_guard'
        asset_removal = any(trigger == name and _normal_source(sql) == asset_removal_source()[name]
                            for _, trigger, sql in source_triggers)
        name = 'accounts_cashflow_exact'
        cash_account_settlement = any(trigger == name and _normal_source(sql) == cash_account_settlement_source()[name]
                                      for _, trigger, sql in source_triggers)
        name = 'market_bond_quote_snapshot_guard'
        bond_bank = any(trigger == name and _normal_source(sql) == bond_bank_source()[name]
                        for _, trigger, sql in source_triggers)
    _source_guards(source_triggers, asset_removal=asset_removal, cash_account_settlement=cash_account_settlement,
                   bond_bank=bond_bank, strategy_v4=strategy_v4, cash_archive=cash_archive, reserve9=reserve9)
    guards = _compiled_guards(asset_removal, cash_account_settlement, bond_bank, strategy_v4, cash_archive, reserve9)
    with transaction.atomic(using=connection.alias):
        _install_guards(connection, guards, _functions(guards), GUARD_DEPENDENCIES)
        return verify_postgresql_guards(connection, asset_removal=asset_removal,
            cash_account_settlement=cash_account_settlement, bond_bank=bond_bank, strategy_v4=strategy_v4, cash_archive=cash_archive, reserve9=reserve9)


def _install_guards(connection, guards, functions, dependencies, new_tables=None):
    with connection.cursor() as cursor:
        for function in functions:
            cursor.execute(f"CREATE FUNCTION public.{function.name}({function.arguments}) "
                           f"RETURNS {function.result} LANGUAGE {function.language} {function.volatility} "
                           "SET search_path TO pg_catalog, public, pg_temp SET TimeZone TO 'UTC' SET DateStyle TO 'ISO, YMD' "
                           f"AS $pam_guard${function.body}$pam_guard$")
        for guard in guards:
            _validate_predicates(cursor, guard)
            event = guard.event + (f' OF "{guard.column}"' if guard.column else "")
            cursor.execute(f'CREATE TRIGGER "{guard.trigger_name}" {guard.timing} {event} ON public."{guard.table}" '
                           f"FOR EACH ROW EXECUTE FUNCTION public.{guard.function}()")
        guarded_tables = {guard.table for guard in guards} if new_tables is None else new_tables
        for table in sorted(guarded_tables | dependencies):
            cursor.execute(f'CREATE TRIGGER pam_guard_serialize_writes BEFORE INSERT OR UPDATE OR DELETE ON public."{table}" '
                           f"FOR EACH STATEMENT EXECUTE FUNCTION public.{LOCK_FUNCTION.name}()")
        for table in sorted(guarded_tables):
            cursor.execute(f'CREATE TRIGGER pam_guard_reject_truncate BEFORE TRUNCATE ON public."{table}" '
                           f"FOR EACH STATEMENT EXECUTE FUNCTION public.{TRUNCATE_FUNCTION.name}()")


def install_dated_fund_guards(connection):
    """Install only the additive rules. All original trigger/function identities stay valid."""
    table = 'accounts_datedfundcheck'
    guards = _compiled_guards()
    selected = [guard for guard in guards if guard.table == table or guard.name in DATED_OUTCOME_GUARDS]
    existing = {function.name for function in _functions([guard for guard in guards if guard not in selected])}
    functions = [function for function in _functions(selected) if function.name not in existing]
    _install_guards(connection, selected, functions, set(), new_tables={table})
    verify_postgresql_guards(connection, financial_correction=False)


def switch_financial_date_guard(connection, *, forward):
    verify_postgresql_guards(connection, financial_correction=not forward)
    guard = (next(g for g in _compiled_guards() if g.name == 'accounts_financial_state_chain')
             if forward else _legacy_financial_guard())
    with connection.cursor() as cursor:
        _validate_predicates(cursor, guard)
        cursor.execute(f"CREATE OR REPLACE FUNCTION public.{guard.function}() RETURNS trigger LANGUAGE plpgsql VOLATILE "
                       "SET search_path TO pg_catalog, public, pg_temp SET TimeZone TO 'UTC' SET DateStyle TO 'ISO, YMD' "
                       f"AS $pam_guard${guard.body}$pam_guard$")
    verify_postgresql_guards(connection, financial_correction=forward)


def switch_asset_removal_guards(connection):
    verify_postgresql_guards(connection, asset_removal=False)
    names = asset_removal_source()
    with connection.cursor() as cursor:
        for guard in _compiled_guards(True):
            if guard.name not in names:
                continue
            _validate_predicates(cursor, guard)
            cursor.execute(f"CREATE OR REPLACE FUNCTION public.{guard.function}() RETURNS trigger LANGUAGE plpgsql VOLATILE "
                           "SET search_path TO pg_catalog, public, pg_temp SET TimeZone TO 'UTC' SET DateStyle TO 'ISO, YMD' "
                           f"AS $pam_guard${guard.body}$pam_guard$")
    verify_postgresql_guards(connection, asset_removal=True)


def switch_cash_account_settlement_guards(connection, *, forward):
    verify_postgresql_guards(connection, asset_removal=True, cash_account_settlement=not forward)
    names = cash_account_settlement_source()
    with connection.cursor() as cursor:
        for guard in _compiled_guards(True, forward):
            if guard.name not in names:
                continue
            _validate_predicates(cursor, guard)
            cursor.execute(f"CREATE OR REPLACE FUNCTION public.{guard.function}() RETURNS trigger LANGUAGE plpgsql VOLATILE "
                           "SET search_path TO pg_catalog, public, pg_temp SET TimeZone TO 'UTC' SET DateStyle TO 'ISO, YMD' "
                           f"AS $pam_guard${guard.body}$pam_guard$")
    verify_postgresql_guards(connection, asset_removal=True, cash_account_settlement=forward)


def _replace_guard_functions(connection, guards, names):
    with connection.cursor() as cursor:
        for guard in guards:
            if guard.name not in names:
                continue
            _validate_predicates(cursor, guard)
            cursor.execute(f"CREATE OR REPLACE FUNCTION public.{guard.function}() RETURNS trigger LANGUAGE plpgsql VOLATILE "
                           "SET search_path TO pg_catalog, public, pg_temp SET TimeZone TO 'UTC' SET DateStyle TO 'ISO, YMD' "
                           f"AS $pam_guard${guard.body}$pam_guard$")


def switch_cash_archive_guard(connection, *, forward):
    verify_postgresql_guards(connection, cash_archive=not forward)
    guards = _compiled_guards(asset_removal=True, cash_archive=forward)
    _replace_guard_functions(connection, guards, {CASH_ARCHIVE_GUARD})
    verify_postgresql_guards(connection, cash_archive=forward)


def switch_strategy_guards(connection):
    verify_postgresql_guards(connection, strategy_v4=False)
    _replace_guard_functions(connection, _compiled_guards(strategy_v4=True), strategy_v4_source())
    verify_postgresql_guards(connection, strategy_v4=True)


def switch_bond_bank_guards(connection):
    verify_postgresql_guards(connection, bond_bank=False)
    asset_removal = _asset_removal_migrated(connection)
    settlements = _migration_recorded(connection, CASH_ACCOUNT_SETTLEMENT_MIGRATION)
    guards = _compiled_guards(asset_removal, settlements, True)
    with connection.cursor() as cursor:
        for guard in guards:
            if guard.name not in BOND_BANK_GUARDS:
                continue
            _validate_predicates(cursor, guard)
            cursor.execute(f"CREATE OR REPLACE FUNCTION public.{guard.function}() RETURNS trigger LANGUAGE plpgsql VOLATILE "
                           "SET search_path TO pg_catalog, public, pg_temp SET TimeZone TO 'UTC' SET DateStyle TO 'ISO, YMD' "
                           f"AS $pam_guard${guard.body}$pam_guard$")
    additions = {name for _, name, _ in _bond_bank_additions()}
    added = [guard for guard in guards if guard.name in additions]
    known = {guard.function for guard in guards if guard.name not in additions}
    functions = [function for function in _functions(added)
                 if function.name in {guard.function for guard in added} - known]
    _install_guards(connection, added, functions, set(), new_tables={_NOTICE_OVERRIDE_TABLE})
    verify_postgresql_guards(connection, bond_bank=True)


def verify_postgresql_guards(connection, source_triggers=None, *, financial_correction=True, asset_removal=None,
                             cash_account_settlement=None, bond_bank=None, strategy_v4=None, cash_archive=None, reserve9=None):
    """Verify exact trigger activation, functions and helper definitions through PostgreSQL catalogs."""
    if connection.vendor != "postgresql":
        raise ValueError("Rehearsal guards require PostgreSQL")
    asset_removal = _asset_removal_migrated(connection) if asset_removal is None else asset_removal
    if cash_archive is None:
        cash_archive = _migration_recorded(connection, CASH_ARCHIVE_MIGRATION)
    if strategy_v4 is None:
        strategy_v4 = _migration_recorded(connection, STRATEGY_V4)
    if reserve9 is None:
        reserve9 = _migration_recorded(connection, RESERVE_HORIZON)
    if cash_account_settlement is None:
        cash_account_settlement = _migration_recorded(connection, CASH_ACCOUNT_SETTLEMENT_MIGRATION)
    if bond_bank is None:
        bond_bank = _migration_recorded(connection, BOND_BANK_GUARD_MIGRATION)
    _source_guards(source_triggers, asset_removal=asset_removal, cash_account_settlement=cash_account_settlement,
                   bond_bank=bond_bank, strategy_v4=strategy_v4, cash_archive=cash_archive, reserve9=reserve9)
    guards = _compiled_guards(asset_removal, cash_account_settlement, bond_bank, strategy_v4, cash_archive, reserve9)
    if not financial_correction:
        guards = tuple(_legacy_financial_guard() if g.name == "accounts_financial_state_chain" else g for g in guards)
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT c.relname, t.tgname, t.tgtype, coalesce(a.attname, ''), p.proname,
                   t.tgenabled, t.tgqual IS NULL, t.tgnargs, p.pronargs, pn.nspname,
                   cardinality(t.tgattr::smallint[]), t.tgconstraint
            FROM pg_catalog.pg_trigger t
            JOIN pg_catalog.pg_class c ON c.oid = t.tgrelid
            JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
            JOIN pg_catalog.pg_proc p ON p.oid = t.tgfoid
            JOIN pg_catalog.pg_namespace pn ON pn.oid = p.pronamespace
            LEFT JOIN pg_catalog.pg_attribute a ON a.attrelid = c.oid AND a.attnum = t.tgattr[0]
            WHERE n.nspname = 'public' AND NOT t.tgisinternal
        """)
        found = cursor.fetchall()
        actual = {(table, name): (kind, column, function)
                  for table, name, kind, column, function, *flags in found
                  if flags == ["O", True, 0, 0, "public", int(bool(column)), 0]}
        if len(actual) != len(found) or actual != _trigger_inventory(guards):
            raise ValueError("Rehearsal PostgreSQL trigger activation or inventory differs")
        cursor.execute("""
            SELECT p.proname, pg_catalog.pg_get_function_identity_arguments(p.oid),
                   pg_catalog.pg_get_function_result(p.oid), p.prosrc, l.lanname, p.provolatile,
                   p.prosecdef, p.proisstrict, p.proconfig, p.prokind, p.proparallel, p.proleakproof
            FROM pg_catalog.pg_proc p
            JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
            JOIN pg_catalog.pg_language l ON l.oid = p.prolang
            WHERE n.nspname = 'public' AND left(p.proname, 10) = 'pam_guard_'
        """)
        found_functions = cursor.fetchall()
        actual_functions = {
            (name, arguments, result, body, language, volatility)
            for name, arguments, result, body, language, volatility, security, strict, config, kind, parallel, leakproof
            in found_functions
            if not security and not strict and not leakproof and kind == "f" and parallel == "u"
            and config == ["search_path=pg_catalog, public, pg_temp", "TimeZone=UTC", "DateStyle=ISO, YMD"]
        }
        volatility_code = {"VOLATILE": "v", "IMMUTABLE": "i", "STABLE": "s"}
        expected_functions = {(function.name, function.arguments.replace("timestamptz", "timestamp with time zone"),
                               function.result.replace("timestamptz", "timestamp with time zone"), function.body,
                               function.language, volatility_code[function.volatility])
                              for function in _functions(guards)}
        # Older backups may still carry the exact previous implementation.
        # Accept only that sealed body, with the same function attributes.
        legacy = _legacy_bond_quote_guard()
        legacy_functions = {(name, arguments, result, legacy.body if name == legacy.function else body,
                             language, volatility)
                            for name, arguments, result, body, language, volatility in expected_functions}
        if len(actual_functions) != len(found_functions) or actual_functions not in (expected_functions, legacy_functions):
            raise ValueError("Rehearsal PostgreSQL guard function differs")
    return len(guards)
