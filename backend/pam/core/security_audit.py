"""Structured security events with a closed schema."""

from datetime import datetime, timezone
import json
import logging

from django.utils.crypto import salted_hmac


logger = logging.getLogger("pam.audit")
EVENTS = frozenset({
    "auth_login_failed", "auth_login_succeeded", "auth_logout", "account_issued",
    "account_reissued", "account_disabled", "account_note_updated", "account_enabled",
    "account_reset_issued", "account_reset_completed", "account_deleted",
    "manual_commit", "history_correction_committed", "purchase_notice_override_committed",
})
ROLES = frozenset({"OWNER", "ACCOUNT_ADMIN", "INVESTOR", "ANONYMOUS"})


def safe_role(role):
    return role if type(role) is str and role in ROLES else "ANONYMOUS"


def audit_event(event, *, actor_role, subject_id=None, status):
    if type(event) is not str or event not in EVENTS:
        raise ValueError("Unknown audit event.")
    if type(status) is not int or not 200 <= status <= 599:
        raise ValueError("Invalid audit status.")
    row = dict(event=event, timestamp=datetime.now(timezone.utc).isoformat(),
               actor_role=safe_role(actor_role), outcome="FAILED" if status >= 400 else "SUCCEEDED",
               status=status)
    if type(subject_id) is int and 0 < subject_id < 2**63:
        row["subject_id"] = salted_hmac("pam.audit.subject", str(subject_id), algorithm="sha256").hexdigest()[:16]
    logger.info(json.dumps(row, separators=(",", ":")))
