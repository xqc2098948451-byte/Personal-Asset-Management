"""Current public fund data is versioned separately from the static v1 freeze."""
from datetime import date
import re
from urllib.parse import parse_qs, urljoin, urlsplit

from .eid_transport import HOST, MAX_BYTES, _HTML
from .fund_announcements import CURRENT_PARSER_VERSION, DUAL_CHANNEL_PARSER_VERSION, PARSER_VERSION as LEGACY_ANNOUNCEMENT_PARSER
from .fund_live_nav import parse_detail_bindings
from .fund_metadata_fields import MANAGER_PARSER_VERSION, manager_name

PARSER_VERSION = 'EID_FUND_DISCLOSURE_V2'


def parse_metadata(parent, body, *, legacy_replay=False, legacy_manager=False, legacy_parent_name=False):
    from .confirmed_funds import catalog
    data = catalog()
    if parent not in data['parents'] or type(body) is not bytes or len(body) > MAX_BYTES:
        raise ValueError('Bounded fixed-parent metadata required.')
    tree = _HTML(body).root
    fields = {}
    for node in tree.walk():
        key = node.attrs.get('id', '')
        # Owner stopped direct-sales eligibility collection. Keep only the
        # identity fields this product projection actually consumes.
        if (key.startswith('sp_') if legacy_replay else key in ('sp_fundCode','sp_fundName')):
            if key in fields: raise ValueError('Duplicate current metadata field.')
            fields[key] = node.text()
    if fields.get('sp_fundCode') != parent or not fields.get('sp_fundName'):
        raise ValueError('Exact current metadata identity/name missing.')
    if any(len(v) > 1024 for v in fields.values()):
        raise ValueError('Metadata field too long.')
    bindings = parse_detail_bindings(parent, body)
    shares = {}
    for code in data['parents'][parent]['share_codes']:
        row = data['shares'][code]; binding = bindings.get(code)
        if row['currency'] != 'CNY': continue
        title = binding['title'] if binding else None
        name = re.sub(r'^净值日报', '', title) if title else None
        name = re.sub(r'[\(（]' + code + r'[\)）]\s*更多\s*$', '', name).strip() if name else None
        parent_name = (not legacy_replay and not legacy_parent_name and not binding and code == parent
            and [c for c in data['parents'][parent]['share_codes'] if data['shares'][c]['currency']=='CNY'] == [code])
        if parent_name:
            name = fields['sp_fundName']
        shares[code] = dict(share_name=name, share_class=row['share_class'], currency=row['currency'],
            identity_basis='EXACT_CODE_CURRENT_DETAIL' if binding else 'EXACT_CODE_CURRENT_PARENT_NAME' if parent_name else 'FROZEN_LEGAL_IDENTITY',
            classification=binding['classification'] if binding else None)
    documents = {}
    for link in tree.walk():
        href = link.attrs.get('href', '')
        if link.tag != 'a' or 'instance_show_pdf_id.do' not in href: continue
        parsed = urlsplit(urljoin('http://' + HOST + '/fund/disclose/', href))
        query = parse_qs(parsed.query)
        if (parsed.scheme not in ('http', 'https') or parsed.netloc != HOST or parsed.fragment
                or parsed.path != '/fund/disclose/instance_show_pdf_id.do'
                or set(query) != {'instanceid'} or len(query['instanceid']) != 1
                or re.fullmatch('[1-9][0-9]*', query['instanceid'][0]) is None):
            raise ValueError('Only explicit official document identities accepted.')
        identity = query['instanceid'][0]; title = link.text()
        if not title or len(title) > 2048: raise ValueError('Document title missing/oversized.')
        item = dict(instance_id=identity, title=title, publication_date=None,
            source_url='http://' + HOST + parsed.path + '?instanceid=' + identity)
        if identity in documents and documents[identity] != item:
            raise ValueError('Conflicting document identity/title.')
        documents[identity] = item
    if len(documents) > 2048: raise ValueError('Current document list exceeds bound.')
    result = dict(schema_version=2, kind='FUND_METADATA', parent_code=parent,
        fund_id=data['parents'][parent]['fund_id'], fund_name=fields['sp_fundName'],
        manager_name=manager_name(body, legacy=legacy_manager),
        shares=shares, documents=[documents[k] for k in sorted(documents, key=int)],
        explicit_source_fields=fields)
    if legacy_replay:
        # Archive-local replay only: reproduce the saved pre-manager schema,
        # including original explicit fields. Live collection never uses this.
        result.pop('manager_name')
    elif not legacy_manager:
        result['manager_parser_version'] = MANAGER_PARSER_VERSION
    return result


