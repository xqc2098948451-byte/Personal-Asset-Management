"""Explicit web-only read extension; frozen production settings remain the base."""
from pam.config.production import *  # noqa: F403

ROOT_URLCONF = 'bond_public_urls'
