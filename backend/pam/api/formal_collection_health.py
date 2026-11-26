"""Read the formal market schedule and its own per-source collection evidence."""

from datetime import datetime

from django.core.exceptions import ValidationError
from django.db import DatabaseError

from pam.jobs.collection_schedule import JOB_LANES
from pam.jobs.formal_collection_scope import JOBS
from pam.market.collection_reports import read_collection_reports
from pam.market.fund_product_summary_scope import enabled as summaries_enabled

from .collection_lane_health import read_lanes
from .fund_product_summary_health import product_summary_health


def _reports(profile):
    reports = {}
    if (profile.data_root / 'source-collection').exists():
        for source in ('SOURCE01', 'SOURCE02', 'SOURCE04', 'SOURCE05', 'SOURCE06'):
            try:
                reports.update(read_collection_reports(profile, sources=(source,)))
            except (OSError, ValueError, KeyError, TypeError, ValidationError, DatabaseError):
                # An unavailable source receipt must not hide the other lanes.
                continue
    return reports


def _fee_items(at, active_from):
    if not summaries_enabled():
        return ()
    try:
        return tuple(item for item in product_summary_health(at=at)['items']
                     if item['last_attempt_at'] and datetime.fromisoformat(item['last_attempt_at']) >= active_from)
    except (OSError, ValueError, KeyError, TypeError, ValidationError, DatabaseError):
        return ()


def read_formal_collection_lanes(profile, *, at):
    """The 23 shared-market rows draw from the 16 admitted formal job identities."""
    with profile.policy_context():
        return read_lanes(profile, at=at, job_lanes={key: lane for key, lane in JOB_LANES.items() if key in JOBS},
                          active_from=profile.active_from, reports=_reports(profile),
                          fee_items=_fee_items(at, profile.active_from))
