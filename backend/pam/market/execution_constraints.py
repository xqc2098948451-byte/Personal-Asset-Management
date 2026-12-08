"""Pure execution explanation; strategy, holdings and current DCA are never written."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from zoneinfo import ZoneInfo

from pam.market.purchase_constraints import PurchaseConstraintFact
from pam.risk.rules import DataStatus, ExecutionState


@dataclass(frozen=True)
class ExecutionConstraintResult:
    execution_status: str
    feasible: bool | None
    reason: str
    data_status: DataStatus
    constraint_status: str | None = None
    limit: Decimal | None = None
    effective_date: date | None = None
    source_date: date | None = None
    source_id: str | None = None
    source_url: str | None = None
    revisions: tuple[str, ...] = ()
    conditional: bool = False
    channel: str | None = None
    scope: str | None = None
    aggregation_codes: tuple[str, ...] = ()


def within_purchase_limit(amount, limit, inclusive):
    """Include the exact limit by default when the boundary is unverified."""
    if amount == limit:
        return True if inclusive is None else inclusive
    return amount < limit


def evaluate_purchase_constraint(facts, *, share_code, share_class, currency, channel, scope,
                                 assessment_date, planned_amount=None, source_ok=True,
                                 data_status=DataStatus.FRESH):
    if (type(facts) is not tuple or len(facts) > 1024 or type(assessment_date) is not date
            or type(source_ok) is not bool or not isinstance(data_status, DataStatus)):
        raise ValueError('Explicit bounded dated evaluation context required.')
    if planned_amount is not None and (not isinstance(planned_amount, Decimal)
            or not planned_amount.is_finite() or planned_amount <= 0):
        raise ValueError('Current planned amount must be a positive finite Decimal.')
    matching = []
    for fact in facts:
        if not isinstance(fact, PurchaseConstraintFact):
            raise TypeError('Typed purchase constraint facts required.')
        fact.validate()
        if (fact.share_code, fact.share_class, fact.currency, fact.channel, fact.scope) == (
                share_code, share_class, currency, channel, scope):
            matching.append(fact)
    if not matching:
        return ExecutionConstraintResult('UNKNOWN', None, 'NO_EXACT_CURRENT_CONSTRAINT', DataStatus.MISSING)

    def result(state, feasible, reason, fact=None, status=None):
        return ExecutionConstraintResult(state, feasible, reason, status or data_status,
            fact.status if fact else None, fact.limit if fact else None,
            fact.effective_date if fact else None, fact.source_date if fact else None,
            fact.source_id if fact else None, fact.source_url if fact else None,
            (fact.revision,) if fact else (),
            conditional=state == ExecutionState.CONSTRAINED.value and feasible is True,
            channel=fact.channel if fact else None, scope=fact.scope if fact else None,
            aggregation_codes=fact.aggregation_codes if fact else ())

    if any(f.effective_date is None for f in matching):
        return result('UNKNOWN', None, 'EFFECTIVE_DATE_UNKNOWN', next(f for f in matching if f.effective_date is None))
    current = [f for f in matching if f.effective_date <= assessment_date
               and (f.source_date is None or f.source_date <= assessment_date)]
    if not current:
        return result('UNKNOWN', None, 'NO_EFFECTIVE_CURRENT_CONSTRAINT', status=DataStatus.MISSING)
    by_revision = {}
    for fact in current:
        if fact.revision in by_revision and fact != by_revision[fact.revision]:
            return result('UNKNOWN', None, 'REVISION_CONTENT_CONFLICT', status=DataStatus.CONFLICT)
        by_revision[fact.revision] = fact
    superseded = set()
    for fact in current:
        if fact.event_kind in {'RESUMPTION','CORRECTION'} and not fact.supersedes:
            return result('UNKNOWN', None, 'REVISION_LINEAGE_NOT_PROVEN', status=DataStatus.CONFLICT)
        for ref in fact.supersedes:
            previous = by_revision.get(ref)
            if (previous is None or fact.event_kind not in {'RESUMPTION','CORRECTION'}
                    or fact.effective_date < previous.effective_date or fact.source_date is None
                    or previous.source_date is not None and fact.source_date < previous.source_date
                    or fact.event_kind == 'RESUMPTION' and previous.status != 'SUSPENDED'):
                return result('UNKNOWN', None, 'REVISION_LINEAGE_NOT_PROVEN', status=DataStatus.CONFLICT)
            superseded.add(ref)
    heads = [f for f in by_revision.values() if f.revision not in superseded]
    if not heads:
        return result('UNKNOWN', None, 'REVISION_LINEAGE_CONFLICT', status=DataStatus.CONFLICT)
    newest = max(f.effective_date for f in heads)
    latest = [f for f in heads if f.effective_date == newest]
    signatures = {(f.status, f.limit, f.limit_unit, f.threshold_inclusive, f.aggregation_codes) for f in latest}
    if len(signatures) != 1:
        return result('UNKNOWN', None, 'CURRENT_OFFICIAL_CONFLICT', status=DataStatus.CONFLICT)
    chosen = sorted(latest, key=lambda f: f.revision)[0]
    if chosen.status != 'SUSPENDED' and any(f.status == 'SUSPENDED' for f in heads):
        return result('UNKNOWN', None, 'SUSPENSION_NOT_EXPLICITLY_SUPERSEDED', status=DataStatus.CONFLICT)
    if data_status == DataStatus.CONFLICT:
        return result('UNKNOWN', None, 'SOURCE_DATA_CONFLICT', chosen, DataStatus.CONFLICT)
    if (not source_ok or data_status != DataStatus.FRESH
            or chosen.checked_at.astimezone(ZoneInfo('Asia/Shanghai')).date() < assessment_date):
        return result('UNKNOWN', None, 'SOURCE_CHECK_FAILED_STALE_FALLBACK', chosen, DataStatus.STALE)
    if chosen.status == 'UNKNOWN':
        return result('UNKNOWN', None, 'CURRENT_CONSTRAINT_UNKNOWN', chosen)
    if chosen.status == 'SUSPENDED':
        return result(ExecutionState.SUSPENDED.value, False, 'CURRENT_OFFICIAL_SUSPENSION', chosen)
    if chosen.status == 'OPEN':
        return result(ExecutionState.NORMAL.value, True, 'NO_BLOCKING_CURRENT_RESTRICTION', chosen)
    if chosen.limit_unit is None:
        return result(ExecutionState.CONSTRAINED.value, None, 'LIMIT_UNIT_UNKNOWN', chosen)
    if planned_amount is None:
        return result(ExecutionState.CONSTRAINED.value, True, 'POSITIVE_PURCHASE_LIMIT', chosen)
    allowed = within_purchase_limit(planned_amount, chosen.limit, chosen.threshold_inclusive)
    if allowed is False:
        return result(ExecutionState.CONSTRAINED.value, False, 'PLAN_EXCEEDS_PURCHASE_LIMIT', chosen)
    if allowed is None:
        return result(ExecutionState.CONSTRAINED.value, None, 'LIMIT_BOUNDARY_NOT_PROVEN', chosen)
    return result(ExecutionState.CONSTRAINED.value, True, 'PLAN_WITHIN_LIMIT_SUBJECT_TO_AGGREGATION', chosen)
