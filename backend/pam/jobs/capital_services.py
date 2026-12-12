"""Shared configuration for the periodic capital worker and its health check."""
import os


def fmsa_configured():
    return bool(os.getenv('PAM_FMSA_BASE_URL') or os.getenv('PAM_FMSA_TOKEN'))
