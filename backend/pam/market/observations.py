"""Typed staging/acceptance and explicit correction lineage; never last-fetch wins."""
from dataclasses import dataclass
import hashlib

from django.db.models import Subquery
from pam.core.transactions import run_short_write

from .contracts import canonical
from .models import Observation, EvidenceParse, BodyReference, SourceValidationRecord


@dataclass(frozen=True)
class Selection:
    status: str
    rows: tuple


def correction_predecessors(rows):
    return {row.previous_identity for row in rows if row.previous_identity}


def select_latest(source_id, semantic_key, *, through_date=None, captured_by=None):
    observations = Observation.objects.filter(source_id=source_id, semantic_key=semantic_key)
    if through_date is not None:
        observations = observations.filter(as_of_date__lte=through_date)
    if captured_by is not None:
        observations = observations.filter(created_at__lte=captured_by)
    latest_day = observations.order_by("-as_of_date").values("as_of_date")[:1]
    rows = list(observations.filter(as_of_date=Subquery(latest_day)).order_by("id"))
    return select_current(rows)


def latest_groups(sources, keys, **filters):
    # Keep all ties on the latest date for correction and conflict checks.
    from collections import defaultdict
    from django.db.models import F, Window
    from django.db.models.functions import DenseRank

    rows = Observation.objects.filter(source__in=sources, semantic_key__in=keys, **filters
        ).select_related('source', 'evidence').annotate(day_rank=Window(
            DenseRank(), partition_by=[F('source_id'), F('semantic_key')],
            order_by=F('as_of_date').desc())).filter(day_rank=1).order_by('-id')
    groups = defaultdict(list)
    for row in rows:
        groups[row.source_id, row.semantic_key].append(row)
    return groups


def select_current(rows):
    if not rows:
        return Selection("MISSING", ())
    superseded = correction_predecessors(rows)
    current = tuple(row for row in rows if row.pk not in superseded)
    # NAV correction events may have distinct lineage but the same value.
    # Preserve every surviving event; contradiction concerns distinct values.
    return Selection("ACCEPTED" if len({row.payload_hash for row in current}) == 1 else "CONFLICT", current)


def accept(source, evidence, typed, *, observed_on, body_required=False, correction_of=None, _commit=None):
    typed.validate(observed_on)
    if evidence.source_id != source.pk or evidence.as_of_date != typed.as_of_date:
        raise ValueError("Observation date/source must agree with raw evidence.")
    payload, key = typed.payload(), typed.semantic_key().serialize()
    digest = hashlib.sha256(canonical(payload).encode()).hexdigest()

    def save():
        evidence.body.refresh_from_db()
        if evidence.body.availability != "PRESENT":
            raise ValueError("Parsing/publication requires a PRESENT body.")
        if correction_of:
            previous = Observation.objects.get(pk=correction_of)
            if (previous.source_id, previous.semantic_key, previous.as_of_date) != (source.pk, key, typed.as_of_date):
                raise ValueError("Correction must reference the same source/date/semantic observation.")
        row = Observation.objects.filter(source=source, semantic_key=key, as_of_date=typed.as_of_date, payload_hash=digest).first()
        if row is None:
            row = Observation.objects.create(source=source, evidence=evidence, kind=typed.kind, retention_class="B",
                semantic_key=key, as_of_date=typed.as_of_date, calendar_id=source.spec["calendar_id"],
                source_timezone=source.spec["timezone"], payload=payload, payload_hash=digest, previous_identity=correction_of)
        if not EvidenceParse.objects.filter(evidence=evidence).exists():
            EvidenceParse.objects.create(evidence=evidence, observation_identity=row.pk)
        if body_required:
            BodyReference.objects.create(body=evidence.body, observation=row, evidence=evidence)
        return row
    return (_commit or run_short_write)(save)


def publish_complete_manifest(*, expected_members, accepted_members):
    """Foundation completeness contract; WU-014 owns actual universe publication."""
    expected, accepted = set(expected_members), set(accepted_members)
    if not expected or expected != accepted or len(accepted_members) != len(accepted):
        raise ValueError("Partial/duplicate data cannot publish a complete universe manifest.")
    return tuple(sorted(accepted))


def last_success_data_date(source_id):
    return (SourceValidationRecord.objects.filter(source_id=source_id, new_data_date__isnull=False)
            .order_by("-new_data_date").values_list("new_data_date", flat=True).first())


def record_attempt(source, *, access_success, evidence=None):
    """HTTP success, parsing and actual new business date have separate immutable events."""
    if type(access_success) is not bool or (evidence is not None and evidence.source_id != source.pk):
        raise ValueError("Attempt/source boundary mismatch.")
    def save():
        parsed = EvidenceParse.objects.filter(evidence=evidence).first() if evidence and access_success else None
        new_date = None
        if parsed:
            row = Observation.objects.filter(pk=parsed.observation_identity).first()
            if row and select_latest(row.source_id, row.semantic_key).status == "ACCEPTED":
                previous = last_success_data_date(source.pk)
                if previous is None or row.as_of_date > previous:
                    new_date = row.as_of_date
        return SourceValidationRecord.objects.create(source=source, evidence=evidence, access_success=access_success,
            parse_success=parsed is not None, new_data_date=new_date, validation_status="NOT_VALIDATED")
    return run_short_write(save)
