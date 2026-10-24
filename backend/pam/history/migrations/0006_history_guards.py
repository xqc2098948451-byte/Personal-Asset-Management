"""Localized append-only and chain CAS guards; no old migration is edited."""
from django.db import migrations

from pam.core.immutability import immutable_sql


TABLES = ('history_historicalreport', 'history_historicalreportitem', 'history_historycorrectionrun',
    'history_snapshotamendment', 'history_reportamendment', 'history_historicalreplayevidence',
    'history_historicalevidencerelease')
SQL = [sql for table in TABLES for sql in immutable_sql(table)]
SQL += [
    "CREATE TRIGGER history_report_item_binding BEFORE INSERT ON history_historicalreportitem "
    "WHEN NOT EXISTS (SELECT 1 FROM history_historicalreport r JOIN history_monthlysnapshot s "
    "ON s.id=NEW.snapshot_id WHERE r.id=NEW.report_id AND s.owner_id=r.owner_id AND s.period=NEW.period "
    "AND NEW.period>=r.report_start_period AND NEW.period<=r.report_end_period) "
    "BEGIN SELECT RAISE(ABORT,'REPORT_ITEM_BINDING_MISMATCH'); END;",
    "CREATE TRIGGER history_replay_evidence_binding BEFORE INSERT ON history_historicalreplayevidence "
    "WHEN NOT EXISTS (SELECT 1 FROM history_monthlysnapshot s JOIN calculation_valuationrun r ON r.id=s.valuation_run_id "
    "WHERE s.id=NEW.snapshot_id AND s.owner_id=NEW.owner_id AND r.id=NEW.run_id AND r.owner_id=NEW.owner_id) "
    "BEGIN SELECT RAISE(ABORT,'HISTORY_EVIDENCE_BINDING_MISMATCH'); END;",
]

for kind, artifact, amendment, original_field in (
        ('SNAPSHOT', 'history_monthlysnapshot', 'history_snapshotamendment', 'original_snapshot_id'),
        ('REPORT', 'history_historicalreport', 'history_reportamendment', 'original_report_id')):
    suffix = kind.lower()
    SQL += [
        f"CREATE TRIGGER history_correction_{suffix}_binding BEFORE INSERT ON history_historycorrectionrun "
        f"WHEN NEW.artifact_kind='{kind}' AND (NOT EXISTS (SELECT 1 FROM {artifact} o "
        "WHERE o.id=NEW.artifact_id AND o.owner_id=NEW.owner_id AND o.payload_hash=NEW.original_artifact_hash) "
        f"OR (NEW.base_amendment_id IS NULL AND EXISTS (SELECT 1 FROM {amendment} a "
        f"WHERE a.{original_field}=NEW.artifact_id)) "
        f"OR (NEW.base_amendment_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM {amendment} a "
        f"WHERE a.id=NEW.base_amendment_id AND a.{original_field}=NEW.artifact_id AND a.owner_id=NEW.owner_id "
        f"AND NOT EXISTS (SELECT 1 FROM {amendment} n WHERE n.previous_amendment_id=a.id)))) "
        "BEGIN SELECT RAISE(ABORT,'AMENDMENT_CHAIN_CONFLICT'); END;",
        f"CREATE TRIGGER history_{suffix}_amendment_binding BEFORE INSERT ON {amendment} "
        f"WHEN NOT EXISTS (SELECT 1 FROM {artifact} o JOIN history_historycorrectionrun r ON r.id=NEW.correction_run_id "
        f"WHERE o.id=NEW.{original_field} AND o.owner_id=NEW.owner_id AND r.owner_id=NEW.owner_id "
        f"AND r.artifact_kind='{kind}' AND r.artifact_id=o.id AND r.original_artifact_hash=o.payload_hash "
        "AND r.base_amendment_id IS NEW.previous_amendment_id AND r.output_hash=NEW.manifest_hash "
        "AND r.output_manifest=NEW.correction_manifest "
        "AND json(r.original_strategy_bindings)=json(NEW.original_strategy_bindings) "
        "AND json_extract(NEW.correction_manifest,'$.corrected_payload_hash')=NEW.corrected_payload_hash "
        "AND json_extract(NEW.correction_manifest,'$.original_effective_view_hash')=NEW.original_value_hash "
        f"AND ((NEW.previous_amendment_id IS NULL AND NEW.original_value_hash=o.payload_hash "
        f"AND NOT EXISTS (SELECT 1 FROM {amendment} x WHERE x.{original_field}=o.id)) OR "
        f"(NEW.previous_amendment_id IS NOT NULL AND EXISTS (SELECT 1 FROM {amendment} p "
        f"WHERE p.id=NEW.previous_amendment_id AND p.{original_field}=o.id AND p.owner_id=NEW.owner_id "
        "AND p.corrected_payload_hash=NEW.original_value_hash AND p.corrected_at<=NEW.corrected_at "
        f"AND NOT EXISTS (SELECT 1 FROM {amendment} n WHERE n.previous_amendment_id=p.id))))) "
        "BEGIN SELECT RAISE(ABORT,'AMENDMENT_CHAIN_CONFLICT'); END;",
    ]


class Migration(migrations.Migration):
    dependencies = [('history', '0005_replay_evidence')]
    operations = [migrations.RunSQL(SQL)]