def select_constraint_events(events, *, code, currency, on_date, channel='MANAGER_OWN_DIRECT'):
    """Select known-effective facts; a later fetch never makes a future rule current."""
    if type(on_date) is not date or type(events) not in (tuple, list):
        raise ValueError('Explicit business date and event sequence required.')
    candidates = []
    for event in events:
        if event['share_code'] != code or event['currency'] != currency: continue
        if event['channel'] not in (channel, 'ALL_CHANNELS', 'ALL_CHANNELS_INCLUDING_MANAGER_DIRECT'): continue
        effective = date.fromisoformat(event['effective_date']) if event.get('effective_date') else None
        source = date.fromisoformat(event['source_date']) if event.get('source_date') else None
        end = date.fromisoformat(event['end_date']) if event.get('end_date') else None
        if effective is None or source is None or effective > on_date or source > on_date: continue
        if end is not None and on_date > end: continue
        candidates.append(dict(event))
    removed = {r for e in candidates for r in e.get('supersedes', ())}
    # An effective dual-channel correction resolves the old parser blocker for
    # the same official document and publication day, even if the PDF was repackaged.
    corrected = {(e['source_url'], e['source_date']) for e in candidates
                 if e.get('parser_version') == DUAL_CHANNEL_PARSER_VERSION and e.get('supersedes')}
    removed.update(e['revision'] for e in candidates if e['status'] == 'UNKNOWN'
                   and e.get('parser_version') == LEGACY_ANNOUNCEMENT_PARSER
                   and (e.get('source_url'), e['source_date']) in corrected)
    corrected_now = {(e['source_url'], e['source_date']) for e in candidates
                     if e.get('parser_version') == CURRENT_PARSER_VERSION and e.get('supersedes')}
    removed.update(e['revision'] for e in candidates if e['status'] == 'UNKNOWN'
                   and e.get('parser_version') in (LEGACY_ANNOUNCEMENT_PARSER, DUAL_CHANNEL_PARSER_VERSION)
                   and (e.get('source_url'), e['source_date']) in corrected_now)
    candidates = [e for e in candidates if e['revision'] not in removed]
    if not candidates:
        return dict(status='UNKNOWN', reason='NO_KNOWN_EFFECTIVE_CONSTRAINT', share_code=code,
                    currency=currency, limit=None)
    unknown=[e for e in candidates if e['status']=='UNKNOWN']
    known=[e for e in candidates if e['status']!='UNKNOWN']
    if unknown and (not known or max(e['source_date']for e in unknown)>=max(e['source_date']for e in known)):
        newest=max(e['source_date']for e in unknown)
        candidates=[e for e in unknown if e['source_date']==newest]
    latest = max((e['effective_date'], e['source_date']) for e in candidates)
    candidates = [e for e in candidates if (e['effective_date'], e['source_date']) == latest]
    # An explicitly same-channel rule is narrower than a same-date all-channel rule.
    exact = [e for e in candidates if e['channel'] == channel]
    if exact: candidates = exact
    keys = ('status', 'limit', 'limit_unit', 'scope', 'end_date', 'threshold_inclusive', 'aggregation_codes')
    def semantic(e):
        return repr(tuple((k, e.get(k)) for k in keys))
    if len({semantic(e) for e in candidates}) > 1:
        return dict(status='UNKNOWN', reason='CONFLICTING_DISCLOSURES', share_code=code, currency=currency,
                    limit=None, conflicts=sorted(e['revision'] for e in candidates))
    return max(candidates, key=lambda e:e['revision'])
