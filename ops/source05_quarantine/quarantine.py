"""UDR-008 private assessment only. Never admits a body to production."""
from collections import Counter
import ctypes
from ctypes import wintypes
from decimal import Decimal
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess

ROOT = Path(os.environ['LOCALAPPDATA']) / 'PAM-Private-Quarantine'
DESTINATION = ROOT / 'source05-udr008-once-20261014'
LIMIT = 2 * 1024 * 1024
ACL_SCRIPT = Path(__file__).with_name('private_acl.ps1')
KEY_WORDS = ('account', 'acct', 'cookie', 'token', 'session', 'password', 'passwd',
             'secret', 'auth', 'credential', 'customer', 'client', 'user', 'login',
             'identitycard', 'mobile', 'telephone', 'email', 'privatekey')
VALUE_PATTERNS = (r'\bBearer\s+\S+', r'\bBasic\s+[A-Za-z0-9+/=]+',
                  r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}',
                  r'(?:account|password|cookie|token|session|authorization)\s*[:=]',
                  r'\b\d{16,19}\b', r'eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+')

class Reject(Exception):
    """Closed local failure; never include upstream names or values."""

def checked_path(path):
    path = Path(os.path.abspath(path))
    if path != ROOT and ROOT not in path.parents:
        raise Reject('PRIVATE_ROOT_REQUIRED')
    for item in (*reversed(path.parents), path):
        if not item.exists() and not item.is_symlink():
            continue
        info = item.lstat()
        if (stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400
                or (stat.S_ISREG(info.st_mode) and info.st_nlink != 1)):
            raise Reject('LINK_REJECTED')
    return path

def acl(mode, path):
    checked_path(path)
    result = subprocess.run(['pwsh', '-NoProfile', '-File', str(ACL_SCRIPT), mode, str(path)],
                            capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode != 0 or result.stdout.strip() != 'PRIVATE_ACL_OK':
        raise Reject('PRIVATE_ACL_REJECTED')

def initialize_private(path):
    path = checked_path(path)
    acl('initialize', ROOT)
    acl('initialize', path)
    verify_private(path)

def verify_private(path):
    path = checked_path(path)
    if not path.exists():
        raise Reject('PRIVATE_PATH_MISSING')
    acl('verify', ROOT)
    acl('verify', path)

def parse_strict(body):
    if type(body) is not bytes or len(body) > LIMIT:
        raise Reject('SIZE_REJECTED')
    try:
        text = body.decode('utf-8', errors='strict')
        depth = 0
        quoted = escaped = False
        for char in text:
            if quoted:
                if escaped: escaped = False
                elif char == '\\': escaped = True
                elif char == '"': quoted = False
            elif char == '"': quoted = True
            elif char in '[{':
                depth += 1
                if depth > 32: raise ValueError('DEPTH')
            elif char in ']}': depth -= 1
        def pairs(items):
            result = {}
            for key, item in items:
                if key in result: raise ValueError('DUPLICATE_KEY')
                result[key] = item
            return result
        def invalid(_): raise ValueError('NONFINITE')
        value = json.loads(text, object_pairs_hook=pairs, parse_float=Decimal, parse_constant=invalid)
        if type(value) is not dict: raise ValueError('ROOT')
        return value
    except (ValueError, UnicodeError, RecursionError, OverflowError):
        raise Reject('JSON_REJECTED') from None

def persist_provisional(body, mime, destination):
    if type(mime) is not str or re.fullmatch(
            r'application/json(?:\s*;\s*charset\s*=\s*(?:utf-8|"utf-8"))?\s*', mime, re.I) is None:
        raise Reject('MIME_REJECTED')
    parse_strict(body)
    destination = checked_path(destination)
    verify_private(destination)
    path = checked_path(destination / 'response.raw.json')
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_BINARY, 0o600)
    except FileExistsError:
        raise Reject('RAW_ALREADY_EXISTS') from None
    try:
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
        kernel.GetFileAttributesW.restype = wintypes.DWORD
        kernel.SetFileAttributesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD]
        kernel.SetFileAttributesW.restype = wintypes.BOOL
        flags = kernel.GetFileAttributesW(str(path))
        if flags == 0xFFFFFFFF or not kernel.SetFileAttributesW(str(path), flags | 0x2000):
            raise Reject('INDEX_ATTRIBUTE_REJECTED')
        verify_private(path)
        with os.fdopen(fd, 'wb', closefd=False) as file:
            file.write(body)
            file.flush()
            os.fsync(fd)
    finally:
        os.close(fd)
    verify_private(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != hashlib.sha256(body).hexdigest():
        raise Reject('RAW_HASH_MISMATCH')
    return {'sha256': digest, 'size': len(body), 'MIME': mime,
            'private_quarantine': True, 'BodyStore_admission': False,
            'sensitive_content_conclusion': 'PENDING_FULL_OFFLINE_INDEPENDENT_ANALYSIS'}

def kind(value):
    return {dict:'OBJECT', list:'ARRAY', str:'STRING', int:'INTEGER', Decimal:'DECIMAL',
            bool:'BOOLEAN', type(None):'NULL'}[type(value)]

def safe_field_name(name):
    if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_-]{0,127}', name) is None:
        return False
    if re.search(r'[0-9a-fA-F]{24,64}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}|[0-9]{16,19}', name):
        return False
    if len(name) >= 24:
        counts = Counter(name)
        bits = -sum((count/len(name))*math.log2(count/len(name)) for count in counts.values())
        if bits >= 4.2:
            return False
    return True


