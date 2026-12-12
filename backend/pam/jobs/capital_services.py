"""Shared configuration for the periodic capital worker and its health check."""
import os

from pam.core.email_alerts import safe_enqueue
from pam.market.fmsa_sync import sync_fmsa


def refresh_fmsa(**kwargs):
    try:
        snapshot = sync_fmsa(**kwargs)
    except Exception:
        safe_enqueue('fmsa', 'system')
        raise
    if snapshot is None:
        safe_enqueue('fmsa', 'system')
    return snapshot


def fmsa_configured():
    return bool(os.getenv('PAM_FMSA_BASE_URL') or os.getenv('PAM_FMSA_TOKEN'))
