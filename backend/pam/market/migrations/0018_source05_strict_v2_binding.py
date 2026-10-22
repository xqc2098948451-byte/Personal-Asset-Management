"""ACR-019 exact validator provenance binding; no lifecycle or data changes."""
from django.db import migrations


OLD_BINDING = "s.identifier='SOURCE05' AND s.version='1'"
NEW_BINDING = """s.identifier='SOURCE05' AND (
             (s.version='1' AND json_extract(s.spec,'$.validator_binding')='S05-REAL-OBSERVED-STRICT-v1')
             OR (s.version='2' AND json_extract(s.spec,'$.validator_binding')='S05-REAL-OBSERVED-STRICT-v2'))"""


def install(apps, editor):
    name = 'market_rawbodywriteintent_insert_guard'
    with editor.connection.cursor() as cursor:
        cursor.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=%s", [name])
        row = cursor.fetchone()
    if row is None or row[0].count(OLD_BINDING) != 1:
        raise ValueError('Unexpected SOURCE05 provenance guard; migration stopped.')
    # Preserve the complete existing write-authority/shape guard verbatim,
    # replacing only its literal source-version/validator predicate atomically.
    editor.execute('DROP TRIGGER ' + name)
    editor.execute(row[0].replace(OLD_BINDING, NEW_BINDING))


class Migration(migrations.Migration):
    dependencies = [('market', '0017_raw_body_write_intent')]
    operations = [migrations.RunPython(install)]