def inventory(value):
    objects, arrays, scalars = {}, {}, {}
    keys, values = Counter(), Counter()
    entropy, opaque = Counter(), Counter()
    unsafe = unscanned = nodes = 0
    def visit(item, path, depth):
        nonlocal nodes, unsafe, unscanned
        nodes += 1
        if nodes > 200000 or depth > 32:
            raise Reject('ANALYSIS_BUDGET')
        item_kind = kind(item)
        if type(item) is dict:
            row = objects.setdefault(path, {'observations':0, 'fields':{}, 'unique_field_sets':[]})
            row['observations'] += 1
            field_set = []
            for name, child in item.items():
                safe = safe_field_name(name)
                if not safe:
                    unsafe += 1
                    label = '<REDACTED_KEY_' + str(unsafe) + '>'
                else:
                    label = name
                child_path = path + '.' + label
                field_set.append(label)
                field = row['fields'].setdefault(label, {'present':0, 'types':set()})
                field['present'] += 1
                field['types'].add(kind(child))
                if len(name) > 2048:
                    unscanned += 1
                else:
                    for index, word in enumerate(KEY_WORDS,1):
                        if word.lower() in name.lower(): keys[(child_path, f'K{index:02}')] += 1
                visit(child, child_path, depth+1)
            fields = sorted(field_set)
            if fields not in row['unique_field_sets']:
                if len(row['unique_field_sets']) >= 128: raise Reject('FIELDSET_BUDGET')
                row['unique_field_sets'].append(fields)
        elif type(item) is list:
            array = arrays.setdefault(path, {'observations':0, 'sizes':set(), 'item_types':set()})
            array['observations'] += 1
            array['sizes'].add(len(item))
            if len(item) > 10000: raise Reject('ARRAY_BUDGET')
            for child in item:
                array['item_types'].add(kind(child))
                visit(child, path+'[]', depth+1)
        else:
            field = scalars.setdefault(path, {'types':set(), 'observations':0, 'null_count':0,
                                              'string_lengths':set()})
            field['types'].add(item_kind)
            field['observations'] += 1
            field['null_count'] += item is None
            if type(item) is str:
                field['string_lengths'].add(len(item))
                if len(item) > 2048:
                    unscanned += 1
                    return
                for index, pattern in enumerate(VALUE_PATTERNS,1):
                    if re.search(pattern, item, re.I): values[(path, f'V{index:02}')] += 1
                if len(item) >= 24:
                    counts = Counter(item)
                    bits = -sum((count/len(item))*math.log2(count/len(item)) for count in counts.values())
                    if bits >= 4.2: entropy[path] += 1
                if re.fullmatch(r'[0-9a-fA-F]{24,64}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}', item):
                    opaque[path] += 1
    visit(value, '$', 0)
    for row in objects.values():
        for field in row['fields'].values():
            field['types'] = sorted(field['types'])
            field['required_observed'] = field['present'] == row['observations']
            field['nullable_observed'] = 'NULL' in field['types']
    for row in arrays.values():
        row['sizes'] = sorted(row['sizes'])
        row['item_types'] = sorted(row['item_types'])
    for row in scalars.values():
        row['types'] = sorted(row['types'])
        lengths = row.pop('string_lengths')
        row['string_length_bounds_observed'] = [min(lengths), max(lengths)] if lengths else None
    def hits(counter):
        return [{'path':path,'rule':rule,'occurrences':count} for (path,rule),count in sorted(counter.items())]
    return {'objects':objects,'arrays':arrays,'scalars':scalars,'node_count':nodes,
            'key_heuristic_hits':hits(keys),'value_pattern_hits':hits(values),
            'high_entropy_string_counts':dict(entropy),'opaque_identifier_like_counts':dict(opaque),
            'unsafe_key_names_redacted':unsafe,'unscanned_long_subjects':unscanned,
            'scan_complete':unscanned == 0 and unsafe == 0,'sensitive_conclusion':'REQUIRES_INDEPENDENT_CONTEXTUAL_REVIEW',
            'no_scalar_values_published':True}

