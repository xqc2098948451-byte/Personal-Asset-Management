"""Read-only, dated research candidates outside the sealed live fund pool."""
from datetime import date
from decimal import Decimal
from hashlib import sha256
from importlib.resources import files
import json
import re


def research_snapshot():
    root = files('pam.market').joinpath('data')
    scope_raw = root.joinpath('dividend-research-scope-v1.json').read_bytes()
    snapshot_raw = root.joinpath('dividend-research-snapshot-v1.json').read_bytes()
    scope, snapshot = json.loads(scope_raw), json.loads(snapshot_raw)
    if (scope['schema_version'] != 1 or len(scope['methods']) != 24 or len(scope['leads']) != 74
            or snapshot['schema_version'] != 1 or snapshot['scope_sha256'] != sha256(scope_raw).hexdigest()):
        raise ValueError('DIVIDEND_RESEARCH_SCOPE_MISMATCH')
    day = date.fromisoformat(snapshot['observed_on'])
    methods = {row['index_code']: row for row in scope['methods']}
    leads = {row['parent_code']: row for row in scope['leads']}
    if len(methods) != 24 or len(leads) != 74 or len(snapshot['records']) > 74:
        raise ValueError('DIVIDEND_RESEARCH_CATALOG_SHAPE')
    seen, shares = set(), set()
    for record in snapshot['records']:
        parent = record['parent_code']
        if (parent in seen or parent not in leads or record['index_code'] != leads[parent]['index_code']
                or record['eid_fund_id'] != leads[parent]['eid_fund_id']):
            raise ValueError('DIVIDEND_RESEARCH_PARENT_IDENTITY')
        seen.add(parent)
        if record['status'] not in ('UNVERIFIED', 'DETAIL_VERIFIED', 'COLLECTED'):
            raise ValueError('DIVIDEND_RESEARCH_STATUS')
        documents = {}
        for evidence in record['evidence']:
            if (not re.fullmatch(r'[0-9a-f]{64}', evidence['sha256'])
                    or not evidence['url'].startswith('http://eid.csrc.gov.cn/fund/disclose/')):
                raise ValueError('DIVIDEND_RESEARCH_EVIDENCE')
            if evidence['kind'] == 'summary_document':
                documents[evidence['sha256']] = evidence['url']
        for share in record['shares']:
            code = share['code']
            if code in shares or not re.fullmatch(r'[0-9]{6}', code) or not share['share_name']:
                raise ValueError('DIVIDEND_RESEARCH_SHARE_IDENTITY')
            shares.add(code)
            nav = share.get('nav')
            if nav is not None and (date.fromisoformat(nav['as_of_date']) > day
                                    or Decimal(nav['unit_nav']) <= 0):
                raise ValueError('DIVIDEND_RESEARCH_NAV')
            fee = share.get('fee')
            if fee is not None:
                rate = fee['comprehensive_rate']
                if (documents.get(fee['document_sha256']) != fee['document_url']
                        or date.fromisoformat(fee['publication_date']) > day
                        or rate is not None and (not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', rate)
                                                 or not Decimal('0') <= Decimal(rate) <= Decimal('100'))):
                    raise ValueError('DIVIDEND_RESEARCH_FEE')
    return dict(schema_version='dividend-research-v1', observed_on=day.isoformat(),
                screening_date=scope['screened_on'], candidate_leads=74,
                collected_leads=len(snapshot['records']), methods=list(methods.values()),
                records=snapshot['records'], scope_sha256=snapshot['scope_sha256'],
                source='中国证监会基金电子披露网站',
                purpose='RESEARCH_ONLY_NOT_PURCHASE_OR_VALUATION_INPUT')


def live_research_snapshot():
    """Attach accepted current NAV without changing the dated research evidence."""
    from dataclasses import asdict
    from django.core.exceptions import ValidationError
    from .dividend_live_nav import OVERLAP, resolve_contract
    from .fund_live_nav import resolve_live_nav_contract
    from .models import MarketSource
    from .observations import select_latest

    result = research_snapshot()
    result['purpose'] = 'RESEARCH_CANDIDATES_WITH_ACCEPTED_NAV_INPUT'
    for record in result['records']:
        for share in record['shares']:
            code = share['code']
            contract = resolve_live_nav_contract(code) if code in OVERLAP else resolve_contract(code)
            live = dict(status='MISSING', unit_nav=None, as_of_date=None, observation_id=None)
            source = MarketSource.objects.filter(identifier=contract.spec.identifier,
                version=contract.spec.version).first()
            if source is not None:
                expected = asdict(contract.spec)
                expected['paths'], expected['mime_types'] = list(expected['paths']), list(expected['mime_types'])
                if source.spec != expected:
                    live['status'] = 'UNVERIFIED'
                else:
                    selection = select_latest(source.pk, contract.key)
                    live['status'] = selection.status
                    if selection.status == 'ACCEPTED':
                        row = selection.rows[0]
                        try:
                            row.clean()
                            live.update(unit_nav=row.payload['unit_nav'],
                                as_of_date=row.as_of_date.isoformat(), observation_id=str(row.pk))
                        except (ValidationError, ValueError, TypeError, KeyError):
                            live['status'] = 'UNVERIFIED'
            share['live_nav'] = live
    return result
