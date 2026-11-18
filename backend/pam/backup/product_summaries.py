"""Re-derive financial summary fields from archived EID originals, offline."""
from collections import defaultdict
from datetime import date, timedelta
from hashlib import sha256
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from .restore import RestoreInvalid


def _https(url):
    return 'https://' + url.removeprefix('http://') if url.startswith('http://') else url


class _SnapshotOriginals:
    def __init__(self, evidence, attempt, cutoff, read_body):
        self.evidence = evidence
        self.attempt = attempt
        self.cutoff = cutoff
        self.read_body = read_body

    def catalog_body(self, request, *, digest=None):
        own, shared = set(), set()
        for item in self.evidence.get(('catalog', request.url), ()):
            if item.captured_at > self.cutoff:
                continue
            if item.attempt_id == self.attempt.pk and item.captured_at >= self.attempt.claimed_at:
                own.add(item.body_id)
            elif (item.attempt_id != self.attempt.pk and self.attempt.slot_at is not None
                  and item.attempt.slot_at == self.attempt.slot_at and item.captured_at <= self.attempt.claimed_at):
                shared.add(item.body_id)
        if digest is None:
            candidates = own or shared
            if len(candidates) != 1:
                raise ValueError('Product summary catalog capture is missing or ambiguous.')
            digest = next(iter(candidates))
        elif digest not in own | shared:
            raise ValueError('Exact product summary catalog original missing.')
        return self.read_body(digest)

    def document_body(self, url, digest):
        if not any(item.body_id == digest and item.captured_at <= self.cutoff
                   for item in self.evidence.get(('document', _https(url)), ())):
            raise ValueError('Exact product summary document original missing.')
        return self.read_body(digest)


def _summary_row(snapshot, originals, parent, verified_on):
    from pam.market.eid_product_summaries import catalog_page
    from pam.market.eid_product_transport import ProductSummaryRequest

    payload = snapshot.payload
    hashes = payload.get('catalog_sha256s', [payload.get('catalog_sha256')])
    if (type(hashes) is not list or not 1 <= len(hashes) <= 20
            or any(type(digest) is not str for digest in hashes)
            or 'catalog_sha256' in payload and payload['catalog_sha256'] != hashes[0]):
        raise ValueError('Product summary catalog identities differ.')
    rows = []
    total = None
    for index, digest in enumerate(hashes):
        offset = 20 * index
        request = ProductSummaryRequest('summary', parent, verified_on - timedelta(days=366), verified_on, offset)
        count, page = catalog_page(parent, originals.catalog_body(request, digest=digest), observed_on=verified_on)
        if (total is not None and (count != total or len(rows) >= total)) or (not page and offset < count):
            raise ValueError('Product summary catalog originals changed or are incomplete.')
        total = count
        rows.extend(page)
    if len(rows) != total or len({row['uploadInfoId'] for row in rows}) != total:
        raise ValueError('Product summary catalog originals are incomplete.')
    identity = parse_qs(urlsplit(snapshot.document.request_url).query)['instanceid'][0]
    matching = [row for row in rows if str(row['uploadInfoId']) == identity]
    if (len(matching) != 1 or matching[0]['reportSendDate'] != payload['publication_date']
            or matching[0]['reportName'] != payload['title']):
        raise ValueError('Exact product summary document catalog binding missing.')
    return matching[0]


