"""Regression for the November 7 backup-time storage scan timeout."""
import configparser
from pathlib import Path


def test_storage_scan_has_fourfold_wall_time_without_relaxing_capacity_protection():
    server = Path(__file__).resolve().parents[3] / 'ops/server'
    unit = configparser.ConfigParser(interpolation=None)
    unit.read(server / 'pam-storage-guard.service.in')
    # Observed CPUQuota=5% consumed 2.257 CPU seconds before 45s termination.
    # Keep existing resource/OnFailure boundaries; allow a longer scan to finish.
    assert unit['Service']['TimeoutStartSec'] == '180s'
    assert unit['Service']['CPUQuota'] == '5%'
    assert unit['Service']['TasksMax'] == '8'
    assert unit['Unit']['OnFailure'] == 'pam-test-expiry.service'
    assert unit['Service']['KillMode'] == 'control-group'
