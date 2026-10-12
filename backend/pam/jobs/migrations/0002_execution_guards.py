"""Keep fencing monotonic and execution evidence durable, including raw SQL."""

from django.db import migrations


def guards(apps, schema_editor):
    for table in ("jobs_jobrun", "jobs_jobattempt", "jobs_jobbatch", "jobs_maintenancerecord", "jobs_schedulerlease", "jobs_systemsetting"):
        schema_editor.execute(f"""CREATE TRIGGER {table}_no_delete BEFORE DELETE ON {table}
            BEGIN SELECT RAISE(ABORT, 'job evidence cannot be deleted'); END""")
    for table in ("jobs_jobbatch", "jobs_maintenancerecord"):
        schema_editor.execute(f"""CREATE TRIGGER {table}_no_update BEFORE UPDATE ON {table}
            BEGIN SELECT RAISE(ABORT, 'job evidence is immutable'); END""")
    schema_editor.execute("""CREATE TRIGGER jobs_attempt_terminal BEFORE UPDATE ON jobs_jobattempt
        WHEN OLD.status != 'RUNNING' OR NEW.id != OLD.id OR NEW.run_id != OLD.run_id
          OR NEW.number != OLD.number OR NEW.owner != OLD.owner
          OR NEW.fencing_generation != OLD.fencing_generation OR NEW.started_at != OLD.started_at
        BEGIN SELECT RAISE(ABORT, 'attempt evidence is immutable'); END""")
    schema_editor.execute("""CREATE TRIGGER jobs_run_identity BEFORE UPDATE ON jobs_jobrun
        WHEN OLD.status IN ('SUCCEEDED', 'SKIPPED') OR NEW.id != OLD.id
          OR NEW.definition_id != OLD.definition_id OR NEW.scheduled_slot != OLD.scheduled_slot
          OR NEW.config_version != OLD.config_version OR NEW.version_bindings != OLD.version_bindings
          OR NEW.coalesced_slots != OLD.coalesced_slots
        BEGIN SELECT RAISE(ABORT, 'run identity or terminal evidence is immutable'); END""")
    schema_editor.execute("""CREATE TRIGGER jobs_lease_monotonic BEFORE UPDATE ON jobs_schedulerlease
        WHEN NEW.id != OLD.id OR NEW.generation < OLD.generation OR NEW.generation > OLD.generation + 1
          OR (NEW.owner != OLD.owner AND NEW.generation != OLD.generation + 1)
        BEGIN SELECT RAISE(ABORT, 'fencing generation must be monotonic'); END""")
    schema_editor.execute("""CREATE TRIGGER jobs_setting_version BEFORE UPDATE ON jobs_systemsetting
        WHEN NEW.key != OLD.key OR NEW.version != OLD.version + 1
        BEGIN SELECT RAISE(ABORT, 'setting update must advance its version'); END""")
    schema_editor.execute("""CREATE TRIGGER jobs_definition_version BEFORE UPDATE ON jobs_jobdefinition
        WHEN NEW.id != OLD.id OR NEW.job_key != OLD.job_key OR NEW.config_version < OLD.config_version
          OR NEW.config_version > OLD.config_version + 1
          OR ((NEW.handler_key != OLD.handler_key OR NEW.config != OLD.config OR NEW.version_bindings != OLD.version_bindings
            OR NEW.enabled != OLD.enabled OR NEW.start_at != OLD.start_at OR NEW.interval_seconds != OLD.interval_seconds
            OR NEW.missed_policy != OLD.missed_policy OR NEW.misfire_grace_seconds != OLD.misfire_grace_seconds
            OR NEW.max_attempts != OLD.max_attempts) AND NEW.config_version != OLD.config_version + 1)
        BEGIN SELECT RAISE(ABORT, 'job configuration changes must advance their version'); END""")


def reverse_guards(apps, schema_editor):
    for name in ("jobs_jobrun_no_delete", "jobs_jobattempt_no_delete", "jobs_jobbatch_no_delete",
            "jobs_maintenancerecord_no_delete", "jobs_schedulerlease_no_delete", "jobs_systemsetting_no_delete",
            "jobs_jobbatch_no_update", "jobs_maintenancerecord_no_update", "jobs_attempt_terminal",
            "jobs_run_identity", "jobs_lease_monotonic", "jobs_setting_version", "jobs_definition_version"):
        schema_editor.execute(f"DROP TRIGGER {name}")


class Migration(migrations.Migration):
    dependencies = [("jobs", "0001_initial")]
    operations = [migrations.RunPython(guards, reverse_guards)]
