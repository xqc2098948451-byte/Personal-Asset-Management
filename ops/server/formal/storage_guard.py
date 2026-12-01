"""Latch the formal market collection stop when disk capacity is unsafe."""

import argparse
import os
from pathlib import Path
import shutil

from ops.server.formal_runtime_observer import require_private_root


MINIMUM_FREE_BYTES = 10 * 1024**3
STOP_MARKER = 'STOP_REQUESTED'


def enforce_floor(data_root, operations_root):
    require_private_root(operations_root)
    if min(shutil.disk_usage(path).free for path in (data_root, operations_root / 'collection-data')) >= MINIMUM_FREE_BYTES:
        return
    try:
        fd = os.open(operations_root / STOP_MARKER, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return
    os.close(fd)
    print('Formal market collection stopped: less than 10 GiB available.', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', type=Path, required=True)
    parser.add_argument('--operations-root', type=Path, required=True)
    args = parser.parse_args()
    enforce_floor(args.data_root, args.operations_root)


if __name__ == '__main__':
    main()
