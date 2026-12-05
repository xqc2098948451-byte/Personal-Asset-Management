"""Owner-scoped historical reads, independent integrity and evidence metadata."""
from dataclasses import dataclass
import json

from django.core.exceptions import ObjectDoesNotExist, ValidationError

from .amendments import effective_artifact
from .models import MonthlySnapshot, HistoricalReport
from .replay import snapshot_replay_availability, snapshot_evidence_availability


@dataclass(frozen=True)
class HistoricalView:
    artifact_kind: str
    artifact_id: str
    mode: str
    original_hash: str
    effective_hash: str | None
    payload: dict | None
    amendment_chain: list
    integrity_status: str
    replay_availability: str
    evidence_availability: str
    correction_scope: str | None
    calculation_reproduced: bool
    integrity_reason: str | None = None


class HistoryView:
    def __init__(self, *, owner_id, store=None, resolve_artifact=None):
        self.owner_id, self.store = owner_id, store
        self.resolve_artifact = resolve_artifact

    def snapshot(self, snapshot_id, *, mode='CURRENT_CORRECTED_VIEW'):
        return self._read('SNAPSHOT', snapshot_id, mode)

    def report(self, report_id, *, mode='CURRENT_CORRECTED_VIEW'):
        return self._read('REPORT', report_id, mode)

    def _read(self, kind, identity, mode):
        if mode not in ('ORIGINAL', 'CURRENT_CORRECTED_VIEW'):
            raise ValueError('EXPLICIT_HISTORY_VIEW_MODE_REQUIRED')
        model = MonthlySnapshot if kind == 'SNAPSHOT' else HistoricalReport
        row = model.objects.get(pk=identity, owner_id=self.owner_id)
        try:
            resolve = self.resolve_artifact or effective_artifact
            original, latest, payload, chain = resolve(kind, row.pk, self.owner_id, include_chain=True)
        except (ValueError, KeyError, TypeError, ValidationError, ObjectDoesNotExist) as exc:
            return HistoricalView(kind, str(row.pk), mode, row.payload_hash, None, None, [], 'INVALID',
                'UNAVAILABLE', 'UNAVAILABLE', None, False, str(exc))
        # Report evidence is evaluated from the selected frozen view, including
        # explicitly admitted late monthly originals; no automatic snapshot rebase.
        if kind == 'REPORT':
            selected = json.loads(row.payload) if mode == 'ORIGINAL' else payload
            sources = list(MonthlySnapshot.objects.filter(owner_id=self.owner_id,
                pk__in=[v['snapshot_id'] for v in selected['periods'].values()]))
            expected_complete = not selected['missing_periods']
        else:
            sources = [row]
            expected_complete = True
        replay = 'AVAILABLE' if sources and expected_complete and all(snapshot_replay_availability(
            s, owner_id=self.owner_id, store=self.store) == 'AVAILABLE' for s in sources) else 'UNAVAILABLE'
        evidence_states = [snapshot_evidence_availability(s, owner_id=self.owner_id, store=self.store) for s in sources]
        evidence = ('UNAVAILABLE' if 'UNAVAILABLE' in evidence_states else
            'AVAILABLE' if 'AVAILABLE' in evidence_states else 'NOT_REQUIRED')
        corrected = latest is not None and mode != 'ORIGINAL'
        # A narrow corrected value is not an exact recomputation of valuation.
        if corrected:
            replay = 'UNAVAILABLE'
        return HistoricalView(kind, str(row.pk), mode, row.payload_hash,
            latest.corrected_payload_hash if corrected else row.payload_hash,
            payload if corrected else json.loads(row.payload),
            [dict(id=str(a.pk), previous_amendment_id=str(a.previous_amendment_id) if a.previous_amendment_id else None,
                correction_run_id=str(a.correction_run_id), corrected_at=a.corrected_at.isoformat(), reason=a.reason,
                manifest_hash=a.manifest_hash, original_value_hash=a.original_value_hash,
                corrected_payload_hash=a.corrected_payload_hash) for a in chain],
            'VALID', replay, evidence, 'EXPLICIT_VERIFIABLE_CORRECTION_INPUT' if corrected else None,
            corrected and json.loads(latest.correction_manifest)['calculation_reproduced'])
