"""Exact public share identities and bounded regulator requests for notice monitoring."""

from dataclasses import dataclass
from datetime import date
from functools import lru_cache
import json
import re

from .eid_transport import EIDRequest, FC_PATH, PREFIX


FUND_CODE = re.compile(r'[0-9]{6}')
DOCUMENT_ID = re.compile(r'[1-9][0-9]{0,8}')
PAGE_SIZE = 20
MAX_CATALOGUE_ROWS = 400


@lru_cache(maxsize=1)
def universe():
    from .confirmed_funds import catalog as us_catalog
    from .dividend_live_nav import catalog as dividend_catalog
    from .gold_catalog import catalog as gold_catalog

    result, seen, identifiers = {}, set(), set()
    for collection, pool in ((us_catalog(), 'US_EQUITY'), (dividend_catalog(), 'DIVIDEND'),
                             (gold_catalog(), 'GOLD')):
        for code, entry in collection['parents'].items():
            identity = str(entry.get('eid_fund_id') or entry.get('fund_id'))
            shares = {share_code: share['share_class'] for share_code, share in collection['shares'].items()
                      if share['parent_code'] == code and share.get('currency', 'CNY') == 'CNY'}
            if (not FUND_CODE.fullmatch(code) or not DOCUMENT_ID.fullmatch(identity) or not shares
                    or code in result or identity in identifiers or seen.intersection(shares)):
                raise ValueError('PURCHASE_MONITOR_UNIVERSE_IDENTITY')
            result[code] = dict(fund_id=identity, shares=shares, pool=pool)
            identifiers.add(identity)
            seen.update(shares)
    return result


@dataclass(frozen=True)
class MonitorEIDRequest(EIDRequest):
    def __post_init__(self):
        if self.code not in universe() or self.kind not in ('document', 'fc'):
            raise ValueError('PURCHASE_MONITOR_REQUEST_SCOPE')
        if self.kind == 'document':
            if (self.start is not None or self.end is not None or type(self.offset) is not int
                    or not DOCUMENT_ID.fullmatch(str(self.offset))):
                raise ValueError('PURCHASE_MONITOR_DOCUMENT_IDENTITY')
        elif (type(self.start) is not date or type(self.end) is not date
              or not 0 <= (self.end - self.start).days <= 366 or type(self.offset) is not int
              or not 0 <= self.offset < MAX_CATALOGUE_ROWS or self.offset % PAGE_SIZE):
            raise ValueError('PURCHASE_MONITOR_CATALOGUE_WINDOW')

    @classmethod
    def document(cls, parent, identity):
        if type(identity) is not str or not DOCUMENT_ID.fullmatch(identity):
            raise ValueError('PURCHASE_MONITOR_DOCUMENT_IDENTITY')
        return cls('document', parent, offset=int(identity))

    @property
    def path(self):
        return PREFIX + 'instance_show_pdf_id.do' if self.kind == 'document' else FC_PATH

    @property
    def query(self):
        return f'instanceid={self.offset}' if self.kind == 'document' else super().query


def validate_catalogue(parent, rows, *, observed_on):
    identity = universe().get(parent)
    if identity is None or type(rows) is not list or len(rows) > PAGE_SIZE or type(observed_on) is not date:
        raise ValueError('PURCHASE_MONITOR_CATALOGUE_IDENTITY')
    ids = set()
    for row in rows:
        if type(row) is not dict:
            raise ValueError('PURCHASE_MONITOR_CATALOGUE_IDENTITY')
        doc = str(row.get('uploadInfoId'))
        title = row.get('reportName')
        published = row.get('reportSendDate')
        if (row.get('fundCode') != parent or str(row.get('fundId')) != identity['fund_id']
                or not DOCUMENT_ID.fullmatch(doc) or doc in ids or type(title) is not str
                or not 0 < len(title.strip()) < 2048 or row.get('tableName') not in ('PDF', 'HTML')
                or type(published) is not str or date.fromisoformat(published) > observed_on):
            raise ValueError('PURCHASE_MONITOR_CATALOGUE_IDENTITY')
        ids.add(doc)
    return rows


def catalogue_page(request, body, *, observed_on):
    if not isinstance(request, MonitorEIDRequest) or request.kind != 'fc' or request.end > observed_on:
        raise ValueError('PURCHASE_MONITOR_CATALOGUE_WINDOW')
    total, rows = decode_catalogue(body)
    validate_catalogue(request.code, rows, observed_on=observed_on)
    if (request.offset > total or len(rows) != min(PAGE_SIZE, total - request.offset)
            or any(not request.start <= date.fromisoformat(row['reportSendDate']) <= request.end for row in rows)):
        raise ValueError('PURCHASE_MONITOR_CATALOGUE_PAGE')
    return total, rows


def decode_catalogue(body):
    def unique_keys(items):
        value = dict(items)
        if len(value) != len(items):
            raise ValueError('PURCHASE_MONITOR_DUPLICATE_CATALOGUE_KEY')
        return value

    raw = json.loads(body, object_pairs_hook=unique_keys)
    if type(raw) is not dict or raw.get('success') is False:
        raise ValueError('PURCHASE_MONITOR_CATALOGUE_PAGE')
    total, visible, rows = raw.get('iTotalRecords'), raw.get('iTotalDisplayRecords'), raw.get('aaData')
    if (type(total) is not int or type(visible) is not int or visible != total or not 0 <= total <= MAX_CATALOGUE_ROWS
            or type(rows) is not list or len(rows) > min(PAGE_SIZE, total)):
        raise ValueError('PURCHASE_MONITOR_CATALOGUE_PAGE')
    return total, rows
