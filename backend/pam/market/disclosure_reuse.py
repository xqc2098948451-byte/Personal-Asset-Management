"""Share exact public originals while each collection job owns its publication."""
from contextlib import contextmanager
from datetime import datetime, timedelta
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from time import monotonic, sleep, time

from pam.config.trial_lifecycle import atomic_private_bytes
from pam.core.values import require_utc, utc_now
from pam.jobs.collection_pdf_admission import _process_lock
from .eid_transport import MAX_BYTES
from .evidence import BodyStore
from .fund_announcements import MAX_TEXT, extract_pdf
from .http import PublicResponse


def cache_root(store):
    return store.root.parent / 'fund-disclosure-reuse-v1'


def _lock_path(root, kind, identity):
    return root / ('.lock-' + kind + '-' + identity[:2])


@contextmanager
def _locked(root, key, guard):
    BodyStore._check_components(root)
    root.mkdir(mode=0o700, exist_ok=True, parents=True)
    info = root.stat()
    if os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o077):
        raise ValueError('FUND_RETURN_REUSE_DIRECTORY')
    kind, _, identity = key.partition('/')
    path = _lock_path(root, kind, identity)
    deadline = monotonic() + 45
    while True:
        guard()
        BodyStore._check_components(path)
        with _process_lock(path) as lock:
            if lock is not None:
                guard()
                yield
                return
        if monotonic() >= deadline:
            raise ValueError('FUND_RETURN_REUSE_LOCK_TIMEOUT')
        sleep(0.05)


def _read(path, limit):
    BodyStore._check_components(path)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if (not stat.S_ISREG(info.st_mode) or info.st_size > limit
            or os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o077)):
        raise ValueError('FUND_RETURN_REUSE_FILE')
    with path.open('rb') as stream:
        return stream.read(limit + 1)


def _framed(metadata, body=b''):
    return json.dumps(metadata, separators=(',', ':')).encode() + b'\n' + body


def _unframe(raw):
    header, _, body = raw.partition(b'\n')
    if len(header) > 4096:
        raise ValueError('FUND_RETURN_REUSE_FRAME')
    return json.loads(header), body


@lru_cache(maxsize=1)
def _extractor_identity():
    from importlib.metadata import version
    worker = Path(__file__).with_name('fund_pdf_worker.py').read_bytes()
    return sha256(worker + version('pypdf').encode()).digest()


def _expire(root, guard):
    now = time()
    marker = root / '.last-expiry'
    if marker.exists() and now - marker.stat().st_mtime < 86400:
        return
    with _locked(root, 'expiry/all', guard):
        if marker.exists() and now - marker.stat().st_mtime < 86400:
            return
        for path in root.iterdir():
            temporary = path.name.startswith('.')
            name = path.name[1:-8] if temporary else path.name
            entry = re.fullmatch(r'(fee|detail)-([0-9a-f]{64})(?:-[0-7])?', name)
            if entry is None:
                continue
            kind, identity = entry.groups()
            age = 90 * 86400 if kind == 'fee' and not temporary else 86400
            try:
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode) or now - info.st_mtime <= age:
                    continue
                lock_path = _lock_path(root, 'fee-text' if kind == 'fee' else 'detail', identity)
                BodyStore._check_components(lock_path)
                with _process_lock(lock_path) as lock:
                    if lock is not None and path.lstat() == info:
                        path.unlink()
            except FileNotFoundError:
                continue
        atomic_private_bytes(marker, b'')


def fee_text(root, body, *, extract=extract_pdf, guard=lambda: None):
    # Include both the deployed extraction worker and its library version.
    _expire(root, guard)
    identity = sha256(_extractor_identity() + body).hexdigest()
    path = root / ('fee-' + identity)
    with _locked(root, 'fee-text/' + identity, guard):
        try:
            raw = _read(path, MAX_TEXT * 4 + 4096)
            if raw is not None:
                metadata, data = _unframe(raw)
                text = data.decode()
                if metadata == [identity, sha256(data).hexdigest()] and text.strip() and len(text) <= MAX_TEXT:
                    return text
        except (ValueError, UnicodeError):
            pass
        text = extract(body)
        guard()
        data = text.encode()
        if text.strip() and len(text) <= MAX_TEXT:
            atomic_private_bytes(path, _framed([identity, sha256(data).hexdigest()], data))
        return text


def canonical_document(url):
    from .fund_return_store import source_kind
    if source_kind(url) != 'DOMESTIC':
        raise ValueError('FUND_RETURN_REUSE_DOCUMENT_URL')
    return url.replace('https://', 'http://', 1)


