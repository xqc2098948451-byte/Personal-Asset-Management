"""Fail-closed restoration into a fresh private directory only."""

from contextlib import closing
from datetime import date, datetime, timedelta, timezone as datetime_timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
from types import SimpleNamespace
from uuid import UUID

from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.utils import timezone

from pam.market.evidence import BodyStore

from .models import RestoreTestRecord
from .package import BackupInvalid, _hash, _safe_root, _write


class RestoreInvalid(RuntimeError):
    pass


_BODY_FILE = re.compile(r"bodies/([0-9a-f]{2})/([0-9a-f]{64})\Z")
_TARGET = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")


def _regular(path):
    BodyStore._check_components(path)
    try:
        info = path.lstat()
    except (FileNotFoundError, PermissionError) as exc:
        raise RestoreInvalid("Package file is missing or inaccessible.") from exc
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise RestoreInvalid("Package contains an unsafe file identity.")


def _manifest(record, package):
    manifest_path = package / "manifest.json"
    _regular(manifest_path)
    if manifest_path.stat().st_size > 8 * 1024 * 1024:
        raise RestoreInvalid("Package manifest is too large.")
    raw = manifest_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != record.manifest_sha256:
        raise RestoreInvalid("Package manifest hash differs from durable record.")
    try:
        payload = json.loads(raw)
    except (UnicodeError, ValueError) as exc:
        raise RestoreInvalid("Package manifest is invalid.") from exc
    if (type(payload) is not dict or payload.get("format") != "pam-local-backup-v1"
            or payload.get("copy_scope") != "LOCAL_ONLY"
            or payload.get("independent_copy") != "NOT_DELIVERED"
            or payload.get("backup_id") != str(record.pk)
            or type(payload.get("files")) is not dict or type(payload.get("bodies")) is not dict
            or type(payload.get("row_counts")) is not dict or type(payload.get("migrations")) is not list):
        raise RestoreInvalid("Unsupported package manifest.")
    expected_paths = {"manifest.json"}
    for relative, digest in payload["files"].items():
        match = _BODY_FILE.fullmatch(relative)
        if relative != "database.sqlite3" and not (match and match[1] == match[2][:2]):
            raise RestoreInvalid("Package file path is invalid.")
        if re.fullmatch(r"[0-9a-f]{64}", digest or "") is None:
            raise RestoreInvalid("Package file hash is invalid.")
        path = package / relative
        _regular(path)
        if _hash(path) != digest:
            raise RestoreInvalid("Package file hash mismatch.")
        expected_paths.add(relative)
    if "database.sqlite3" not in expected_paths:
        raise RestoreInvalid("Package database is missing.")
    actual_paths = set()
    expected_directories = {"bodies"} | {str(Path(name).parent).replace("\\", "/")
        for name in expected_paths if name.startswith("bodies/")}
    for path in package.rglob("*"):
        BodyStore._check_components(path)
        relative = str(path.relative_to(package)).replace("\\", "/")
        if path.is_dir():
            if relative not in expected_directories:
                raise RestoreInvalid("Package has an unexpected directory.")
        elif path.is_file():
            actual_paths.add(relative)
        else:
            raise RestoreInvalid("Package has an unsafe entry.")
    if actual_paths != expected_paths:
        raise RestoreInvalid("Package files differ from manifest.")
    return payload


def _verify_database(database, manifest):
    with closing(sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True)) as snapshot:
        if snapshot.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise RestoreInvalid("SQLite integrity check failed.")
        if snapshot.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise RestoreInvalid("SQLite foreign key check failed.")
        migrations = [list(row) for row in snapshot.execute(
            "SELECT app,name FROM django_migrations ORDER BY app,name")]
        physical_schema = list(snapshot.execute("SELECT type,name,tbl_name,sql FROM sqlite_master "
            "WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"))
        with closing(sqlite3.connect(f"file:{Path(connection.settings_dict['NAME']).as_posix()}?mode=ro", uri=True)) as current:
            supported = [list(row) for row in current.execute(
                "SELECT app,name FROM django_migrations ORDER BY app,name")]
            supported_schema = list(current.execute("SELECT type,name,tbl_name,sql FROM sqlite_master "
                "WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"))
        disk = sorted([list(key) for key in MigrationLoader(None).disk_migrations])
        if migrations != manifest["migrations"] or migrations != supported or migrations != disk:
            raise RestoreInvalid("Backup schema migrations are incompatible.")
        if physical_schema != supported_schema:
            raise RestoreInvalid("Backup physical schema differs from the supported database.")
        schema = snapshot.execute("SELECT schema_version FROM core_systemstate LIMIT 1").fetchone()
        if (schema[0] if schema else None) != manifest.get("schema_version"):
            raise RestoreInvalid("Application schema version differs.")
        tables = [row[0] for row in snapshot.execute("SELECT name FROM sqlite_master "
            "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        counts = {table: snapshot.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            for table in tables if re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", table)}
        if counts != manifest["row_counts"]:
            raise RestoreInvalid("Backup row counts differ.")
        bodies = {row[0]: (row[1], row[2]) for row in snapshot.execute(
            "SELECT content_hash,size,availability FROM market_rawbody")}
        if set(bodies) != set(manifest["bodies"]):
            raise RestoreInvalid("Body metadata set differs.")
        listed_bodies = {match[2] for relative in manifest["files"]
            if (match := _BODY_FILE.fullmatch(relative))}
        present_bodies = {identity for identity, (_, availability) in bodies.items()
            if availability == "PRESENT"}
        if listed_bodies != present_bodies:
            raise RestoreInvalid("Package body files differ from PRESENT metadata.")
        required = {row[0] for row in snapshot.execute("SELECT DISTINCT body_id FROM market_bodyreference")}
        pinned = {row[0] for row in snapshot.execute("SELECT DISTINCT target_identity FROM market_retentionpin "
            "WHERE target_kind='body' AND \"group\" NOT IN (SELECT \"group\" FROM market_pinrelease)")}
        for identity, (size, availability) in bodies.items():
            expected = dict(availability=availability, size=size, required=identity in required,
                pinned=identity in pinned)
            if manifest["bodies"].get(identity) != expected:
                raise RestoreInvalid("Body lifecycle and protection metadata differ.")
            relative = f"bodies/{identity[:2]}/{identity}"
            if availability == "PRESENT" and manifest["files"].get(relative) != identity:
                raise RestoreInvalid("PRESENT evidence is missing.")
            if availability == "PRESENT" and (database.parent / relative).stat().st_size != size:
                raise RestoreInvalid("PRESENT evidence size differs from metadata.")
            if availability == "PRUNED" and (relative in manifest["files"] or identity in required | pinned):
                raise RestoreInvalid("PRUNED evidence conflicts with required protection.")
            if availability not in {"PRESENT", "PRUNED"}:
                raise RestoreInvalid("Unreconciled body lifecycle in package.")
        if not (required | pinned).issubset(bodies):
            raise RestoreInvalid("Required body metadata is missing.")
        from pam.calculation.models import json_text
        for table, data_col, hash_col in (
                ("history_monthlysnapshot", "payload", "payload_hash"),
                ("history_monthlysnapshot", "input_manifest", "manifest_hash"),
                ("history_historicalreport", "payload", "payload_hash"),
                ("history_historicalreport", "input_manifest", "manifest_hash"),
                ("history_historycorrectionrun", "input_manifest", "input_hash"),
                ("history_historycorrectionrun", "output_manifest", "output_hash"),
                ("history_snapshotamendment", "corrected_payload", "corrected_payload_hash"),
                ("history_snapshotamendment", "correction_manifest", "manifest_hash"),
                ("history_reportamendment", "corrected_payload", "corrected_payload_hash"),
                ("history_reportamendment", "correction_manifest", "manifest_hash")):
            for value, digest in snapshot.execute(f'SELECT "{data_col}","{hash_col}" FROM "{table}"'):
                try:
                    if (hashlib.sha256(value.encode("utf-8")).hexdigest() != digest or
                            json_text(json.loads(value)) != value):
                        raise RestoreInvalid("Historical artifact hash or canonical form differs.")
                except (TypeError, ValueError, UnicodeError) as exc:
                    raise RestoreInvalid("Historical artifact JSON is invalid.") from exc
        try:
            _verify_strategy_configurations(snapshot)
            _verify_history_links(snapshot)
        except (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError) as exc:
            raise RestoreInvalid("Historical artifact structure is invalid.") from exc
        return {"row_counts": counts, "body_count": len(bodies), "history_verified": True,
            "scheduler_disabled": True, "collectors_disabled": True}


