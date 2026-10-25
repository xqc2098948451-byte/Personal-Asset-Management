"""One forward-only receipt schema; existing core/history migration blobs are preserved."""
import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import pam.core.models
import pam.core.values


GUARDS = [
    """CREATE TRIGGER core_api_receipt_no_update BEFORE UPDATE ON core_apimutationreceipt
    BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_RECORD'); END;""",
    """CREATE TRIGGER core_api_receipt_no_delete BEFORE DELETE ON core_apimutationreceipt
    BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_RECORD'); END;""",
    """CREATE TRIGGER core_api_receipt_no_replace BEFORE INSERT ON core_apimutationreceipt
    WHEN EXISTS (SELECT 1 FROM core_apimutationreceipt WHERE id=NEW.id OR
        (owner_id=NEW.owner_id AND mutation_kind=NEW.mutation_kind AND idempotency_key=NEW.idempotency_key))
    BEGIN SELECT RAISE(ABORT, 'IMMUTABLE_RECORD'); END;""",
    """CREATE TRIGGER core_api_receipt_insert_guard BEFORE INSERT ON core_apimutationreceipt
    BEGIN
        SELECT CASE WHEN (SELECT recursive_triggers FROM pragma_recursive_triggers) != 1
            THEN RAISE(ABORT, 'UNSAFE_IMMUTABILITY_CONFIGURATION') END;
        SELECT CASE WHEN typeof(NEW.schema_version) != 'integer' OR NEW.schema_version != 1
            OR NOT ((NEW.mutation_kind='HISTORY_SNAPSHOT_AMENDMENT' AND NEW.result_kind='SNAPSHOT_AMENDMENT')
                OR (NEW.mutation_kind='HISTORY_REPORT_AMENDMENT' AND NEW.result_kind='REPORT_AMENDMENT'))
            THEN RAISE(ABORT, 'INVALID_RECEIPT_TYPE') END;
        SELECT CASE WHEN typeof(NEW.idempotency_key) != 'text' OR length(NEW.idempotency_key) NOT BETWEEN 1 AND 128
            OR length(CAST(NEW.idempotency_key AS BLOB)) != length(NEW.idempotency_key)
            OR NEW.idempotency_key GLOB '*[^A-Za-z0-9._:-]*'
            THEN RAISE(ABORT, 'INVALID_RECEIPT_KEY') END;
        SELECT CASE WHEN typeof(NEW.request_hash) != 'text' OR length(NEW.request_hash) != 64
            OR length(CAST(NEW.request_hash AS BLOB)) != 64 OR NEW.request_hash GLOB '*[^0-9a-f]*'
            OR typeof(NEW.result_hash) != 'text' OR length(NEW.result_hash) != 64
            OR length(CAST(NEW.result_hash AS BLOB)) != 64 OR NEW.result_hash GLOB '*[^0-9a-f]*'
            THEN RAISE(ABORT, 'INVALID_RECEIPT_HASH') END;
        SELECT CASE WHEN typeof(NEW.id) != 'text' OR length(NEW.id) != 32
            OR length(CAST(NEW.id AS BLOB)) != 32 OR NEW.id GLOB '*[^0-9a-f]*' OR NEW.id='00000000000000000000000000000000'
            OR typeof(NEW.result_id) != 'text' OR length(NEW.result_id) != 32
            OR length(CAST(NEW.result_id AS BLOB)) != 32 OR NEW.result_id GLOB '*[^0-9a-f]*'
            OR NEW.result_id='00000000000000000000000000000000'
            THEN RAISE(ABORT, 'INVALID_RECEIPT_UUID') END;
        -- Django SQLite stores aware UTC datetimes as canonical naive UTC text.
        SELECT CASE WHEN typeof(NEW.created_at) != 'text' OR length(NEW.created_at) NOT IN (19,26)
            OR length(CAST(NEW.created_at AS BLOB)) != length(NEW.created_at)
            OR substr(NEW.created_at,1,19) NOT GLOB
                '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'
            OR substr(NEW.created_at,1,4)='0000'
            OR (length(NEW.created_at)=26 AND substr(NEW.created_at,20) NOT GLOB '.[0-9][0-9][0-9][0-9][0-9][0-9]')
            OR strftime('%Y-%m-%d %H:%M:%S',substr(NEW.created_at,1,19),'+0 seconds') IS NOT substr(NEW.created_at,1,19)
            THEN RAISE(ABORT, 'INVALID_RECEIPT_UTC') END;
    END;""",
]


class Migration(migrations.Migration):
    dependencies = [('core', '0001_initial'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name='ApiMutationReceipt', fields=[
            ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ('mutation_kind', models.CharField(max_length=64)),
            ('idempotency_key', models.CharField(max_length=128)),
            ('request_hash', models.CharField(max_length=64)),
            ('result_kind', models.CharField(max_length=32)),
            ('result_id', models.UUIDField()),
            ('result_hash', models.CharField(max_length=64)),
            ('created_at', pam.core.models.UTCDateTimeField(default=pam.core.values.utc_now, editable=False)),
            ('schema_version', models.PositiveSmallIntegerField(default=1)),
            ('owner', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
        ], options={'constraints': [
            models.UniqueConstraint(fields=('owner', 'mutation_kind', 'idempotency_key'), name='core_api_mutation_identity'),
            models.CheckConstraint(condition=models.Q(schema_version=1), name='core_api_receipt_schema_v1'),
            models.CheckConstraint(condition=(
                models.Q(mutation_kind='HISTORY_SNAPSHOT_AMENDMENT', result_kind='SNAPSHOT_AMENDMENT') |
                models.Q(mutation_kind='HISTORY_REPORT_AMENDMENT', result_kind='REPORT_AMENDMENT')),
                name='core_api_receipt_typed_pair'),
        ]}),
        # Accepted receipts cannot be erased by reversing this migration.
        migrations.RunSQL(GUARDS),
    ]
