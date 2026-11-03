"""Allow the additive enum in SQLite; existing strategy rows remain untouched."""
from django.db import migrations


TRIGGER = "strategy_parameter_schema_guard"
OLD = "NEW.canonical_value IN ('\"MARKET_MEDIAN\"','\"FIXED_RANGE\"','\"DISABLED\"')"
NEW = "NEW.canonical_value IN ('\"MARKET_MEDIAN\"','\"FIXED_RANGE\"','\"DISABLED\"','\"WEIGHTED_BENCHMARK\"')"


def replace_enum(editor, before, after):
    with editor.connection.cursor() as cursor:
        cursor.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=%s", [TRIGGER])
        row = cursor.fetchone()
    if row is None or row[0].count(before) != 1 or after in row[0]:
        raise RuntimeError("UNEXPECTED_STRATEGY_YTM_ENUM_GUARD")
    editor.execute(f'DROP TRIGGER "{TRIGGER}"')
    editor.execute(row[0].replace(before, after))


def forward(apps, editor):
    replace_enum(editor, OLD, NEW)


def reverse(apps, editor):
    replace_enum(editor, NEW, OLD)


class Migration(migrations.Migration):
    dependencies = [("strategy", "0004_strategy_group_switches")]
    operations = [migrations.RunPython(forward, reverse)]
