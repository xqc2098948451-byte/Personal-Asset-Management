"""Run the archived live role's PERSONAL export, isolated restore, and valuation engine."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import django

here = Path(os.environ['PROBE_RESULTS'])
case = sys.argv[1]
src = here / (case + '-' + sys.argv[2] + '.db')
os.environ.update(DJANGO_SETTINGS_MODULE='pam.config.settings', PAM_DB_PATH=str(src))
sys.path.insert(0, str(here / sys.argv[2]))
django.setup()
from django.contrib.auth import get_user_model
from django.db import connection
from pam.calculation.models import InputCapture
from pam.calculation.publication import calculate
from pam.market.evidence import BodyStore
from pam.backup.split_export import create_personal_backup
from pam.backup.split_restore import restore_personal
from result_digest import publication_digest

expected = json.loads((here / (case + '.json')).read_text(encoding='utf8'))
cap = InputCapture.objects.get(pk=expected['id'])
out = {}
try:
    replay = calculate(cap)
    out['rebalance_equal'] = replay.rebalance_manifest == expected['rebalance']
    out['financial_equal'] = replay.financial_manifest == expected['financial']
    out['publication_equal'] = publication_digest(cap, replay) == expected['publication']
except Exception as exc:
    out['replay_error'] = str(exc)
try:
    owner = get_user_model().objects.get(pk=cap.owner_id)
    with TemporaryDirectory() as scratch:
        scratch = Path(scratch)
        for name in ('bodies', 'packages', 'restore'):
            (scratch / name).mkdir(mode=0o700)
        point = create_personal_backup(BodyStore(scratch / 'bodies'), scratch / 'packages', owner=owner)
        out['export'] = point.status
        receipt = restore_personal(point, scratch / 'packages', scratch / 'restore', 'synthetic', owner=owner)
        out['restore'] = receipt.status
        connection.close()
        connection.settings_dict['NAME'] = str(scratch / 'restore/synthetic/database.sqlite3')
        try:
            restored = InputCapture.objects.get(pk=cap.pk)
            out['restored_publication_equal'] = publication_digest(restored, calculate(restored)) == expected['publication']
        except ValueError as exc:
            out['restored_replay_error'] = str(exc)
        finally:
            connection.close()
except Exception as exc:
    errors = []
    while exc:
        errors.append(str(exc))
        exc = exc.__cause__
    out['errors'] = errors
print(json.dumps(out, ensure_ascii=True))