def _verify_strategy_configurations(snapshot):
    """Rebuild each immutable strategy from its persisted parameters and goal."""
    from pam.core.values import DecimalValue, ValueUnit
    from pam.strategy.models import GoalDefinition
    from pam.strategy.schema import (PARAMETER_REGISTRY, canonical_json, content_hash,
        normalize_candidate, normalize_parameter)

    snapshot.row_factory = sqlite3.Row
    for version in snapshot.execute('SELECT * FROM strategy_strategyversion'):
        parameters = {}
        for row in snapshot.execute('SELECT * FROM strategy_strategyparameter WHERE strategy_version_id=?',
                (version['id'],)):
            key = row['key']
            if key in parameters:
                raise RestoreInvalid('Strategy parameter is duplicated.')
            value = json.loads(row['canonical_value'])
            entry = normalize_parameter(key, dict(type=row['value_type'], unit=row['unit'], value=value))
            spec = PARAMETER_REGISTRY[key]
            scaled = None
            if spec.type == 'decimal' and value is not None:
                unit = ValueUnit.currency('CNY', minor_unit_scale=2) if spec.unit == 'currency' else ValueUnit(
                    spec.unit, spec.scale)
                scaled = DecimalValue(entry['value'], unit).to_scaled().integer
            if row['canonical_value'] != canonical_json(entry['value']) or row['scaled_value'] != scaled:
                raise RestoreInvalid('Strategy parameter representation differs.')
            parameters[key] = entry
        goals = list(snapshot.execute('SELECT * FROM strategy_goaldefinition WHERE strategy_version_id=?',
            (version['id'],)))
        if len(goals) != 1:
            raise RestoreInvalid('Strategy goal is missing or duplicated.')
        goal = goals[0]
        fields = {key: goal[key] for key in goal.keys()}
        fields['enabled'] = bool(fields['enabled'])
        for key in ('age_reference_date', 'target_date'):
            if fields[key] is not None:
                fields[key] = date.fromisoformat(fields[key])
        configuration = normalize_candidate(dict(schema_version=version['schema_version'],
            parameters=parameters, goal=GoalDefinition.configuration(SimpleNamespace(**fields))))
        if content_hash(configuration) != version['content_hash']:
            raise RestoreInvalid('Strategy configuration hash differs.')


def _sqlite_revision_data(model, row):
    """Use the same scalar representation as calculation.inputs.row_data."""
    from django.db import models

    data = {}
    for field in model._meta.concrete_fields:
        if field.name in ('created_at', 'fetched_at', 'checked_at', 'confirmed_at'):
            continue
        if field.name == 'purchase_lots' and (field.column not in row.keys() or row[field.column] is None):
            continue  # Match immutable pre-lots capture shapes, including old schemas.
        value = row[field.column]
        target = field.target_field if isinstance(field, models.ForeignKey) else field
        if value is not None and isinstance(target, models.UUIDField):
            value = str(UUID(value))
        elif value is not None and isinstance(target, models.DateTimeField):
            value = datetime.fromisoformat(value).replace(tzinfo=datetime_timezone.utc).isoformat()
        elif value is not None and isinstance(target, models.DateField):
            value = date.fromisoformat(value).isoformat()
        elif value is not None and isinstance(target, models.BooleanField):
            value = bool(value)
        elif value is not None and isinstance(target, models.JSONField):
            value = json.loads(value)
        data[field.attname] = value
    return data