def schema_from_inventory(report):
    if not report['scan_complete'] or report['unsafe_key_names_redacted']:
        raise Reject('SCHEMA_EVIDENCE_INCOMPLETE')
    return {'schema_version':'S05-REAL-STRUCTURAL-CANDIDATE-v1-NOT-ADMITTED',
            'objects':report['objects'],'arrays':report['arrays'],'scalars':report['scalars'],
            'unknown_field_policy':'REJECT','production_admission':False,
            'observation_is_not_proof_of_all_future_optional_nullable_variants':True}

def validate_shape(value, schema):
    def check(item,path,depth):
        if depth > 32: return False
        item_kind = kind(item)
        if type(item) is dict:
            row = schema['objects'].get(path)
            if row is None or set(item)-set(row['fields']): return False
            if any(f['required_observed'] and k not in item for k,f in row['fields'].items()): return False
            return all(kind(v) in row['fields'][k]['types'] and check(v,path+'.'+k,depth+1) for k,v in item.items())
        if type(item) is list:
            row = schema['arrays'].get(path)
            return row is not None and len(item) <= 10000 and all(
                kind(v) in row['item_types'] and check(v,path+'[]',depth+1) for v in item)
        row = schema['scalars'].get(path)
        if row is None or item_kind not in row['types']: return False
        bounds = row['string_length_bounds_observed']
        return type(item) is not str or (bounds is not None and len(item) <= bounds[1])
    try:
        return schema['unknown_field_policy'] == 'REJECT' and check(value,'$',0)
    except (KeyError, TypeError, ValueError, RecursionError):
        return False

