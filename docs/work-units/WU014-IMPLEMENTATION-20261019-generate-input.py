"""Offline reproducible recipe. Never changes any accepted SOURCE02 input."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'backend'))
from pam.market.adapters.fund_universe import _build_accepted, _canonical


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    data = _build_accepted(ROOT)
    encoded = (_canonical(data)+'\n').encode('utf-8')
    path = ROOT/'backend/pam/market/data/source02-v1.json'
    if args.check:
        if _canonical(json.loads(path.read_bytes())) != _canonical(data):
            raise SystemExit('Packaged SOURCE02 data is stale.')
    else:
        path.write_bytes(encoded)
    print(json.dumps(dict(canonical_sha256=sha256(_canonical(data).encode()).hexdigest(),
        bytes=len(encoded), members=len(data['members']), artifacts=len(data['artifacts']),
        acceptance=data['acceptance']), sort_keys=True))


if __name__ == '__main__':
    main()