def document_urls(url):
    url = canonical_document(url)
    return (url, url.replace('http://', 'https://', 1))


def fee_document_lock(store, url, guard):
    identity = sha256(canonical_document(url).encode()).hexdigest()
    return _locked(cache_root(store), 'fee-document/' + identity, guard)


def archived_fee_pdf(store, url, *, at, readable=None):
    from .fund_product_summary_models import FundProductSummaryEvidence
    from .fund_return_models import FundReturnEvidence

    urls = document_urls(url)
    rows = {}
    for query in (FundProductSummaryEvidence.objects.filter(kind='document'), FundReturnEvidence.objects.all()):
        matches = query.filter(request_url__in=urls, captured_at__lte=at, body__availability='PRESENT')
        for source in matches.select_related('body').order_by('captured_at', 'pk').iterator():
            previous = rows.get(source.body_id)
            if previous is None or source.captured_at < previous.captured_at:
                rows[source.body_id] = source
    result = None
    for source in rows.values():
        body = store.read(source.body_id)
        if not body.startswith(b'%PDF-') or readable is not None and not readable(body):
            continue
        if result is not None:
            raise ValueError('FUND_RETURN_IMMUTABLE_PDF_CONFLICT')
        result = (source, body)
    return result


def archive_shared_fee(store, url, shared, *, write_guard):
    from .fund_return_store import archive_evidence

    original, body = shared
    original.clean()
    evidence = archive_evidence(body=body, url=url, captured_at=original.captured_at,
                                store=store, write_guard=write_guard)
    return evidence, body


def capture_slot_detail(store, slot, url, *, fetch, guard, clock):
    """Return the shared response and whether this caller executed the fetch."""
    sent = False

    def tracked_fetch():
        nonlocal sent
        sent = True
        return fetch()

    response = slot_detail(store, slot, url, fetch=tracked_fetch, guard=guard, clock=clock)
    return response, sent


def slot_detail(store, slot, url, *, fetch, guard, clock=utc_now):
    """Share one capture per exact EID parent URL and canonical schedule slot."""
    from .fund_return_store import source_kind
    if source_kind(url) != 'CATALOG':
        raise ValueError('FUND_RETURN_DETAIL_REQUEST_BINDING')
    require_utc(slot)
    root = cache_root(store)
    _expire(root, guard)
    identity = sha256(url.encode()).hexdigest()
    # Legal detail windows finish inside an hour. Keep two hours of buckets.
    bucket = int(slot.timestamp()) // 900 % 8
    path = root / f'detail-{identity}-{bucket}'
    with _locked(root, 'detail/' + identity, guard):
        now = clock()
        if not slot <= now < slot + timedelta(hours=1):
            raise ValueError('FUND_RETURN_DETAIL_SLOT')
        raw = _read(path, MAX_BYTES + 4096)
        if raw is not None:
            metadata, body = _unframe(raw)
            saved_slot = datetime.fromisoformat(metadata['slot'])
            if saved_slot == slot:
                if 'captured_at' not in metadata:
                    raise ValueError('FUND_RETURN_DETAIL_FETCH_FAILED')
                captured_at = datetime.fromisoformat(metadata['captured_at'])
                if (metadata['url'] != url or not slot <= captured_at <= now
                        or not 0 < len(body) <= MAX_BYTES or metadata['mime'] not in ('text/html', 'text/plain')
                        or sha256(body).hexdigest() != metadata['sha256']):
                    raise ValueError('FUND_RETURN_DETAIL_REUSE_BINDING')
                return PublicResponse(body, {'content-type': metadata['mime']}, url, captured_at)
            if saved_slot > slot:
                raise ValueError('FUND_RETURN_DETAIL_SLOT')
        metadata = {'slot': slot.isoformat()}
        atomic_private_bytes(path, _framed(metadata))
        response = fetch()
        guard()
        mime = response.headers['content-type'].partition(';')[0].strip().lower()
        if (response.url != url or not now <= response.fetched_at <= clock()
                or mime not in ('text/html', 'text/plain') or type(response.body) is not bytes
                or not 0 < len(response.body) <= MAX_BYTES):
            raise ValueError('FUND_RETURN_DETAIL_RESPONSE_BINDING')
        metadata.update(url=url, mime=mime, captured_at=response.fetched_at.isoformat(),
                        sha256=sha256(response.body).hexdigest())
        atomic_private_bytes(path, _framed(metadata, response.body))
        return response