def _verify_fact_revision(snapshot, revision, confirmation, *, entity_type, identity_field, owner_id):
    """Check the accepted revision invariants used by correction fact selection."""
    from pam.accounts.bonds import UNIT_FACTOR
    from pam.accounts.funds import conflict_status
    from pam.core.references import SourceRef, EvidenceRef, require_uuid
    from pam.core.values import BusinessDate

    def utc(value):
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is not None and parsed.utcoffset() != timedelta(0):
            raise RestoreInvalid('Historical correction revision time is not UTC.')
        return parsed.replace(tzinfo=datetime_timezone.utc)

    entity_table = {'cash_position': 'accounts_cashposition', 'holding': 'accounts_holding',
        'bond_holding': 'accounts_bondholding', 'dca_plan': 'accounts_dcaplan'}[entity_type]
    entity = snapshot.execute(f'SELECT * FROM "{entity_table}" WHERE id=?',
        (revision[identity_field],)).fetchone()
    if entity_type == 'dca_plan' and entity is not None and 'owner_id' not in entity.keys():
        owner = snapshot.execute('SELECT owner_id,module FROM accounts_holding WHERE id=?',
            (entity['holding_id'],)).fetchone()
    else:
        owner = entity
    previous = None
    if revision['previous_revision_id'] is not None:
        previous = snapshot.execute(f'SELECT * FROM "{entity_table}revision" WHERE revision_id=?',
            (revision['previous_revision_id'],)).fetchone()
    if (entity is None or owner is None or owner['owner_id'] != owner_id or
            revision['logical_entity_type'] != entity_type or
            revision['logical_entity_id'] != revision[identity_field] or
            revision['as_of_date'] != confirmation['as_of_date'] or
            revision['revision_id'] == revision['previous_revision_id'] or
            (revision['previous_revision_id'] is not None and (
                previous is None or previous['logical_entity_type'] != entity_type or
                previous['logical_entity_id'] != revision['logical_entity_id']))):
        raise RestoreInvalid('Historical correction revision contract differs.')
    require_uuid(UUID(revision['revision_id']))
    require_uuid(UUID(revision['logical_entity_id']))
    BusinessDate(date.fromisoformat(revision['as_of_date']), revision['calendar_id'],
        revision['source_timezone'])
    utc(revision['created_at'])
    for key, cls in (('source_reference', SourceRef), ('evidence_reference', EvidenceRef)):
        raw = revision[key]
        if raw is not None:
            ref = cls.from_dict(json.loads(raw))
            if json.dumps(ref.to_dict(), sort_keys=True, separators=(',', ':')) != raw:
                raise RestoreInvalid('Historical correction revision reference differs.')
    if entity_type == 'cash_position':
        previous_confirmation = snapshot.execute('SELECT published_generation FROM '
            'accounts_accountconfirmation WHERE id=?', (previous['confirmation_id'],)).fetchone() if previous else None
        purpose = 'HOLDING_ARCHIVE_V1' if revision['operation'] == 'ARCHIVE' else 'MANUAL_CONFIRMATION_V1'
        if (confirmation['module'] != 'cash' or confirmation['purpose'] != purpose or
                utc(revision['created_at']) != utc(confirmation['confirmed_at']) or
                revision['source_timezone'] != 'Asia/Shanghai' or revision['calendar_id'] is not None or
                revision['source_reference'] is not None or revision['evidence_reference'] is not None or
                ((revision['cash_kind'] if 'cash_kind' in revision.keys() else entity['cash_kind']) != 'PENDING_ALLOCATION' and (
                    revision['intended_asset_class'] is not None or
                    revision['intended_equity_bucket'] is not None)) or
                ('planned_use' in revision.keys() and revision['planned_use'] is not None and
                    len(revision['planned_use']) > 160) or
                (previous is not None and (previous_confirmation is None or
                    previous_confirmation['published_generation'] >= confirmation['published_generation']))):
            raise RestoreInvalid('Historical correction cash revision differs.')
    elif entity_type == 'holding':
        pending = {'kind': revision['pending_kind']}
        if revision['pending_kind'] != 'NONE':
            pending.update(included_in_total_cost=revision['included_in_total_cost'],
                included_in_cash=revision['included_in_cash'], attribution=revision['attribution'])
        if (confirmation['module'] != owner['module'] or
                revision['conflict_status'] != conflict_status(pending)):
            raise RestoreInvalid('Historical correction holding revision differs.')
    elif entity_type == 'bond_holding':
        if confirmation['module'] != 'bond':
            raise RestoreInvalid('Historical correction bond revision differs.')
        if revision['quantity_basis'] == 'UNITS_CONVERSION':
            source = snapshot.execute('SELECT * FROM accounts_accountconfirmation WHERE id=?',
                (revision['unit_source_confirmation_id'],)).fetchone()
            if (revision['original_units_scaled'] is None or revision['face_value_per_unit_minor'] is None or
                    revision['original_units_scaled'] * revision['face_value_per_unit_minor'] !=
                        revision['face_amount_minor'] * UNIT_FACTOR or source is None or
                    source['module'] != 'bond' or source['owner_id'] != owner_id or
                    source['published_generation'] > confirmation['published_generation']):
                raise RestoreInvalid('Historical correction bond quantity differs.')
    elif confirmation['module'] != owner['module']:
        raise RestoreInvalid('Historical correction DCA revision differs.')


