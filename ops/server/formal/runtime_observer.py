"""Persist the formal runtime sample and alert on unhealthy observations."""

import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path

from ops.server.formal_runtime_observer import FORMAL_UNITS, STORAGE_GUARD, record_history, sample, write_receipt


def alert_reasons(row):
    reasons = [f'unit_not_active:{name}' for name in FORMAL_UNITS if row['units'].get(name) != 'active']
    if row['storage_guard'] != 'active':
        reasons.append(f'unit_not_active:{STORAGE_GUARD}')
    if row.get('stop_requested') is True:
        reasons.append('collection_stop_requested')
    if row['https_reachable'] is False:
        reasons.append('https_unreachable')
    if row['tls_not_after'] is not None:
        remaining = datetime.fromisoformat(row['tls_not_after']) - datetime.fromisoformat(row['sampled_at'])
        if remaining <= timedelta(days=7):
            reasons.append('tls_expired' if remaining <= timedelta(0) else 'tls_expiring')
    for resource, free_key in (('memory', 'memory_available_bytes'), ('disk', 'disk_free_bytes')):
        total, free = row[f'{resource}_total_bytes'], row[free_key]
        if total and free is not None and 4 * free <= total:
            reasons.append(f'{resource}_usage_high')
    return reasons


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origin', required=True)
    parser.add_argument('--data-root', type=Path, required=True)
    parser.add_argument('--receipt-root', type=Path, required=True)
    args = parser.parse_args()
    row = sample(args.origin, args.data_root, args.receipt_root)
    reasons = alert_reasons(row)
    if reasons:
        print(json.dumps(dict(event='formal_observer_alert', reasons=reasons, sampled_at=row['sampled_at']),
                         separators=(',', ':')), flush=True)
    write_receipt(args.receipt_root, row)
    record_history(args.receipt_root, row)


if __name__ == '__main__':
    main()
