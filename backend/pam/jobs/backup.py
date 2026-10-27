"""Explicit, operator-configured local backup job handler.

This module does not register a schedule or start a backup by importing it.
"""

from pam.backup.package import create_local_backup
from pam.market.evidence import BodyStore

from .scheduler import JobOutcome, _check_context


def local_backup_handler(store: BodyStore, package_root, *, owner):
    """Bind controlled storage before a scheduler explicitly registers this handler."""
    if not isinstance(store, BodyStore):
        raise TypeError("An operator-configured BodyStore is required.")

    def run(context):
        _check_context(context)
        create_local_backup(store, package_root, owner=owner)
        _check_context(context)
        return JobOutcome(True)

    return run