def _verify_account_fact_evidence(snapshot, original, base_payload, evidence, digest):
    from pam.history.amendments import _FACT_FIELDS, _FACT_MODELS

    specs = evidence.get('specs')
    if (evidence.get('kind') != 'ACCOUNT_FACTS' or type(specs) is not list or
            not 1 <= len(specs) <= 32):
        raise RestoreInvalid('Historical correction evidence differs.')
    patches = []
    for spec in specs:
        if type(spec) is not dict or set(spec) != {'entity_type', 'revision_id', 'field'}:
            raise RestoreInvalid('Historical correction fact specification differs.')
        entity_type, field_name = spec['entity_type'], spec['field']
        if entity_type not in _FACT_MODELS or field_name not in _FACT_FIELDS:
            raise RestoreInvalid('Historical correction fact type differs.')
        if str(UUID(spec['revision_id'])) != spec['revision_id']:
            raise RestoreInvalid('Historical correction revision identity differs.')
        model, identity_field = _FACT_MODELS[entity_type]
        revision = snapshot.execute(f'SELECT * FROM "{model._meta.db_table}" WHERE revision_id=?',
            (UUID(spec['revision_id']).hex,)).fetchone()
        if revision is None:
            raise RestoreInvalid('Historical correction revision is missing.')
        confirmation = snapshot.execute('SELECT * FROM accounts_accountconfirmation WHERE id=?',
            (revision['confirmation_id'],)).fetchone()
        if confirmation is None or confirmation['owner_id'] != original['owner_id']:
            raise RestoreInvalid('Historical correction confirmation differs.')
        _verify_fact_revision(snapshot, revision, confirmation, entity_type=entity_type,
            identity_field=identity_field, owner_id=original['owner_id'])
        data = _sqlite_revision_data(model, revision)
        if (data['as_of_date'] > original['period_end'] or
                confirmation['as_of_date'] > original['period_end'] or
                data.get('operation') == 'ARCHIVE' or type(data.get(field_name)) is not int):
            raise RestoreInvalid('Historical correction fact is outside its frozen period.')
        matches = [(index, account) for index, account in enumerate(base_payload['accounts']) if
            account['reference']['entity_type'] == model.reference_type and
            account['data'].get(identity_field) == data[identity_field]]
        if len(matches) != 1:
            raise RestoreInvalid('Historical correction account identity differs.')
        index, account = matches[0]
        audit_fields = {'revision_id', 'previous_revision_id', 'confirmation_id', 'operation',
            'source_reference', 'evidence_reference'}
        context_fields = (set(account['data']) | set(data)) - _FACT_FIELDS - audit_fields
        if any(account['data'].get(key) != data.get(key) for key in context_fields):
            raise RestoreInvalid('Historical correction account context differs.')
        patches.append(dict(path=['accounts', index, 'data', field_name], value=data[field_name],
            original_hash=digest(account['data'][field_name]), provenance=dict(
                reference=dict(entity_type=model.reference_type, id=spec['revision_id'], version=None),
                revision_hash=digest(data), confirmation_id=str(UUID(revision['confirmation_id'])),
                confirmation_hash=confirmation['content_hash'], source_kind=confirmation['source_kind'],
                source_version=confirmation['schema_version'], source_reference=data.get('source_reference'),
                evidence_reference=data.get('evidence_reference'), business_date=data['as_of_date'],
                semantic_identity=entity_type + ':' + field_name,
                unit='CNY_MINOR' if field_name.endswith('_minor') else 'SCALED_UNITS',
                basis='ACCEPTED_HISTORICAL_ACCOUNT_FACT')))
    expected = dict(kind='ACCOUNT_FACTS', specs=specs, patches=patches,
        affected_calculations='FROZEN_ORIGINAL_RESULTS_NOT_RECOMPUTED')
    if evidence != expected:
        raise RestoreInvalid('Historical correction evidence differs from accepted facts.')


def _verify_frozen_report_evidence(snapshot, original, base_payload, evidence, original_snapshots,
        snapshot_amendments):
    from pam.history.amendments import _report_source
    from pam.history.reports import compose_report

    if (evidence.get('kind') != 'FROZEN_MONTHLY_VIEWS' or
            type(evidence.get('include_new_snapshots')) is not bool or
            type(evidence.get('requested_amendments')) is not list or
            type(evidence.get('sources')) is not list):
        raise RestoreInvalid('Historical report correction evidence differs.')
    requested = evidence['requested_amendments']
    if len(requested) > 12 or len(set(requested)) != len(requested):
        raise RestoreInvalid('Historical report correction requests differ.')
    contents = {}
    selected = set()
    for source in evidence['sources']:
        identity = UUID(source['snapshot_id']).hex
        snapshot_row = snapshot.execute('SELECT owner_id,period FROM history_monthlysnapshot WHERE id=?',
            (identity,)).fetchone()
        summary = original_snapshots.get(identity)
        if (snapshot_row is None or snapshot_row['owner_id'] != original['owner_id'] or
                summary is None or snapshot_row['period'] in contents):
            raise RestoreInvalid('Historical report correction source differs.')
        amendment_id = source['amendment_id']
        if amendment_id is not None:
            amendment = snapshot_amendments.get(UUID(amendment_id).hex)
            if amendment is None or amendment['original_snapshot_id'] != identity:
                raise RestoreInvalid('Historical report correction amendment differs.')
            corrected = json.loads(amendment['corrected_payload'])
            summary = summary | dict(snapshot_coverage_status=corrected['coverage_status'],
                strategy=corrected['strategy'], frozen_payload=corrected,
                snapshot_amendment_id=amendment_id, snapshot_amendment_hash=amendment['manifest_hash'])
        if source != _report_source(summary):
            raise RestoreInvalid('Historical report correction source view differs.')
        period = snapshot_row['period']
        old = base_payload['periods'].get(period)
        if old is None:
            if not evidence['include_new_snapshots'] or amendment_id is not None:
                raise RestoreInvalid('Historical report correction added an undeclared source.')
        elif old != summary and amendment_id not in requested:
            raise RestoreInvalid('Historical report correction changed an undeclared source.')
        contents[period] = summary
        if amendment_id in requested:
            selected.add(amendment_id)
    if (set(base_payload['periods']) - set(contents) or selected != set(requested) or
            list(contents) != sorted(contents)):
        raise RestoreInvalid('Historical report correction source set differs.')
    payload, _ = compose_report(original['report_kind'], original['report_start_period'],
        original['report_end_period'], contents)
    original_payload = json.loads(original['payload'])
    return payload | {key: original_payload[key] for key in (
        'owner_id', 'report_version', 'created_at', 'selection_hash')}


