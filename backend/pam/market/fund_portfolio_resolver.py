"""Discovery produces candidates only. PDF identity is mandatory even for a cached parent."""
from dataclasses import dataclass, replace
from datetime import date, timedelta
import json
import re
import unicodedata

from .eid_transport import _HTML
from .fund_portfolio_transport import (
    REPORT_TYPES, DocumentRequest, ProfileRequest, SearchRequest, check_code,
)


@dataclass(frozen=True)
class Candidate:
    parent_code: str
    report_type: str
    published: date
    document: DocumentRequest
    title: str


def profile_name(body):
    try:
        text = body.decode('utf-8')
    except UnicodeDecodeError:
        text = body.decode('gb18030')
    names = []
    for row in _HTML(text.encode()).root.walk():
        if row.tag != 'tr':
            continue
        cells = [re.sub(r'\s+', '', node.text()) for node in row.children
                 if getattr(node, 'tag', None) in ('th', 'td')]
        for index, label in enumerate(cells[:-1]):
            if label.rstrip('：:') == '基金全称':
                names.append(unicodedata.normalize('NFKC', cells[index + 1]))
    if len(names) != 1:
        raise ValueError('PORTFOLIO_PROFILE_IDENTITY')
    return re.sub(r'(?:\((?:人民币)?[A-Z]类?(?:份额)?\)|(?:人民币)?[A-Z]类(?:份额)?|(?<=[\u3400-\u9fff)])(?:人民币)?[A-Z])$',
                  '', names[0])


def _search(client, request):
    total = None
    seen = set()
    while True:
        data = json.loads(client.get(request))
        if type(data) is not dict:
            raise ValueError('PORTFOLIO_CATALOG')
        count, rows = data.get('iTotalRecords'), data.get('aaData')
        if (type(count) is not int or not 0 <= count <= 200 or type(rows) is not list
                or len(rows) != min(20, count - request.offset)
                or total is not None and total != count):
            raise ValueError('PORTFOLIO_CATALOG_SHAPE')
        total = count
        for row in rows:
            if type(row) is not dict:
                raise ValueError('PORTFOLIO_CATALOG_ROW')
            parent = row.get('fundCode')
            check_code(parent)
            kind = request.report_type
            title = row.get('reportName')
            identity = row.get('uploadInfoId')
            if (request.code and parent != request.code or type(identity) is not int
                    or identity in seen or row.get('tableName') != 'PDF'
                    or not re.fullmatch(kind + r'(?:[0-9]{3})?', str(row.get('reportCode')))
                    or type(title) is not str or len(title) > 512
                    or type(row.get('reportSendDate')) is not str):
                raise ValueError('PORTFOLIO_CATALOG_IDENTITY')
            published = date.fromisoformat(row['reportSendDate'])
            if not request.start <= published <= request.end:
                raise ValueError('PORTFOLIO_PUBLICATION_DATE')
            seen.add(identity)
            yield Candidate(parent, kind, published, DocumentRequest(str(identity)), title)
        if len(seen) == total:
            return
        request = replace(request, offset=request.offset + 20)


def discover_reports(client, share_code, *, observed_on, verified_parent=None):
    check_code(share_code)
    if verified_parent is not None:
        check_code(verified_parent)

    def search(**query):
        start = observed_on - timedelta(days=366)
        return [item for kind in REPORT_TYPES
                for item in _search(client, SearchRequest(kind, start, observed_on, **query))]

    candidates = search(code=verified_parent or share_code)
    if not candidates and verified_parent is None:
        name = profile_name(client.get(ProfileRequest(share_code)))
        if not name:
            raise ValueError('PORTFOLIO_EMPTY_NAME')
        candidates = search(name=name)
    if len({c.parent_code for c in candidates}) > 1:
        raise ValueError('PORTFOLIO_AMBIGUOUS_PARENT')
    return tuple(candidates)
