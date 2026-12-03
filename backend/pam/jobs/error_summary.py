"""Bounded troubleshooting text for the system health API."""
import re
from unicodedata import category as unicode_category
from urllib.error import HTTPError
from urllib.parse import unquote

import httpx


ERROR_SUMMARY_KEY = 'last_error_summary'
_URL = re.compile(r'(?i)(?:[a-z][a-z0-9+.-]*://|www\.)[^\s<>"“”，。；]+')
_PATH = re.compile(
    r"""(?i)["'“‘](?:[a-z]:[/\\]|[~/\\.]?[/\\]|[^"'“‘”’/\\]+[/\\])[^"'“‘”’]*["'”’]"""
    r"""|(?:[a-z]:[/\\]|(?<!\w)[~/\\.]?[/\\]|[\w.-]+[/\\](?=[\w.]))[^<>"'“”‘’，。；)\]}]*"""
)
_CREDENTIAL = re.compile(
    r'''(?ix)\b(?:authorization|proxy[-_]authorization|(?:set[-_])?cookie|connection[-_ ]?string'''
    r'''|(?:[\w.-]*[-_.])?(?:user(?:name)?|uid|password|passwd|pwd|secret|credentials?|session(?:[-_]?id)?'''
    r'''|(?:access[-_ ]?|refresh[-_ ]?|auth[-_ ]?)token|(?:api|access|private)[-_ ]?key(?:[-_]id)?'''
    r'''|client[-_ ]?secret|signature))["'”’]?\s*[:=：]\s*.*'''
    r'''|--(?:token|password|passwd|secret|api[-_]key)\s+.*'''
)
_TOKEN = re.compile(
    r'(?i)\b(?:bearer|basic)\s+\S+|(?<![\w@])[^@\s:]+:[^@\s]+@[^@\s]+'
    r'|\b(?:gh[pousr]_|github_pat_|sk[-_]|xox[baprs]-)[\w-]+|\b(?:AKIA|ASIA)[A-Z0-9]{16}\b'
    r'|\beyJ[\w-]+\.[\w-]+\.[\w-]+|\b[A-Za-z0-9_+/=-]{32,}(?!\w)'
)
_HTTP_STATUS = re.compile(
    r'\bHTTP(?:/\d(?:\.\d)?)?[\s_:=-]+(?:status[\s:=]+)?([45]\d\d)\b'
    r"|\b([45]\d\d)\s+(?:client|server)\s+error\b", re.IGNORECASE,
)
_TIMEOUT = re.compile(r'\b(?:timed out|timeout(?:error|exception)?|(?:read|connect|write|pool)timeout)\b', re.I)
_TRACEBACK = re.compile(r'(?i)\btraceback\b|^\s*File\s+["\x27].*,\s*line\s+\d+')
_CATEGORY = re.compile(r'[A-Z][A-Z0-9_]{0,31}')


def sanitize_error_summary(value, *, maximum=160):
    """Redact display text before truncating it. Discard traceback text entirely."""
    if not isinstance(value, str):
        return None
    if '%' in value:
        value = unquote(value)
    first_line = next((line for line in value.splitlines() if line.strip()), '')
    if _TRACEBACK.search(first_line):
        return None
    # Invisible formatting characters can split a credential label or path.
    line = ''.join(char for char in first_line.replace('\t', ' ') if unicode_category(char) not in ('Cc', 'Cf'))
    line = _CREDENTIAL.sub('[redacted]', line)
    line = _URL.sub('[redacted]', line)
    line = _PATH.sub('[redacted]', line)
    line = _TOKEN.sub('[redacted]', line)
    line = ' '.join(line.split()).strip(' :：-')
    return line[:maximum].rstrip() if line.replace('[redacted]', '').strip() else None


def failure_summary(error, category):
    """Use structured diagnostics and fixed messages for arbitrary exceptions."""
    for cause in (error, getattr(error, '__cause__', None)):
        if isinstance(cause, httpx.HTTPStatusError):
            status = cause.response.status_code
        elif isinstance(cause, HTTPError):
            status = cause.code
        else:
            status = None
        if type(status) is int and 400 <= status <= 599:
            return f'HTTP {status}'
        if isinstance(cause, (TimeoutError, httpx.TimeoutException)):
            return 'Request timed out'
        # Some adapters wrap transport failures as text. Only emit the
        # recognized status or timeout, never any part of the raw message.
        if cause is not None:
            message = cause if isinstance(cause, str) else (
                cause.args[0] if cause.args and isinstance(cause.args[0], str) else '')
            match = _HTTP_STATUS.search(message[:1024])
            if match:
                return f'HTTP {match[1] or match[2]}'
            if _TIMEOUT.search(message[:1024]):
                return 'Request timed out'
    match = _HTTP_STATUS.search(category)
    if match:
        return f'HTTP {match[1] or match[2]}'
    if category == 'TIMEOUT' or category.endswith('_TIMEOUT'):
        return 'Request timed out'
    return category if _CATEGORY.fullmatch(category) else None


def job_error_summary(run):
    if run and run.status == 'FAILED' and isinstance(run.checkpoint, dict):
        return sanitize_error_summary(run.checkpoint.get(ERROR_SUMMARY_KEY))
    return None