def destroy_raw(destination, expected_sha256):
    path = checked_path(Path(destination)/'response.raw.json')
    verify_private(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected_sha256:
        raise Reject('DESTRUCTION_HASH_MISMATCH')
    kernel = ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,
                                  wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    kernel.WriteFile.argtypes = [wintypes.HANDLE,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD),ctypes.c_void_p]
    kernel.WriteFile.restype = wintypes.BOOL
    kernel.FlushFileBuffers.argtypes = [wintypes.HANDLE]; kernel.FlushFileBuffers.restype = wintypes.BOOL
    kernel.ReadFile.argtypes = [wintypes.HANDLE,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD),ctypes.c_void_p]
    kernel.ReadFile.restype = wintypes.BOOL
    kernel.SetFilePointerEx.argtypes = [wintypes.HANDLE,ctypes.c_longlong,ctypes.POINTER(ctypes.c_longlong),wintypes.DWORD]
    kernel.SetFilePointerEx.restype = wintypes.BOOL
    kernel.GetFinalPathNameByHandleW.argtypes = [wintypes.HANDLE,wintypes.LPWSTR,wintypes.DWORD,wintypes.DWORD]
    kernel.GetFinalPathNameByHandleW.restype = wintypes.DWORD
    kernel.SetFileInformationByHandle.argtypes = [wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD]
    kernel.SetFileInformationByHandle.restype = wintypes.BOOL
    parent_handle = kernel.CreateFileW(str(path.parent),0x80,3,None,3,0x02200000,None)
    if parent_handle == ctypes.c_void_p(-1).value: raise Reject('DESTRUCTION_PARENT_OPEN_FAILED')
    parent_name = ctypes.create_unicode_buffer(32768)
    parent_count = kernel.GetFinalPathNameByHandleW(parent_handle,parent_name,len(parent_name),0)
    if not parent_count or parent_count >= len(parent_name):
        kernel.CloseHandle(parent_handle)
        raise Reject('DESTRUCTION_PARENT_PATH_FAILED')
    expected_native = parent_name.value.rstrip('\\') + '\\response.raw.json'
    handle = kernel.CreateFileW(str(path),0xC0010000,0,None,3,0x80200000,None)
    if handle == ctypes.c_void_p(-1).value:
        kernel.CloseHandle(parent_handle)
        raise Reject('DESTRUCTION_EXCLUSIVE_OPEN_FAILED')
    try:
        # ACL-protected namespace, exclusive handle, no reparse/hardlink; no recursive operation.
        final_name = ctypes.create_unicode_buffer(32768)
        count = kernel.GetFinalPathNameByHandleW(handle,final_name,len(final_name),0)
        if not count or count >= len(final_name) or final_name.value.casefold() != expected_native.casefold():
            raise Reject('DESTRUCTION_HANDLE_PATH_MISMATCH')
        size = path.stat().st_size
        if size > LIMIT: raise Reject('DESTRUCTION_SIZE_REJECTED')
        actual = hashlib.sha256()
        read_total = 0
        while True:
            buffer = ctypes.create_string_buffer(65536)
            received = wintypes.DWORD()
            if not kernel.ReadFile(handle,buffer,len(buffer),ctypes.byref(received),None):
                raise Reject('DESTRUCTION_READ_FAILED')
            if not received.value: break
            read_total += received.value
            if read_total > LIMIT: raise Reject('DESTRUCTION_SIZE_REJECTED')
            actual.update(buffer.raw[:received.value])
        if read_total != size or actual.hexdigest() != expected_sha256:
            raise Reject('DESTRUCTION_EXCLUSIVE_HASH_MISMATCH')
        if not kernel.SetFilePointerEx(handle,0,None,0): raise Reject('DESTRUCTION_SEEK_FAILED')
        remaining = size
        while remaining:
            block = os.urandom(min(65536,remaining))
            buffer = ctypes.create_string_buffer(block)
            written = wintypes.DWORD()
            if not kernel.WriteFile(handle,buffer,len(block),ctypes.byref(written),None) or written.value != len(block):
                raise Reject('DESTRUCTION_WRITE_FAILED')
            remaining -= len(block)
        if not kernel.FlushFileBuffers(handle): raise Reject('DESTRUCTION_FLUSH_FAILED')
        disposition = wintypes.BOOL(True)
        if not kernel.SetFileInformationByHandle(handle,4,ctypes.byref(disposition),ctypes.sizeof(disposition)):
            raise Reject('DESTRUCTION_DISPOSITION_FAILED')
    finally:
        kernel.CloseHandle(handle)
        kernel.CloseHandle(parent_handle)
    if path.exists(): raise Reject('DESTRUCTION_FILE_STILL_PRESENT')
    return 'OPERATIONALLY_DESTROYED'