def _verify_history_links(snapshot):
    """Check frozen inputs and correction links without claiming full market replay."""
    from pam.calculation.models import checked_manifest, json_text
    from pam.history.reports import compose_report, VERSIONS as REPORT_VERSIONS
    from pam.history.snapshots import period_bounds, MODULES, VERSIONS as SNAPSHOT_VERSIONS
    from pam.history.provenance import _business_dates

    def digest(value):
        return hashlib.sha256(json_text(value).encode("ascii")).hexdigest()

    def canonical_time(value):
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=datetime_timezone.utc)
        return parsed.isoformat()

    snapshot.row_factory = sqlite3.Row
    snapshot_contents = {}
    for table in ("history_monthlysnapshot", "history_historicalreport"):
        for row in snapshot.execute(f'SELECT * FROM "{table}"'):
            manifest = json.loads(row["input_manifest"])
            payload = json.loads(row["payload"])
            if (row["input_root"] != manifest.get("input_root") or
                    row["selection_hash"] != manifest.get("selection_hash") or
                    manifest.get("payload_hash") != row["payload_hash"]):
                raise RestoreInvalid("Historical input binding differs.")
            if table == "history_monthlysnapshot" and row["strategy_version_id"]:
                strategy = snapshot.execute("SELECT content_hash,created_by_id "
                    "FROM strategy_strategyversion WHERE id=?",
                    (row["strategy_version_id"],)).fetchone()
                if (strategy is None or strategy["content_hash"] != row["strategy_hash"] or
                        strategy["created_by_id"] not in (None, row["owner_id"])):
                    raise RestoreInvalid("Historical strategy binding differs.")
            if table == "history_monthlysnapshot":
                end, earliest = period_bounds(row["period"])
                captured = canonical_time(row["captured_at"])
                binding = dict(owner_id=row["owner_id"], period=row["period"],
                    snapshot_kind=row["snapshot_kind"], period_end=row["period_end"],
                    captured_at=captured, strategy=manifest.get("strategy"),
                    coverage_status=row["coverage_status"],
                    selection_hash=row["selection_hash"],
                    schema_version=row["schema_version"],
                    canonicalization_version=row["canonicalization_version"],
                    hash_algorithm_version=row["hash_algorithm_version"])
                if (row["period_end"] != end.isoformat() or
                        datetime.fromisoformat(captured) < earliest or
                        set(payload) != set(binding) | {"historical_valuation_run",
                            "confirmations", "accounts", "publication", "missing_reasons",
                            "data_status", "investment_risk_status"} or
                        set(manifest) != set(binding) | {"publication", "business_date_vector",
                            "windows", "coverage", "leaves", "input_root", "payload_hash"} or
                        any(payload.get(key) != value or manifest.get(key) != value
                            for key, value in binding.items()) or
                        any(manifest.get(key) != value for key, value in SNAPSHOT_VERSIONS.items()) or
                        payload.get("strategy") != manifest.get("strategy")):
                    raise RestoreInvalid("Historical snapshot payload binding differs.")
                strategy = manifest.get("strategy")
                if (strategy is None and row["strategy_version_id"] is not None) or (
                        strategy is not None and (row["strategy_version_id"] is None or
                            strategy.get("id") != str(UUID(row["strategy_version_id"])) or
                            strategy.get("content_hash") != row["strategy_hash"])):
                    raise RestoreInvalid("Historical snapshot strategy differs.")
                if strategy is not None:
                    cutoff = datetime.combine(end + timedelta(days=1), datetime.min.time(),
                        tzinfo=datetime_timezone(timedelta(hours=8)))
                    if any(datetime.fromisoformat(strategy[key]) >= cutoff for key in (
                            "created_at", "effective_at", "activated_at",
                            "activation_effective_at")):
                        raise RestoreInvalid("Historical snapshot strategy cutoff differs.")
                publication = manifest.get("publication")
                if publication is None:
                    if (row["valuation_run_id"] is not None or row["risk_assessment_id"] is not None or
                            payload.get("publication") is not None):
                        raise RestoreInvalid("Historical snapshot publication differs.")
                elif (row["valuation_run_id"] is None or row["risk_assessment_id"] is None or
                        publication.get("run_id") != str(UUID(row["valuation_run_id"])) or
                        publication.get("risk_assessment_id") != str(UUID(row["risk_assessment_id"])) or
                        not isinstance(payload.get("publication"), dict) or
                        any(payload["publication"].get(key) != value for key, value in publication.items())):
                    raise RestoreInvalid("Historical snapshot publication differs.")
                if row["valuation_run_id"] is not None:
                    published = snapshot.execute("SELECT r.owner_id,r.strategy_version_id,"
                        "r.valuation_date,a.run_id AS assessment_run_id "
                        "FROM calculation_valuationrun r LEFT JOIN calculation_riskassessment a "
                        "ON a.id=? WHERE r.id=?",
                        (row["risk_assessment_id"], row["valuation_run_id"])).fetchone()
                    if (published is None or published["owner_id"] != row["owner_id"] or
                            published["strategy_version_id"] != row["strategy_version_id"] or
                            published["valuation_date"] != row["period_end"] or
                            published["assessment_run_id"] != row["valuation_run_id"]):
                        raise RestoreInvalid("Historical snapshot cross-table binding differs.")
                leaves = []
                for item in snapshot.execute("SELECT * FROM history_monthlysnapshotitem "
                        "WHERE snapshot_id=? ORDER BY item_key", (row["id"],)):
                    summary = {key: json.loads(item[key]) if key in {
                        "frozen_value", "business_dates", "provenance", "metadata"} and item[key] is not None
                        else item[key] for key in ("item_key", "item_type", "status", "frozen_value", "unit",
                            "reason", "business_dates", "provenance", "metadata")}
                    if digest(summary) != item["leaf_digest"]:
                        raise RestoreInvalid("Historical snapshot leaf differs.")
                    leaves.append(summary | {"leaf_digest": item["leaf_digest"]})
                if (not leaves or leaves != manifest.get("leaves") or
                        digest([[leaf["item_key"], leaf["leaf_digest"]] for leaf in leaves]) != row["input_root"]):
                    raise RestoreInvalid("Historical snapshot input root differs.")
                by_key = {leaf["item_key"]: leaf for leaf in leaves}
                if (by_key.get("strategy", {}).get("frozen_value") != strategy or
                        manifest.get("coverage") != dict(status=row["coverage_status"],
                            reasons=payload.get("missing_reasons")) or
                        (row["coverage_status"] == "COMPLETE") !=
                            (not payload.get("missing_reasons"))):
                    raise RestoreInvalid("Historical snapshot coverage differs.")
                confirmations = {value["module"]: value for value in payload["confirmations"]}
                if (len(confirmations) != len(payload["confirmations"]) or
                        set(confirmations) - set(MODULES) or
                        {key for key in by_key if key.startswith("confirmation:")} !=
                            {"confirmation:" + module for module in MODULES} or
                        any(by_key["confirmation:" + module]["frozen_value"] !=
                            confirmations.get(module) for module in MODULES)):
                    raise RestoreInvalid("Historical snapshot confirmation differs.")
                if any(date.fromisoformat(value["as_of_date"]) > end or
                        datetime.fromisoformat(value["confirmed_at"]) >
                            datetime.fromisoformat(captured) for value in confirmations.values()):
                    raise RestoreInvalid("Historical snapshot confirmation cutoff differs.")
                accounts = {}
                for account in payload["accounts"]:
                    reference = account["reference"]
                    key = "account:" + reference["entity_type"] + ":" + reference["id"]
                    if key in accounts:
                        raise RestoreInvalid("Historical snapshot account is duplicated.")
                    accounts[key] = account
                if (set(accounts) != {key for key in by_key if key.startswith("account:")} or
                        any(by_key[key]["frozen_value"] != value for key, value in accounts.items())):
                    raise RestoreInvalid("Historical snapshot account differs.")
                publication_leaf = by_key.get("publication", {})
                if publication is None:
                    if (payload["historical_valuation_run"] != "UNAVAILABLE" or
                            payload["data_status"] != "MISSING" or
                            payload["investment_risk_status"] != "NOT_EVALUATED" or
                            publication_leaf.get("frozen_value") is not None or
                            manifest["business_date_vector"] != [] or manifest["windows"] != [] or
                            any(key.startswith(("metric:", "window:", "market:")) or key in {
                                "risk", "rebalance", "data_evaluation"} for key in by_key)):
                        raise RestoreInvalid("Historical snapshot unavailable publication differs.")
                else:
                    full = payload["publication"]
                    risk = full["risk_assessment"]
                    identity = {key: full[key] for key in (
                        "run_id", "risk_assessment_id", "context_hash", "input_hash", "compact_hash")}
                    metrics = {"metric:" + item["metric_key"]: item for item in full["metrics"]}
                    checked_manifest(risk["aggregate_manifest"], risk["aggregate_hash"])
                    if (payload["historical_valuation_run"] != "BOUND" or
                            publication_leaf.get("frozen_value") != identity or
                            risk["id"] != str(UUID(row["risk_assessment_id"])) or
                            payload["data_status"] != risk["data_status"] or
                            payload["investment_risk_status"] !=
                                risk["investment_risk_status"] or
                            risk["coverage"] != full["coverage"] or
                            by_key.get("risk", {}).get("frozen_value") != risk or
                            by_key.get("rebalance", {}).get("frozen_value") !=
                                full["rebalance_assessment"] or
                            by_key.get("data_evaluation", {}).get("frozen_value") !=
                                full["data_evaluation"] or
                            manifest["business_date_vector"] != full["valuation_date_vector"] or
                            set(metrics) != {key for key in by_key if key.startswith("metric:")} or
                            any((by_key[key]["frozen_value"], by_key[key]["unit"],
                                by_key[key]["status"], by_key[key]["reason"],
                                by_key[key]["metadata"]["input_hash"],
                                by_key[key]["business_dates"], by_key[key]["provenance"]) !=
                                (value["value"], value["unit"], value["state"],
                                    value["not_evaluated_reason"], value["input_hash"],
                                    [value["as_of_date"]] if value["as_of_date"] else [],
                                    value["provenance"])
                                for key, value in metrics.items()) or
                            {key for key in by_key if key.startswith("window:")} !=
                                {"window:" + str(index) for index in range(len(manifest["windows"]))} or
                            any(by_key["window:" + str(index)]["frozen_value"] != value
                                for index, value in enumerate(manifest["windows"]))):
                        raise RestoreInvalid("Historical snapshot publication content differs.")
                    if any(value["context_hash"] != full["context_hash"] or
                            value["calculator_version"] != full["calculator"]["version"] or
                            any(day > end for day in _business_dates(value["input_dates"]))
                            for value in metrics.values()):
                        raise RestoreInvalid("Historical snapshot metric binding differs.")
                market = [leaf["metadata"] for leaf in leaves
                    if leaf["item_type"] == "MARKET_EVIDENCE"]
                if (any(date.fromisoformat(value["business_date"]) > end for value in market) or
                        any(day > end for day in _business_dates(manifest["business_date_vector"]))):
                    raise RestoreInvalid("Historical snapshot market cutoff differs.")
                for index, window in enumerate(manifest["windows"]):
                    samples = [value for value in market if value["model"] == "observation" and
                        value["source_identity"]["id"] == window["source_id"] and
                        value["semantic_key"] == window["semantic_key"] and
                        window["start"] <= value["business_date"] <= window["end"]]
                    members = sorted((value["identity"], value["digest"]) for value in market
                        if value in samples or value["identity"] in window["boundary_ids"])
                    if (len(samples) != window["sample_count"] or
                            digest(members) != window["window_input_root"] or
                            date.fromisoformat(window["end"]) > end):
                        raise RestoreInvalid("Historical snapshot window root differs.")
                snapshot_contents[row["id"]] = dict(period=row["period"],
                    snapshot_id=str(UUID(row["id"])),
                    snapshot_manifest_hash=row["manifest_hash"],
                    snapshot_payload_hash=row["payload_hash"],
                    snapshot_input_root=row["input_root"],
                    snapshot_coverage_status=payload["coverage_status"],
                    strategy=payload["strategy"],
                    versions={key: manifest[key] for key in REPORT_VERSIONS},
                    publication_versions=manifest["publication"],
                    date_vector=manifest["business_date_vector"],
                    provenance=[leaf["metadata"] for leaf in leaves
                        if leaf["item_type"] == "MARKET_EVIDENCE"],
                    canonical_leaf_digests=[[leaf["item_key"], leaf["leaf_digest"]]
                        for leaf in leaves],
                    history_windows=manifest["windows"], frozen_payload=payload,
                    snapshot_amendment_id=None, snapshot_amendment_hash=None)
            else:
                leaves = []
                contents = {}
                for item in snapshot.execute("SELECT * FROM history_historicalreportitem "
                        "WHERE report_id=? ORDER BY period", (row["id"],)):
                    summary = json.loads(item["summary"])
                    source = snapshot.execute("SELECT owner_id,period FROM history_monthlysnapshot WHERE id=?",
                        (item["snapshot_id"],)).fetchone()
                    if (source is None or source["owner_id"] != row["owner_id"] or
                            source["period"] != item["period"] or digest(summary) != item["leaf_digest"] or
                            summary != snapshot_contents.get(item["snapshot_id"])):
                        raise RestoreInvalid("Historical report leaf differs.")
                    leaves.append({"period": item["period"], "digest": item["leaf_digest"]})
                    contents[item["period"]] = summary
                if leaves != manifest.get("canonical_leaves") or digest(leaves) != row["input_root"]:
                    raise RestoreInvalid("Historical report input root differs.")
                expected_payload, expected_manifest = compose_report(row["report_kind"],
                    row["report_start_period"], row["report_end_period"], contents)
                binding = dict(owner_id=row["owner_id"], report_kind=row["report_kind"],
                    report_start_period=row["report_start_period"],
                    report_end_period=row["report_end_period"],
                    report_version=row["report_version"],
                    created_at=canonical_time(row["created_at"]),
                    selection_hash=row["selection_hash"])
                if (row["report_version"] != "INITIAL" or
                        payload != expected_payload | binding or
                        manifest != expected_manifest | binding | {"payload_hash": row["payload_hash"]} or
                        row["selection_hash"] != digest(expected_manifest["present_snapshots"]) or
                        row["coverage_status"] != expected_payload["coverage_status"] or
                        any(row[key] != value for key, value in REPORT_VERSIONS.items())):
                    raise RestoreInvalid("Historical report payload binding differs.")
    from pam.history.amendments import _apply_patches, CORRECTION_VERSION, VERSIONS as CORRECTION_VERSIONS

    snapshot_amendments = {}
    for table, original_table, original_column, kind in (
            ("history_snapshotamendment", "history_monthlysnapshot", "original_snapshot_id", "SNAPSHOT"),
            ("history_reportamendment", "history_historicalreport", "original_report_id", "REPORT")):
        rows = list(snapshot.execute(f'SELECT * FROM "{table}"'))
        by_id = {row["id"]: row for row in rows}
        roots = set()
        for row in rows:
            original = snapshot.execute(f'SELECT * FROM "{original_table}" WHERE id=?',
                (row[original_column],)).fetchone()
            run = snapshot.execute("SELECT * FROM history_historycorrectionrun WHERE id=?",
                (row["correction_run_id"],)).fetchone()
            previous = by_id.get(row["previous_amendment_id"])
            if original is None or run is None:
                raise RestoreInvalid("Historical correction references a missing artifact.")
            base = previous["corrected_payload_hash"] if previous else original["payload_hash"]
            manifest = json.loads(row["correction_manifest"])
            if (row["owner_id"] != original["owner_id"] or
                    run["artifact_kind"] != kind or manifest.get("artifact_kind") != kind or
                    run["owner_id"] != row["owner_id"] or run["artifact_id"] != row[original_column] or
                    run["base_amendment_id"] != row["previous_amendment_id"] or
                    run["output_hash"] != row["manifest_hash"] or
                    run["output_manifest"] != row["correction_manifest"] or
                    run["original_artifact_hash"] != original["payload_hash"] or
                    row["original_value_hash"] != base or
                    manifest.get("original_effective_view_hash") != base or
                    manifest.get("corrected_payload_hash") != row["corrected_payload_hash"] or
                    manifest.get("owner_id") != row["owner_id"] or
                    manifest.get("original_artifact_id") != str(UUID(row[original_column])) or
                    manifest.get("base_latest_amendment_id") != (
                        str(UUID(row["previous_amendment_id"])) if previous else None)):
                raise RestoreInvalid("Historical correction chain differs.")
            if previous is None:
                if row["previous_amendment_id"] is not None or row[original_column] in roots:
                    raise RestoreInvalid("Historical correction chain has a missing or duplicate root.")
                roots.add(row[original_column])
            elif previous[original_column] != row[original_column] or previous["owner_id"] != row["owner_id"]:
                raise RestoreInvalid("Historical correction chain crosses artifacts.")
            elif datetime.fromisoformat(canonical_time(previous["corrected_at"])) > datetime.fromisoformat(
                    canonical_time(row["corrected_at"])):
                raise RestoreInvalid("Historical correction chain time differs.")
            evidence = json.loads(run['input_manifest'])
            base_payload = json.loads(previous['corrected_payload'] if previous else original['payload'])
            if kind == 'SNAPSHOT':
                _verify_account_fact_evidence(snapshot, original, base_payload, evidence, digest)
                corrected = _apply_patches(base_payload, evidence['patches'])
                strategies = {original['period']: json.loads(original['payload'])['strategy']}
                corrected_strategies = {original['period']: corrected['strategy']}
                publication = json.loads(original['input_manifest'])['publication']
                calculators = {original['period']: publication['calculator'] if publication else None}
                rules = {original['period']: publication['rule_versions'] if publication else []}
            else:
                corrected = _verify_frozen_report_evidence(snapshot, original, base_payload,
                    evidence, snapshot_contents, snapshot_amendments)
                strategies = json.loads(original['payload'])['strategy_bindings_by_period']
                corrected_strategies = corrected['strategy_bindings_by_period']
                publications = json.loads(original['input_manifest'])['versions_by_period']
                calculators = {period: value['calculator'] if value else None
                    for period, value in publications.items()}
                rules = {period: value['rule_versions'] if value else []
                    for period, value in publications.items()}
            expected = dict(owner_id=row['owner_id'], artifact_kind=kind,
                original_artifact_id=str(UUID(row[original_column])),
                original_artifact_hash=original['payload_hash'],
                base_latest_amendment_id=str(UUID(row['previous_amendment_id'])) if previous else None,
                original_effective_view_hash=base, original_strategy_bindings=strategies,
                corrected_payload_hash=digest(corrected), evidence=evidence,
                correction_input_hash=run['input_hash'], calculator_versions=calculators,
                rule_versions=rules, correction_version=CORRECTION_VERSION,
                replay_mode='VERIFIED_CORRECTION', scope='EXPLICIT_VERIFIABLE_CORRECTION_INPUT',
                calculation_reproduced=False, corrected_at=canonical_time(row['corrected_at']),
                reason=row['reason'], corrected_strategy_bindings=corrected_strategies,
                **CORRECTION_VERSIONS)
            if (corrected == base_payload or json_text(corrected) != row['corrected_payload'] or
                    manifest != expected or json.loads(row['original_strategy_bindings']) != strategies or
                    json.loads(run['original_strategy_bindings']) != strategies or
                    json.loads(run['calculator_versions']) != calculators or
                    json.loads(run['rule_versions']) != rules or
                    run['replay_mode'] != 'VERIFIED_CORRECTION' or
                    any(row[key] != value or run[key] != value
                        for key, value in CORRECTION_VERSIONS.items())):
                raise RestoreInvalid('Historical correction semantics differ.')
        for row in rows:
            seen = set()
            cursor = row
            while cursor is not None:
                if cursor["id"] in seen:
                    raise RestoreInvalid("Historical correction chain has a cycle.")
                seen.add(cursor["id"])
                cursor = by_id.get(cursor["previous_amendment_id"])
        if kind == 'SNAPSHOT':
            snapshot_amendments = by_id


