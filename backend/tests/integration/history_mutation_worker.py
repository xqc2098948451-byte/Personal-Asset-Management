"""Independent process probe against a caller-owned synthetic disk database only."""
import json
import sys

import django
django.setup()

from django.contrib.auth import get_user_model
from pam.core.idempotency import execute_idempotent_mutation, MutationResult, IntegrityFailure
from pam.history.amendments import (AmendmentPreview, commit_snapshot_amendment_in_transaction,
    validate_amendment_record)
from pam.history.models import SnapshotAmendment, HistoryCorrectionRun
from pam.core.models import ApiMutationReceipt


def main():
    payload = json.load(sys.stdin)
    p = AmendmentPreview(**payload['preview'])
    owner = get_user_model().objects.get(pk=p.owner_id)
    def create():
        a = commit_snapshot_amendment_in_transaction(p, owner_id=owner.pk, token=p.token)
        return MutationResult('SNAPSHOT_AMENDMENT', a.pk, a.manifest_hash)
    def resolve(kind, identity, result_hash):
        try:
            a = SnapshotAmendment.objects.get(pk=identity, owner=owner, original_snapshot_id=p.original_artifact_id)
            if kind != 'SNAPSHOT_AMENDMENT' or a.manifest_hash != result_hash:
                raise ValueError()
            validate_amendment_record(a)
            return a
        except Exception:
            raise IntegrityFailure() from None
    try:
        row, replayed = execute_idempotent_mutation(owner=owner, mutation_kind='HISTORY_SNAPSHOT_AMENDMENT',
            idempotency_key=payload['key'], request_hash=payload['request_hash'], first_execution_callback=create,
            typed_result_resolver=resolve)
        result = dict(id=str(row.pk), manifest_hash=row.manifest_hash, replayed=replayed)
    except Exception as exc:
        result = dict(error=getattr(exc, 'code', 'AMENDMENT_CHAIN_CONFLICT' if type(exc).__name__ == 'AmendmentConflict' else type(exc).__name__))
    result['counts'] = [m.objects.count() for m in (HistoryCorrectionRun, SnapshotAmendment, ApiMutationReceipt)]
    print(json.dumps(result))


if __name__ == '__main__':
    main()