def _replay_supplement(snapshot, expected, originals, verified_on, texts, verified_supplements):
    from pam.market.fund_fee_supplement import supplement
    from pam.market.fund_prospectus_pdf import extract_prospectus

    proof = snapshot.payload.get('subscription_evidence')
    if proof is None and snapshot.payload.get('subscription_reason') != 'EID_SUMMARY_PROSPECTUS_NOT_DISCLOSED':
        return
    if expected.get('subscription'):
        raise ValueError('Product summary supplement requires a missing subscription clause.')

    key = None
    if proof is not None:
        if (type(proof) is not dict or set(proof) != {'source_url', 'body_sha256', 'publication_date', 'title', 'method'}
                or proof['method'] != 'EXPLICIT_PROSPECTUS_ZERO_V1'
                or any(type(value) is not str for value in proof.values())):
            raise ValueError('Product summary supplement proof differs.')
        key = (snapshot.code, snapshot.document.body_id, snapshot.payload['publication_date'],
               snapshot.payload['title'], tuple(sorted(proof.items())))
        earlier = verified_supplements.get(key)
        # A scheduled collection can reuse the exact previously accepted summary and supplement.
        if originals.attempt.slot_at is not None and earlier and earlier[0] < snapshot.observed_at:
            expected.update(earlier[1])
            return

    class ArchiveClient:
        def get(self, request, *, guard):
            if request.kind == 'prospectus':
                return SimpleNamespace(body=originals.catalog_body(request))
            if proof is None or _https(proof['source_url']) != request.url:
                raise ValueError('Latest product summary supplement document differs.')
            return SimpleNamespace(body=originals.document_body(request.url, proof['body_sha256']))

    def extract(body):
        digest = sha256(body).hexdigest()
        if digest not in texts:
            texts[digest] = extract_prospectus(body)
        return texts[digest]

    supplement(expected, client=ArchiveClient(), guard=lambda: None, observed_on=verified_on, extract=extract)
    if proof is not None:
        if expected.get('subscription_evidence') != proof:
            raise ValueError('Product summary supplement proof differs from the original.')
        verified_supplements.setdefault(key, (snapshot.observed_at, {field: expected[field] for field in
            ('subscription', 'subscription_reason', 'subscription_evidence')}))


def validate_originals(objects, read_body):
    from pam.market.eid_product_summaries import parse_summary
    from pam.market.fund_announcements import extract_pdf
    from pam.market.confirmed_funds import catalog

    evidence = defaultdict(list)
    checked = set()
    texts, prospectus_texts, verified_supplements = {}, {}, {}
    published = defaultdict(list)
    try:
        for item in objects['market_fundproductsummaryevidence'].values():
            if item.body_id not in checked:
                if sha256(read_body(item.body_id)).hexdigest() != item.body_id:
                    raise ValueError('Original hash differs.')
                checked.add(item.body_id)
            evidence[item.kind, _https(item.request_url)].append(item)
        for result in objects.get('market_fundproductsummaryresult', {}).values():
            if result.status == 'SUCCEEDED' and result.reason == 'EID_SUMMARY_PUBLISHED':
                published[result.snapshot_id].append(result.attempt)
        for snapshot in sorted(objects['market_fundproductsummarysnapshot'].values(), key=lambda row: row.observed_at):
            payload = snapshot.payload
            attempts = published[snapshot.pk]
            if len(attempts) != 1:
                raise ValueError('Product summary publication attempt is missing or ambiguous.')
            verified_on = date.fromisoformat(payload['verified_on'])
            attempt = attempts[0]
            if attempt.code != snapshot.code or attempt.local_date != verified_on or attempt.claimed_at > snapshot.observed_at:
                raise ValueError('Product summary publication attempt binding differs.')
            originals = _SnapshotOriginals(evidence, attempt, snapshot.observed_at, read_body)
            parent = catalog()['shares'].get(snapshot.code, {}).get('parent_code', snapshot.code)
            row = _summary_row(snapshot, originals, parent, verified_on)
            if snapshot.document.captured_at > snapshot.observed_at:
                raise ValueError('Product summary document capture follows its publication.')
            digest = snapshot.document.body_id
            if digest not in texts:
                texts[digest] = extract_pdf(originals.document_body(snapshot.document.request_url, digest))
            expected = parse_summary(snapshot.code, texts[digest], row=row, body_sha256=digest)
            _replay_supplement(snapshot, expected, originals, verified_on, prospectus_texts, verified_supplements)
            if any(payload.get(key) != value for key, value in expected.items()):
                raise ValueError('Parsed financial fields differ from original.')
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, ArithmeticError) as exc:
        raise RestoreInvalid('MARKET_LATEST product summary original differs.') from exc