def restore_local_backup(record, package_root, restore_root, target_name, *, owner=None,
        _decrypted_staging=False):
    """Verify a READY package and materialize only a new child of restore_root."""
    if record.status != "READY" or record.package_name != record.pk.hex:
        raise RestoreInvalid("A durable READY package is required.")
    if record.owner_id != (owner.pk if owner is not None else None):
        raise RestoreInvalid("Backup owner does not match restore operator.")
    attempt = RestoreTestRecord.objects.create(backup=record, owner=owner, status="RUNNING")
    phase = "BOUNDARY"
    try:
        if _TARGET.fullmatch(target_name or "") is None:
            raise RestoreInvalid("Restore target name is invalid.")
        packages, root = _safe_root(package_root), _safe_root(restore_root)
        if (root == packages or root.is_relative_to(packages) or
                (packages.is_relative_to(root) and not (_decrypted_staging and
                    packages.parent == root and packages.name.startswith(".decrypt-work-")))):
            raise RestoreInvalid("Restore root must be isolated from package storage.")
        target = root / target_name
        BodyStore._check_components(target)
        if target.exists():
            raise RestoreInvalid("Restore target must be new and empty.")
        staging = root / f".restore-staging-{target_name}-{attempt.pk.hex}"
        BodyStore._check_components(staging)
        if staging.exists():
            raise RestoreInvalid("Restore staging directory already exists.")
        phase = "INTEGRITY"
        package = packages / record.package_name
        BodyStore._check_components(package)
        if not package.is_dir() or package.is_symlink():
            raise RestoreInvalid("Package directory is unsafe.")
        manifest = _manifest(record, package)
        integrity = _verify_database(package / "database.sqlite3", manifest)
        phase = "MATERIALIZE"
        staging.mkdir(mode=0o700)
        _write(staging / "RESTORE_DISABLED.json", json.dumps({"scheduler": False,
            "collectors": False, "external_requests": False}, sort_keys=True).encode("utf-8"))
        for relative in manifest["files"]:
            source = package / relative
            destination = staging / (".database.sqlite3.unverified"
                if relative == "database.sqlite3" else relative)
            destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
            os.chmod(destination, 0o600)
            if _hash(destination) != manifest["files"][relative]:
                raise RestoreInvalid("Restored file readback failed.")
        phase = "SANITIZE"
        unverified = staging / ".database.sqlite3.unverified"
        with closing(sqlite3.connect(unverified)) as restored:
            with restored:
                restored.execute("DELETE FROM django_session")
                # The configuration fence applies to the restored copy too. Disable
                # only enabled definitions and advance their version exactly once.
                # Never overflow a fenced version or bypass its existing trigger.
                if restored.execute("SELECT 1 FROM jobs_jobdefinition WHERE enabled != 0 "
                        "AND config_version >= 9223372036854775807 LIMIT 1").fetchone():
                    raise RestoreInvalid("Restored job configuration version is exhausted.")
                restored.execute("UPDATE jobs_jobdefinition SET enabled=0, "
                    "config_version=config_version+1 WHERE enabled != 0")
                restored.execute("UPDATE backup_backuplease SET active=0")
            if restored.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise RestoreInvalid("Restored database integrity failed.")
            if restored.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise RestoreInvalid("Restored database foreign keys failed.")
        os.replace(unverified, staging / "database.sqlite3")
        if target.exists():
            raise RestoreInvalid("Restore target appeared during verification.")
        phase = "PUBLISH"
        os.rename(staging, target)
        attempt.status = "PASS"
        attempt.integrity = integrity
        attempt.finished_at = timezone.now()
        attempt.save(update_fields=["status", "integrity", "finished_at"])
        return attempt
    except Exception as exc:
        attempt.status = "FAILED"
        attempt.error_category = "RESTORE_" + phase + (
            "_STAGING_RETAINED" if "staging" in locals() and staging.exists() else "")
        attempt.finished_at = timezone.now()
        attempt.save(update_fields=["status", "error_category", "finished_at"])
        if isinstance(exc, (sqlite3.DatabaseError, OSError, BackupInvalid, ValueError)):
            raise RestoreInvalid("Isolated restore could not verify package data.") from exc
        raise
