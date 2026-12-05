from pathlib import Path

from django.core.management.base import BaseCommand

from pam.api.schemas import to_json_schema, to_ts_dts


class Command(BaseCommand):
    help = 'Regenerate the JSON Schema and TypeScript declarations for core asset reads.'
    requires_system_checks = []

    def handle(self, *args, **options):
        root = Path(__file__).resolve().parents[5]
        for relative, content in (
            ('docs/api-schema.json', to_json_schema()),
            ('frontend/src/api/generated.d.ts', to_ts_dts()),
        ):
            (root / relative).write_text(content, encoding='utf-8', newline='\n')
            self.stdout.write(relative)
