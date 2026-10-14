"""SOURCE-05 assessment-only diagnostics. Never admits or retains any body.

Rule matching preserves the immutable wave2 detector, including its broad
heuristics. Only the first short-circuit trigger is described. Input names,
values and paths remain in memory; a new secret path-HMAC key is generated
for each invocation and is never returned, logged or persisted.
"""
from decimal import Decimal, DecimalException
import hashlib
import hmac
import json
import re
import secrets


VERSION = 'S05-SENSITIVE-DIAGNOSTICS-v2-ASSESSMENT-ONLY'
LIMIT = 2 * 1024 * 1024
_MAX_SUBJECT = 2048
_MAX_SCAN_WORK = 8_388_608
_KEY_WORDS = (
    'account', 'acct', 'cookie', 'token', 'session', 'password', 'passwd',
    'secret', 'auth', 'credential', 'customer', 'client', 'user', 'login',
    'identitycard', 'mobile', 'telephone', 'email', 'privatekey',
)
_VALUE_PATTERNS = (
    r'\bBearer\s+\S+', r'\bBasic\s+[A-Za-z0-9+/=]+',
    r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}',
    r'(?:account|password|cookie|token|session|authorization)\s*[:=]',
    r'\b\d{16,19}\b', r'eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+',
)
_KEY = re.compile('|'.join(f'(?P<K{i:02}>{p})' for i, p in enumerate(_KEY_WORDS, 1)), re.I)
_VALUE = re.compile('|'.join(f'(?P<V{i:02}>{p})' for i, p in enumerate(_VALUE_PATTERNS, 1)), re.I)
_VALUE_CATEGORIES = (
    'TOKEN_PATTERN', 'CREDENTIAL_PATTERN', 'EMAIL_PATTERN',
    'CREDENTIAL_ASSIGNMENT', 'LONG_DIGIT_PATTERN', 'TOKEN_PATTERN',
)


def _parse(body):
    text = body.decode('utf-8', errors='strict')
    depth, quoted, escaped = 0, False, False
    for char in text:
        if quoted:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in '[{':
            depth += 1
            if depth > 32:
                raise ValueError('depth')
        elif char in ']}':
            depth -= 1

    def pairs(items):
        value = {}
        for key, item in items:
            if key in value:
                raise ValueError('duplicate')
            value[key] = item
        return value

    def invalid(_):
        raise ValueError('nonfinite')

    value = json.loads(text, object_pairs_hook=pairs, parse_float=Decimal, parse_constant=invalid)
    if type(value) is not dict:
        raise ValueError('root')
    return value


def _type(value):
    return {str: 'STRING', int: 'INTEGER', Decimal: 'DECIMAL', bool: 'BOOLEAN',
            dict: 'OBJECT', list: 'ARRAY', type(None): 'NULL'}[type(value)]


def _length_bucket(length):
    for ceiling, label in ((0, '0'), (8, '1_8'), (32, '9_32'), (128, '33_128'),
                           (1024, '129_1024')):
        if length <= ceiling:
            return label
    return 'OVER_1024'


def _trigger(match, subject, associated, path, key):
    rule = match.lastgroup
    # Typed tokens distinguish object members from array steps. Array offsets
    # are normalized; neither the tokens nor the secret leave this function.
    normalized = json.dumps(path, ensure_ascii=True, separators=(',', ':')).encode('ascii')
    return {
        'rule_id': rule,
        'category': 'FIELD_NAME_HEURISTIC' if rule.startswith('K') else _VALUE_CATEGORIES[int(rule[1:]) - 1],
        'subject_type': 'STRING',
        'associated_value_type': _type(associated),
        'subject_length_bucket': _length_bucket(len(subject)),
        'path_hmac_sha256': hmac.new(key, normalized, hashlib.sha256).hexdigest(),
        'depth': len(path),
        'occurrence_count': 1,
        'coverage': 'FIRST_SHORT_CIRCUIT_TRIGGER_ONLY',
    }


class _ScanBudget(Exception):
    pass


def _match(pattern, subject, budget):
    # The legacy email search can restart at every position. Bound quadratic
    # work before each actually visited subject without changing its regex.
    length = len(subject)
    cost = max(1, length) ** 2
    if length > _MAX_SUBJECT or cost > budget[0]:
        raise _ScanBudget
    budget[0] -= cost
    return pattern.search(subject)


def _first(value, path, key, budget):
    if type(value) is dict:
        for name, item in value.items():
            child = path + [('member', name)]
            match = _match(_KEY, name, budget)
            if match:
                return _trigger(match, name, item, child, key)
            found = _first(item, child, key, budget)
            if found is not None:
                return found
    elif type(value) is list:
        for item in value:
            found = _first(item, path + [('array', '*')], key, budget)
            if found is not None:
                return found
    elif type(value) is str:
        match = _match(_VALUE, value, budget)
        if match:
            return _trigger(match, value, value, path, key)
    return None


def diagnose_complete(body, mime, *, complete):
    """Return only closed metadata; sensitive=False is never evidence admission.

    No schema is admitted here. Malformed, truncated, oversized or incorrectly
    typed input is not scanned. There is no network, file writer or logger.
    """
    if type(body) is not bytes or type(mime) is not str or type(complete) is not bool:
        raise TypeError('Exact bounded bytes, MIME and completion state are required')
    result = {'diagnostic_version': VERSION, 'body_admission': False,
              'body_retention': 'NOT_RETAINED', 'source_status': 'NOT_PASS',
              'sensitive': None, 'first_trigger': None}
    if len(body) > LIMIT:
        result['reason'] = 'SIZE_LIMIT'
        return result
    if not complete:
        result['reason'] = 'TRUNCATED'
        return result
    if not re.fullmatch(r'application/json(?:\s*;\s*charset\s*=\s*(?:utf-8|"utf-8"))?', mime.strip(), re.I):
        result['reason'] = 'MIME_REJECTED'
        return result
    try:
        value = _parse(body)
    except (ValueError, UnicodeError, RecursionError, OverflowError, DecimalException):
        result['reason'] = 'JSON_INVALID'
        return result
    key = secrets.token_bytes(32)
    try:
        trigger = _first(value, [], key, [_MAX_SCAN_WORK])
    except _ScanBudget:
        result['reason'] = 'SCAN_BUDGET_EXCEEDED'
        return result
    result.update(sensitive=trigger is not None, first_trigger=trigger,
                  reason='SENSITIVE_CONTENT' if trigger else 'NO_LEGACY_TRIGGER_NOT_ADMITTED')
    return result
