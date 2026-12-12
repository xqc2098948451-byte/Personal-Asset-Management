"""Encode local paths for read-only SQLite file URIs."""
import os
from urllib.parse import quote


def sqlite_uri_path(path):
    # Windows extended drive paths otherwise become an invalid file://? authority.
    value = path.as_posix()
    if os.name == 'nt' and value.startswith('//?/') and value[5:7] == ':/':
        value = value[4:]
    return quote(value, safe='/:')
