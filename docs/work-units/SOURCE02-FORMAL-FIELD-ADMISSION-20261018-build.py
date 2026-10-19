"""Offline, field-scoped assessment over immutable accepted evidence. No runtime imports."""
import csv
import hashlib
import io
import json
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

D = Path(__file__).resolve().parent
ROOT = D.parent.parent
P = 'SOURCE02-FORMAL-FIELD-ADMISSION-20261018'
OLD = 'SOURCE02-CURRENT-USE-ADMISSION-20261018'
REG = 'SOURCE02-FORMAL-FIELD-SOURCE-REGISTRY-20261018'
POL = 'SOURCE-FIELD-FORMAL-ADMISSION-OWNER-POLICY-20261018'
FIELDS = ('LEGAL_IDENTITY', 'TARGET_INDEX', 'TARGET_ETF_RELATION', 'SHARE_CLASS',
          'CURRENCY', 'MANAGER_IDENTITY', 'DIRECT_SALES_ELIGIBILITY', 'PURCHASE_STATUS', 'PURCHASE_LIMIT')
ROLES = {'MANAGER_OWN_DIRECT_ELIGIBILITY': 'DIRECT_SALES_ELIGIBILITY',
         'CURRENT_PURCHASE_STATUS': 'PURCHASE_STATUS', 'CURRENT_PURCHASE_LIMIT': 'PURCHASE_LIMIT'}
FINAL = 'FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv'
TEXT_RECEIPTS = {}


def load(name):
    return json.loads((D / name).read_text(encoding='utf-8-sig'))


def rows(name):
    with (D / name).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(name, value):
    (D / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


def csvwrite(name, values):
    keys = list(dict.fromkeys(k for row in values for k in row)) or ['reason']
    with (D / name).open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, keys, lineterminator='\n')
        writer.writeheader()
        for row in values:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for k, v in row.items()})


def path_for(raw):
    if not raw:
        return None
    p = Path(raw)
    if p.is_absolute():
        # Resolve predecessor-local absolute evidence into this same immutable tree.
        marker = '/docs/work-units/'
        normalized = p.as_posix()
        if marker in normalized:
            p = D / normalized.split(marker, 1)[1]
    elif raw.replace('\\', '/').startswith('docs/work-units/'):
        p = ROOT / raw
    else:
        p = D / raw
    return p if p.is_file() and p.is_relative_to(D) else None


def norm(text):
    # [PDFPAGE<n>] is an upstream extractor annotation, not source text.
    text = re.sub(r'\[PDFPAGE\d+\]', '', text)
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', text))


def verified_artifact(path, expected):
    if not path or not expected:
        return False
    data = path.read_bytes()
    if digest(data) == expected:
        return True
    # Git checkout CRLF conversion affects text captures, never HTTP bodies.
    return path.name.endswith('.ax.txt') and digest(data.replace(b'\r\n', b'\n')) == expected


def safe_network_metadata(r):
    """Do not replicate legacy raw headers, cookies, tokens or error text."""
    return {k: r.get(k) for k in ('HTTP_status', 'http_status', 'status', 'content_type',
        'resolved_ips', 'public_dns_ips', 'peer_address', 'remote_address', 'method',
        'retries', 'retry_count', 'redirects_followed', 'financial_login', 'security_guard_bypass',
        'tls_verification', 'environment_proxy', 'cookies_reused', 'complete_response') if k in r}


def raw_text(path):
    if not path:
        return ''
    data = path.read_bytes()
    if digest(data) in TEXT_RECEIPTS:
        return TEXT_RECEIPTS[digest(data)]['text']
    if data.startswith(b'%PDF'):
        from pypdf import PdfReader
        return '\n'.join(p.extract_text() or '' for p in PdfReader(io.BytesIO(data)).pages)
    for enc in ('utf-8-sig', 'gb18030'):
        try:
            decoded = data.decode(enc)
            if '<html' in decoded.lower() or '<body' in decoded.lower():
                from bs4 import BeautifulSoup
                # Include source script text as well as the rendered static text;
                # exact quote matching uses the independently extracted visible text.
                return BeautifulSoup(decoded, 'html.parser').get_text('', strip=False) + '\nSOURCE_HTML\n' + decoded
            return decoded
        except UnicodeError:
            pass
    return ''


def normalized_value(row, field):
    if field == 'LEGAL_IDENTITY':
        return dict(parent_code=row['parent_code'], share_code=row['share_code'], official_name=row['official_share_name'])
    if field == 'TARGET_INDEX':
        return row['target_index']
    if field == 'TARGET_ETF_RELATION':
        return {'parent_code': row['parent_code'], 'target_index': row['target_index'],
                'legal_relation_ref': 'FUND-CURRENT-SHARE-VECTOR-R5-20261017.json#/parents/' + row['parent_code'] + '/current_target_index_evidence',
                'no_invented_etf_code': True}
    if field == 'SHARE_CLASS':
        return row['share_class']
    if field == 'CURRENCY':
        return dict(currency=row['currency'], currency_form=row['currency_form'])
    if field == 'MANAGER_IDENTITY':
        return row['manager_name']
    if field == 'DIRECT_SALES_ELIGIBILITY':
        return {k: row[k] for k in ('direct_sales_qualified', 'mainland_personal_eligible', 'manager_own_direct_eligible', 'direct_sales_provenance', 'direct_sales_decision_authority')}
    if field == 'PURCHASE_STATUS':
        return {k: row[k] for k in ('purchase_status', 'purchase_status_scope', 'eligibility', 'evidence_basis')}
    return {k: row[k] for k in ('purchase_limit_status', 'purchase_limit_amount', 'purchase_limit_currency', 'purchase_limit_scope', 'limit_scope_status', 'single_transaction_limit_rule', 'daily_cumulative_limit_rule')}


def main():
    final = rows(FINAL)
    members = {r['share_code']: r for r in final}
    assert len(final) == len(members) == 79
    assert len({r['parent_code'] for r in final}) == 23
    assert Counter(r['eligibility'] for r in final) == {'CURRENTLY_AVAILABLE': 29, 'TEMPORARY_CURRENT_EXCLUSION': 48, 'INELIGIBLE': 2}
    inventory = load(OLD + '-source-inventory.json')
    hosts = {r['official_host']: r for r in inventory}
    terms = {r['official_host']: r for r in load(OLD + '-assessment-records.json')['terms']}
    receipt_index = defaultdict(list)
    for file in sorted(D.glob('*-request-manifest.jsonl')):
        if file.name.startswith(P):
            continue
        for line in file.read_text(encoding='utf-8-sig').splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            url = r.get('url', r.get('URL', ''))
            status = r.get('HTTP_status', r.get('http_status', r.get('status')))
            raw = path_for(r.get('raw_path', r.get('body_path', '')))
            h = r.get('body_sha256') or r.get('body_hash') or r.get('sha256') or r.get('content_hash')
            if status != 200 or not raw or digest(raw.read_bytes()) != h:
                continue
            if any(r.get(k) is True for k in ('financial_login', 'security_guard_bypass', 'cookies_reused')):
                continue
            date = r.get('retrieved_at') or r.get('request_finished_at') or r.get('finished_at') or r.get('fetched_at_utc') or r.get('request_end') or r.get('started_at') or r.get('request_started_at') or r.get('request_start')
            if date and date[:10] >= '2026-10-17':
                receipt_index[(url, h)].append(dict(receipt_file=file.name, request_id=r.get('request_id'), network=safe_network_metadata(r),
                                                   raw_path=raw.relative_to(D).as_posix(), body_sha256=h, retrieved_at=date))
    # New captures have their own manifest and never overwrite accepted evidence.
    new_log = D / (P + '-current-fetch.jsonl')
    if new_log.exists():
        for line in new_log.read_text(encoding='utf-8').splitlines():
            r = json.loads(line)
            raw = path_for(r.get('raw_path', ''))
            if r.get('status') == 200 and raw and digest(raw.read_bytes()) == r.get('body_sha256') and not r.get('waf_indicator'):
                receipt_index[(r['url'], r['body_sha256'])].append(dict(receipt_file=new_log.name, request_id=r['request_id'], network=safe_network_metadata(r),
                    raw_path=raw.relative_to(D).as_posix(), body_sha256=r['body_sha256'], retrieved_at=r['retrieved_at']))
    evidence = {}
    for file in sorted(D.glob('*evidence.csv')):
        if file.name.startswith(('FUND-', 'SOURCE02')):
            for r in rows(file.name):
                if r.get('evidence_id'):
                    evidence[file.name + '#evidence_id=' + r['evidence_id']] = r
                    tp = path_for(r.get('text_path', ''))
                    rp = path_for(r.get('raw_path', ''))
                    th = r.get('text_sha256')
                    bh = r.get('body_sha256') or r.get('source_sha256')
                    if tp and rp and th and digest(tp.read_bytes()) == th and digest(rp.read_bytes()) == bh:
                        TEXT_RECEIPTS[bh] = dict(text=tp.read_text(encoding='utf-8-sig'), text_path=tp.relative_to(D).as_posix(),
                            text_sha256=th, evidence_ref=file.name+'#evidence_id='+r['evidence_id'])

    # Accepted structured evidence sometimes embeds the original HTTP receipt
    # while the original exploratory manifest remains outside the repository.
    # Reuse the accepted URL/status/date/hash metadata, never a rendered Owner image.
    embedded = list(evidence.items())
    parent_records = load('FUND-CURRENT-SHARE-VECTOR-R5-20261017.json')['parents']
    for parent, rec in parent_records.items():
        es = rec['evidence_refs'] + ([rec['current_target_index_evidence']] if isinstance(rec['current_target_index_evidence'], dict) else rec['current_target_index_evidence'])
        embedded.extend(('FUND-CURRENT-SHARE-VECTOR-R5-20261017.json#/parents/' + parent, e) for e in es)
    for ref, e in embedded:
        raw = path_for(e.get('raw_path', ''))
        h = e.get('body_sha256') or e.get('source_sha256') or e.get('retained_artifact_sha256', '')
        url = e.get('source_url') or e.get('official_url')
        date = e.get('retrieved_at')
        status = str(e.get('HTTP_status', e.get('http_status', '')))
        kind = str(e.get('source_type', e.get('evidence_kind', e.get('provenance', '')))).upper()
        if raw and url and status == '200' and date and date[:10] >= '2026-10-17' and 'OWNER' not in kind and digest(raw.read_bytes()) == h:
            receipt_index[(url, h)].append(dict(receipt_file=ref, request_id=e.get('request_id'),
                network=safe_network_metadata(e), raw_path=raw.relative_to(D).as_posix(), body_sha256=h, retrieved_at=date,
                metadata_limit='Original HTTP receipt fields embedded in accepted evidence; omitted DNS/TCP/TLS fields remain unknown.'))

    candidates = []
    browser_path = D / (P + '-browser-observations.json')
    if browser_path.exists():
        for e in load(browser_path.name):
            candidates.append(dict(url=e['url'], field=e['field_group'], codes=e['exact_codes'],
                evidence_ref=browser_path.name + '#' + e['request_id'], raw_path=e['raw_path'],
                body_sha256=e['artifact_sha256'], source_type='CURRENT_CODEX_NORMAL_BROWSER_RENDERED_EXACT_PAGE' if 'pdf_target_obtained' not in e else 'CURRENT_NORMAL_BROWSER_FAILED_PDF_TARGET',
                locator=e['recipe'], quote='', observation=dict(e, observed_value=json.dumps(e['extracted_fields'], ensure_ascii=False),
                    business_evidence=e['target_field_present']), retrieved_at=e['retrieved_at'],
                business_date=e['business_date'], semantics='CURRENT_RENDERED_EXACT_DIRECT_INSTITUTION_TABLE'))
    parents = load('FUND-CURRENT-SHARE-VECTOR-R5-20261017.json')['parents']
    # One current accepted legal document per parent. Exact code/name joins remain
    # explicit accepted inputs, not a new classification or a name-only inference.
    for parent, record in parents.items():
        es = record['current_target_index_evidence']
        es = es if isinstance(es, list) else [es]
        for e in es:
            for field in FIELDS[:6]:
                candidates.append(dict(url=e['source_url'], field=field, codes=record['current_operational_share_codes'],
                    evidence_ref='FUND-CURRENT-SHARE-VECTOR-R5-20261017.json#/parents/' + parent + '/current_target_index_evidence',
                    raw_path=e.get('raw_path', ''), body_sha256=e.get('body_sha256', ''),
                    source_type='ACCEPTED_OFFICIAL_LEGAL_RAW', locator=e.get('locator', ''),
                    quote=e.get('quote', ''), observation=e,
                    retrieved_at=e.get('retrieved_at'), business_date='LEGAL_DOCUMENT_EFFECTIVE_DATE_AS_RECORDED; NOT_FETCH_DATE',
                    semantics='ACCEPTED_R5_LEGAL_VECTOR_AND_TARGET_BINDING'))
    # The same already accepted manager-authored prospectus is a replacement
    # path for the explicit legal personal-direct grant, not for current status.
    gf = parents['270042']['current_target_index_evidence']
    gf_codes = parents['270042']['current_operational_share_codes']
    assert {(members[c]['share_class'],members[c]['currency']) for c in gf_codes} == {('A','CNY'),('C','CNY'),('F','CNY'),('A','USD'),('C','USD')}
    grant = '本公司网上直销系统（仅限个人客户）和直销中心（仅限机构客户）销售本基金'
    gf_clauses = [grant, '基金管理人网上交易系统', 'A类或C类基金份额的人民币份额',
                  'A类或C类基金份额的美元现汇份额', 'F类人民币基金份额']
    candidates.append(dict(url=gf['source_url'], field='DIRECT_SALES_ELIGIBILITY', codes=gf_codes,
        evidence_ref='FUND-CURRENT-SHARE-VECTOR-R5-20261017.json#/parents/270042/evidence_refs + frozen exact code/class/currency join',
        raw_path=gf['raw_path'], body_sha256=gf['body_sha256'], source_type='MANAGER_AUTHORED_OFFICIAL_FILED_PROSPECTUS',
        document_author=members[gf_codes[0]]['manager_name'], locator='Direct institutions paragraph (PDFPAGE54); subscription class/currency rules (PDFPAGE60-61); R5 exact five-code/class/currency join',
        quote=grant, required_literal_clauses=gf_clauses,
        observation=dict(observed_value=dict(personal_online_direct=True,institutional_counter_is_separate=True,
            exact_class_currency_forms={c:dict(share_class=members[c]['share_class'],currency=members[c]['currency']) for c in gf_codes},
            scope='STRUCTURAL_PERSONAL_MANAGER_DIRECT_QUALIFICATION_ONLY; NOT_CURRENT_STATUS_OR_LIMIT'),
            manager_authored_document=True), retrieved_at=gf['retrieved_at'],
        business_date='LEGAL_GRANT_AS_RECORDED; NOT_TRANSACTION_STATUS_DATE', semantics='EXPLICIT_MANAGER_PERSONAL_DIRECT_AND_FIVE_CLASS_CURRENCY_RULES'))
    # Separate, finite literal clauses avoid treating an overlong accepted quote
    # with an extraction-boundary mismatch as either proof or a false gap.
    ref_file = 'FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017-evidence.csv'
    js_ref = ref_file + '#evidence_id=R2E0024'
    js = evidence[js_ref]
    js_codes = parents['016532']['current_operational_share_codes']
    assert {(members[c]['share_class'], members[c]['currency']) for c in js_codes} == {('A','CNY'),('C','CNY'),('I','CNY'),('A','USD'),('C','USD')}
    js_clauses = [
        '个人投资者：指依据有关法律法规规定可投资于证券投资基金的自然人',
        '对于人民币份额的申购，投资者通过嘉实基金管理有限公司网上直销或非直销销售机构首次申购单笔最低限额为人民币1元',
        '投资者通过直销中心柜台首次申购单笔最低限额为2,000美元',
        'A类人民币份额、C类人民币份额、I类人民币份额',
        'A类美元份额、C类美元份额',
        '（1）嘉实基金管理有限公司直销中心',
        '（2）嘉实基金管理有限公司网上直销']
    candidates.append(dict(url=js['source_url'],field='DIRECT_SALES_ELIGIBILITY',codes=js_codes,
        evidence_ref=js_ref+' + R5 exact five-code/class/currency join',raw_path=js['raw_path'],body_sha256=js['body_sha256'],
        source_type='MANAGER_AUTHORED_OFFICIAL_FILED_PROSPECTUS',document_author=members[js_codes[0]]['manager_name'],
        locator='PDF physical pages 7 (personal definition),42 (CNY online/counter),43 (USD counter and A/C/I forms),81 (manager direct institutions); R5 five-code join',
        quote=js_clauses[0],required_literal_clauses=js_clauses,observation=dict(observed_value=dict(
            personal_manager_direct_qualification=True,CNY_channels=['MANAGER_ONLINE','MANAGER_COUNTER'],USD_channels=['MANAGER_COUNTER'],
            scope='STRUCTURAL_QUALIFICATION_ONLY; MINIMUMS_ARE_NOT_CURRENT_CAPS; FROZEN_SUSPENSION_UNCHANGED')),
        retrieved_at=js['retrieved_at'],business_date='LEGAL_GRANT_AS_RECORDED; NOT_CURRENT_STATUS_DATE',
        semantics='EXPLICIT_PERSONAL_MANAGER_DIRECT_CNY_USD_AND_FIVE_CLASS_CURRENCY_RULES'))
    # One finite composite for the continuing positive cap rule. The directory
    # is version corroboration; frozen availability is inherited, and no new
    # holiday-calendar/day-specific tradability claim is made here.
    for parent, cap_id, dep_ids in (
        ('017641','R2E0013',['R2E0007','R2E0008','R2E0009','R2E0010','R2E0011','R2E0012','R2E0014']),
        ('019172','R2E0021',['R2E0015','R2E0016','R2E0017','R2E0018','R2E0019','R2E0020','R2E0022'])):
        cap_ref = ref_file+'#evidence_id='+cap_id
        cap = evidence[cap_ref]
        codes = parents[parent]['current_operational_share_codes']
        table_codes = '017641017642019305017643' if parent=='017641' else '019172019173019174019175'
        cap_clauses = ['下属分级基金的交易代码'+table_codes,'自2026年7月27日起',
            '对于超过10.00元的部分','对于超过1.00美元的部分',
            '人民币份额的限制金额单位为人民币元，美元份额的限制金额单位为美元']
        dep_clauses = {}
        for dep_id in dep_ids:
            dep = evidence[ref_file+'#evidence_id='+dep_id]
            kind = dep['evidence_kind']
            if kind=='OFFICIAL_PERSONAL_QUALIFICATION':
                clauses = ['个人投资者：指依据有关法律法规规定可投资于证券投资基金的自然人']
            elif kind=='OFFICIAL_MANAGER_DIRECT_QUALIFICATION':
                clauses = ['直销机构：摩根基金管理（中国）有限公司']
            elif kind=='OFFICIAL_CURRENCY_SCOPE':
                clauses = ['首次申购的单笔最低金额为1元人民币或1美元']
            elif kind=='OFFICIAL_EXACT_DIRECT_GRANT':
                clauses = ['下属分级基金的交易代码'+table_codes,'直销柜台','摩根资产管理APP',
                    '本基金直销渠道投资者单个基金账户单个美元份额类别']
            elif kind=='LIMIT_SCOPE':
                clauses = ['单日申购、定期定额投资及转换转入金额累计限额为10.00元',
                    '单日申购及定期定额投资金额累计限额为1.00美元']
            else:
                clauses = [dep['quote']]
            dep_clauses[ref_file+'#evidence_id='+dep_id] = clauses
        candidates.append(dict(url=cap['source_url'],field='PURCHASE_STATUS',codes=codes,
            evidence_ref=cap_ref+' + exact direct grant + current version check',
            raw_path=cap['raw_path'],body_sha256=cap['body_sha256'],source_type='COMPOSITE_OFFICIAL_CURRENT_POSITIVE_CAP_AND_VERSION_CHECK',
            locator='Exact four-code table and 2026-07-27 positive 10CNY/1USD cap; later cap supersedes 300CNY/30USD; complete current directory as version corroboration; exact personal manager direct grant',
            quote=cap_clauses[0],required_literal_clauses=cap_clauses,dependency_literal_clauses=dep_clauses,
            required_evidence_refs=[ref_file+'#evidence_id='+x for x in dep_ids],
            observation=dict(cap,observed_value=dict(purchase_status='LIMITED_OPEN',effective_from='2026-07-27',
                positive_cap=dict(CNY=10,USD=1),prior_direct_cap_300CNY_30USD='SUPERSEDED_NOT_CURRENT',
                scope='CONTINUING_LARGE_PURCHASE_RULE; FROZEN_CLASSIFICATION_INHERITED_UNCHANGED; NO_NEW_HOLIDAY_CALENDAR_VALIDITY_OR_DAY_SPECIFIC_ORDERABILITY_CLAIM',
                accepted_holiday_check_statement='R2E0012/R2E0020 say checked separately; underlying holiday body/receipt not retained; not independently revalidated')),
            retrieved_at=cap['retrieved_at'],business_date='2026-07-27; CURRENT_VERSION_CHECK_DATE_RETAINED_IN_DEPENDENCIES',
            semantics='ACCEPTED_CURRENT_POSITIVE_CAP_PLUS_EXACT_DIRECT_AND_CURRENT_VERSION_CHECK'))
    for b in load(OLD + '-url-bindings.json'):
        if b['source_role'] not in ROLES or b['scope'] != 'CURRENT_TARGET_ROLE' or b['share_code'] not in members:
            continue
        e = evidence.get(b['evidence_ref'], {})
        field = ROLES[b['source_role']]
        candidates.append(dict(url=b['url'], field=field, codes=[b['share_code']], evidence_ref=b['evidence_ref'],
            raw_path=b.get('raw_path', ''), body_sha256=b.get('body_sha256') or e.get('source_sha256') or e.get('retained_artifact_sha256', ''),
            source_type=e.get('source_type') or e.get('evidence_provenance') or b['acquisition_provenance'], locator=b.get('deterministic_locator') or e.get('exact_locator') or e.get('locator') or ('PDF physical page ' + e['original_page'] if e.get('original_page') else ''),
            quote=e.get('quote', ''), observation=e, retrieved_at=b.get('access_checked_at'),
            business_date=e.get('effective_from') or e.get('effective_date') or e.get('status_as_of') or 'NOT_PUBLISHED_OR_UNKNOWN',
            semantics='ACCEPTED_FROZEN_EXACT_FIELD_EVIDENCE'))
    # A full suspension or structural exclusion has no positive executable cap.
    # Its limit state is derived only from the same exact accepted restriction.
    for c in list(candidates):
        code = c['codes'][0]
        if c['field'] == 'PURCHASE_STATUS' and members[code]['purchase_limit_status'] == 'NOT_APPLICABLE_WHILE_FULLY_SUSPENDED':
            candidates.append(dict(c, field='PURCHASE_LIMIT', semantics='DERIVED_NOT_APPLICABLE_FROM_EXACT_FULL_SUSPENSION; NO_NUMERIC_CAP'))
    grouped = defaultdict(list)
    for c in candidates:
        # Distinct locators/observations in one document remain auditable supporting observations.
        grouped[(c['url'], c['field'])].append(c)
    registry, observations, manifest = [], [], []
    text_cache = {}
    for (url, field), cs in sorted(grouped.items()):
        host = urlsplit(url).hostname
        assert host in hosts, ('UNACCEPTED_OFFICIAL_HOST', host)
        sid = 'S02F-' + digest(url.encode())[:16].upper()
        entry_id = sid + '-' + field
        accepted_codes, evidence_refs, reasons = set(), [], []
        requests, methods, dates = [], set(), []
        for c in cs:
            raw = path_for(c['raw_path'])
            recorded = c['body_sha256']
            # A saved browser artifact has a separate hash, never an HTTP body hash.
            if not re.fullmatch('[a-f0-9]{64}', recorded or ''):
                recorded = c['observation'].get('retained_artifact_sha256', '')
            valid_hash = verified_artifact(raw, recorded)
            source_type = c['source_type'].upper()
            owner_only = 'OWNER_PROVIDED' in source_type or 'OWNER_REPORTED' in source_type
            receipt = sorted(receipt_index.get((url, recorded), []), key=lambda r: r['retrieved_at'])
            # Browser-only captures are accepted only with explicit Codex normal
            # browser provenance; a generic accepted summary is insufficient.
            rendered = bool(raw and raw.name.endswith('.ax.txt') and 'OWNER' not in source_type and
                any(word in source_type for word in ('NORMAL_BROWSER', 'MANAGER_OFFICIAL_RENDERED_PAGE', 'OFFICIAL_RENDERED_PAGE', 'CURRENT_BROWSER_RENDERED')))
            raw_good = bool(valid_hash and (receipt or rendered) and not owner_only)
            # A current capture can validate a previously Owner-only source if
            # its actual bytes now contain the accepted exact fields.
            current_matches = [x for (u,h),rs in receipt_index.items() if u == url for x in rs if x['receipt_file'] == P + '-current-fetch.jsonl']
            if not raw_good and current_matches:
                current = current_matches[-1]
                raw = path_for(current['raw_path']); recorded = current['body_sha256']
                valid_hash = True; receipt = [current]; rendered = False; raw_good = True
            quote = c['quote']
            if raw:
                key = str(raw)
                if key not in text_cache:
                    text_cache[key] = raw_text(raw)
                text = text_cache[key]
            else:
                text = ''
            quote_match = bool(quote and norm(quote) in norm(text))
            obs = c['observation']
            text_artifact = path_for(obs.get('text_path', ''))
            if text_artifact and obs.get('text_sha256') == digest(text_artifact.read_bytes()):
                # Accepted extraction of official binary Word/HTML/PDF source;
                # this is parser output with its own hash, not source body bytes.
                text += '\n' + text_artifact.read_text(encoding='utf-8-sig')
                quote_match = bool(quote and norm(quote) in norm(text))
            # Reuse accepted semantic validation, but independently require that
            # an actual target field locator/observation and bound source exist.
            observed = obs.get('observed_value') or obs.get('observed_status') or quote
            locator = c['locator']
            if not locator and observed and obs.get('evidence_acquisition') == 'CODEX_RENDERED_DOM_CAPTURE':
                locator = 'Verify exact code heading; select 销售机构; read 直销机构 table separately from 代销机构'
            meaningful = bool(locator and observed)
            supporting_only = False
            kind = str(obs.get('evidence_kind', ''))
            supporting_kinds = {'CURRENT_NOTICE_VERSION_CHECK','CURRENT_EXACT_SCOPE_BINDING','EVIDENCE_HIERARCHY',
                'REUSED_OFFICIAL_PERSONAL_QUALIFICATION','REUSED_OFFICIAL_CURRENCY_SCOPE',
                'OFFICIAL_PERSONAL_QUALIFICATION','OFFICIAL_CURRENCY_SCOPE','PUBLIC_UI_STATUS_SEMANTICS'}
            if c['field'] in ROLES.values() and (kind in supporting_kinds or
                obs.get('field_group') == 'EVIDENCE_HIERARCHY' or
                'DIRECTORY' in source_type or
                re.search(r'-(?:LATEST-DIRECTORY|DIRECTORY|NOTICE-DISCOVERY|CURRENT-NOTICES|FUND-NOTICE-SCREEN)(?:$|[^A-Z])', c['evidence_ref'].upper()) or
                (raw and any(x in raw.name for x in ('-notices.ax.txt','-current-notices.ax.txt','-fund-notices.ax.txt','-notice-links.json')))):
                supporting_only = True
                meaningful = False
            if c.get('required_literal_clauses'):
                meaningful = meaningful and all(norm(q) in norm(text) for q in c['required_literal_clauses'])
            dependencies = []
            for dep_ref in c.get('required_evidence_refs', []):
                dep = evidence[dep_ref]
                dp = path_for(dep.get('raw_path', ''))
                dh = dep.get('body_sha256') or dep.get('source_sha256')
                du = dep.get('source_url') or dep.get('official_url')
                dr = receipt_index.get((du, dh), [])
                if str(dp) not in text_cache:
                    text_cache[str(dp)] = raw_text(dp)
                clauses = c['dependency_literal_clauses'][dep_ref]
                matched = bool(clauses and all(norm(q) in norm(text_cache[str(dp)]) for q in clauses))
                dependencies.append(dict(evidence_ref=dep_ref,source_url=du,raw_path=dep.get('raw_path'),body_sha256=dh,
                    hash_verified=verified_artifact(dp,dh),automated_provenance=bool(dr),literal_quote_match=matched,
                    retrieved_at=sorted({x['retrieved_at'] for x in dr}),accepted_version_or_qualification_semantics=dep.get('observed_status'),
                    required_literal_clauses=clauses,
                    evidence_role='SUPPORTING_DEPENDENCY_NOT_STANDALONE_FIELD_SOURCE'))
            if c.get('required_evidence_refs'):
                meaningful = meaningful and all(x['hash_verified'] and x['automated_provenance'] and x['literal_quote_match'] for x in dependencies)
            if obs.get('observation_semantics') == 'ANALYST_COMBINED_CHAIN_INFERENCE':
                file = c['evidence_ref'].split('#')[0]
                ids = json.loads(obs.get('supporting_evidence_ids') or '[]')
                for eid in ids:
                    dep = evidence.get(file + '#evidence_id=' + eid, {})
                    dp = path_for(dep.get('raw_path', ''))
                    dh = dep.get('body_sha256') or dep.get('source_sha256') or dep.get('retained_artifact_sha256')
                    du = dep.get('official_url') or dep.get('source_url')
                    auto = bool(dp and (receipt_index.get((du, dh)) or dep.get('evidence_acquisition') == 'CODEX_RENDERED_DOM_CAPTURE'))
                    dependencies.append(dict(evidence_ref=file+'#evidence_id='+eid,
                        hash_verified=verified_artifact(dp, dh), automated_provenance=auto))
                xhr = receipt_index.get((obs.get('public_xhr_url'), obs.get('public_xhr_body_sha256')), [])
                dependencies.append(dict(public_xhr_url=obs.get('public_xhr_url'), request_code_binding=c['codes'],
                    response_code_echo='EMPTY; NEVER_SOLE_IDENTITY_PROOF', automated_provenance=bool(xhr), hash_verified=bool(xhr)))
                locator = 'Exact public product + its public fundState?fundCode=X response + rendered direct institutions + active exact-class official limit PDF; no sole XHR identity/colour/minmoney inference'
                meaningful = bool(ids and all(x['hash_verified'] and x['automated_provenance'] for x in dependencies))
            if c['semantics'] == 'ACCEPTED_R5_LEGAL_VECTOR_AND_TARGET_BINDING':
                meaningful = bool(quote_match and c['locator'])
            if str(obs.get('business_evidence', '')).lower() == 'false' or obs.get('field_group') == 'ACCESS_DIAGNOSTIC_STATUS':
                meaningful = False
            if any(x in source_type for x in ('EXPLICIT_MISSING_BODY', 'ACCESS_FAILURE')):
                meaningful = False
            ref_upper = c['evidence_ref'].upper()
            if any(x in ref_upper for x in ('APPLICABILITY-GAP', '-CONFLICT', '-ACCESS')) and not observed:
                meaningful = False
            if quote and not quote_match:
                meaningful = False
            if '"currently_active":false' in str(observed).replace(' ', '').lower() or '"semantic_mapping_to_business_state":"NOT_PROVEN"' in str(observed).replace(' ', ''):
                meaningful = False
            if raw and not raw.read_bytes().startswith(b'%PDF') and not rendered:
                # Empty dynamic containers and 200 API error envelopes are not fields.
                if any(x in text for x in ('"error_no":"-', 'ARG_ERR', 'cf_app_waf')):
                    meaningful = False
                if not quote and not any(code in text for code in c['codes']):
                    # Accepted JSON request binding can be authoritative without a
                    # response code echo, as explicitly recorded in the observation.
                    meaningful = meaningful and ('exact_code_in_request' in str(observed) or 'response_code_echo' in str(observed))
            # An Owner observation can only be replaced by actual new source
            # extraction, never by a successful request for an empty page.
            if owner_only and current_matches:
                meaningful = all(code in text for code in c['codes']) and any(t in text for t in ('直销', '电子交易平台'))
            when = receipt[-1]['retrieved_at'] if receipt else c['retrieved_at'] or obs.get('captured_at') or obs.get('capture_saved_at') or obs.get('artifact_saved_at')
            timestamp_ref = None
            sidecar = raw.parent / 'browser-observations.json' if raw else None
            if not when and sidecar and sidecar.is_file():
                records = json.loads(sidecar.read_text(encoding='utf-8-sig'))
                records = records if isinstance(records, list) else records.get('records', [])
                matched = [r for r in records if r.get('retained_file') == raw.name]
                if matched:
                    when = matched[-1].get('capture_saved_at') or matched[-1].get('event_recorded_at')
                    timestamp_ref = sidecar.relative_to(D).as_posix() + '#retained_file=' + raw.name
            if not when:
                try:
                    value = json.loads(obs.get('observed_value') or '{}')
                    when = value.get('capture_saved_at') if isinstance(value, dict) else None
                except ValueError:
                    pass
            if not when:
                meaningful = False
            if supporting_only:
                meaningful = False
            prohibition = terms.get(host, {}).get('explicit_prohibition_found') == 'YES'
            if prohibition:
                reason = 'EXPLICIT_CURRENT_PROHIBITION'
            elif not raw_good:
                reason = 'HISTORICAL_ONLY' if owner_only else 'TECHNICALLY_NOT_FETCHABLE'
            elif obs.get('target_field_present') is False:
                reason = 'FIELD_NOT_PRESENT'
            elif supporting_only:
                reason = 'FIELD_NOT_PRESENT'
            elif not meaningful:
                reason = 'SEMANTICS_NOT_VALIDATED'
            else:
                reason = 'FORMAL_V1'
            if reason == 'FORMAL_V1':
                accepted_codes.update(c['codes'])
            reasons.append(reason)
            oid = entry_id + '-O' + str(len(observations) + 1)
            evidence_refs.append(oid)
            method = 'PUBLIC_DYNAMIC_RECIPE' if rendered else 'OFFICIAL_PDF' if raw and raw.read_bytes().startswith(b'%PDF') else 'STATIC_HTTP'
            methods.add(method)
            if when:
                dates.append(when)
            observation = dict(observation_id=oid, source_entry_id=entry_id, field_group=field, exact_codes=c['codes'],
                evidence_ref=c['evidence_ref'], source_type=c['source_type'], source_url=url,
                raw_path=raw.relative_to(D).as_posix() if raw else c['raw_path'],
                body_or_rendered_artifact_sha256=recorded, hash_verified=valid_hash,
                local_artifact_sha256=digest(raw.read_bytes()) if raw else None,
                artifact_hash_transform='CRLF_TO_LF_TEXT_CAPTURE_ONLY' if raw and valid_hash and digest(raw.read_bytes()) != recorded else 'NONE',
                recent_automated_receipt=receipt[-1] if receipt else None,
                normal_browser_capture=rendered, retrieved_at=when, business_date_semantics=c['business_date'],
                retrieved_at_sidecar_ref=timestamp_ref,
                reused_parser_output={k:v for k,v in TEXT_RECEIPTS.get(digest(raw.read_bytes()) if raw else '', {}).items() if k!='text'},
                parser_recipe=dict(method=method, locator=locator, dependencies=dependencies, exact_binding='URL/request/exact code table + accepted field evidence',
                    normalization='Remove upstream [PDFPAGE<n>] parser annotations; NFKC and whitespace removal for literal quotes; accepted structured observations retained verbatim'),
                accepted_observation=obs, literal_quote_match=quote_match if quote else None,
                required_literal_clauses=c.get('required_literal_clauses', []), supporting_only=supporting_only,
                document_author=c.get('document_author'),
                semantic_validation=c['semantics'], assessment=reason)
            observations.append(observation)
            if receipt:
                r = receipt[-1]
                requests.append(r['receipt_file'] + '#' + str(r['request_id']))
                manifest.append(dict(source_entry_id=entry_id, observation_id=oid, origin='REUSED_RECENT_HASH_VERIFIED_AUTOMATED_RAW',
                    network_request=False, **r))
            elif rendered:
                manifest.append(dict(source_entry_id=entry_id, observation_id=oid, origin='REUSED_RECENT_CODEX_NORMAL_BROWSER_RENDERED_DOM',
                    network_request=False, url=url, raw_path=observation['raw_path'], artifact_sha256=recorded,
                    retrieved_at=when, http_status=None, dns=None, tcp_tls=None,
                    metadata_limit='Browser HTTP status/DNS/TLS/child request count were not exposed; no invented network metadata.'))
        scope = sorted({code for c in cs for code in c['codes']})
        status = 'FORMAL_V1' if set(scope) == accepted_codes else 'FORMAL_V1_PARTIAL_SCOPE' if accepted_codes else (
            'EXPLICIT_CURRENT_PROHIBITION' if 'EXPLICIT_CURRENT_PROHIBITION' in reasons else
            'FIELD_NOT_PRESENT' if 'FIELD_NOT_PRESENT' in reasons else
            'SEMANTICS_NOT_VALIDATED' if 'SEMANTICS_NOT_VALIDATED' in reasons else
            'TECHNICALLY_NOT_FETCHABLE' if 'TECHNICALLY_NOT_FETCHABLE' in reasons else 'HISTORICAL_ONLY')
        registry.append(dict(source_id=sid, source_entry_id=entry_id, official_owner=hosts[host]['official_owner'], host=host,
            document_authors=sorted({c['document_author'] for c in cs if c.get('document_author')}),
            field_group=field, exact_scope_type='EXACT_SHARE_CODES', exact_codes_or_parent_scope=scope,
            formal_exact_codes=sorted(accepted_codes), fetch_method=sorted(methods), locator_pattern=url,
            parser_recipe_id=entry_id + '-recipe', parser_version='1.0.0-field-admission',
            normalized_field_contract=dict(contract='WU014.normalized.' + field + '/1', source_independent=True,
                values_by_exact_code={code: normalized_value(members[code], field) for code in sorted(accepted_codes)}),
            business_date_semantics=sorted({c['business_date'] for c in cs}), retrieved_at=sorted(set(dates)),
            current_fetch_result='RECENT_AUTOMATED_EVIDENCE_VERIFIED' if accepted_codes else 'NO_VALIDATED_TARGET_FIELD_PATH',
            semantic_validation='ACCEPTED_EXACT_FIELD_SEMANTICS_PLUS_RETAINED_RAW' if accepted_codes else status,
            provenance_capability='URL/HASH/DATE/PARSER/OBSERVATION/EXACT_SCOPE',
            explicit_current_prohibition=terms.get(host, {}).get('explicit_prohibition_found', 'NO'),
            terms_status='UNRESOLVED_GENERAL_TERMS' if 'UNRESOLVED' in terms.get(host, {}).get('terms_status', '') else terms.get(host, {}).get('terms_status', 'NOT_SEPARATELY_CHECKED'),
            formal_status=status, observation_ids=evidence_refs, receipt_refs=sorted(set(requests))))
    # Exact role coverage is computed from formal subsets, never whole hosts.
    by_cell = defaultdict(list)
    for entry in registry:
        for code in entry['formal_exact_codes']:
            by_cell[(code, entry['field_group'])].append(entry['source_entry_id'])
    roles, exact, blockers, field_summary = [], [], [], []
    for code, row in sorted(members.items()):
        missing = []
        for field in FIELDS:
            available = sorted(by_cell[(code, field)])
            historical = sorted(e['source_entry_id'] for e in registry if e['field_group'] == field and code in e['exact_codes_or_parent_scope'] and e['source_entry_id'] not in available)
            roles.append(dict(parent_code=row['parent_code'], share_code=code, field_group=field,
                PRIMARY_FORMAL_SOURCE=available[0] if available else '', FALLBACK_FORMAL_SOURCE=available[1:], historical_sources=historical))
            if not available:
                missing.append(field)
                paths = sorted({e['locator_pattern'] for e in registry if e['field_group'] == field and code in e['exact_codes_or_parent_scope']})
                blockers.append(dict(parent_code=row['parent_code'], share_code=code, field_group=field,
                    reason='NO_VALIDATED_AUTOMATIC_OFFICIAL_FIELD_PATH', candidate_entries=historical,
                    official_candidate_paths=paths,
                    required_action='Validate target field extraction on a normal official public path; no business re-adjudication required.'))
        exact.append(dict(parent_code=row['parent_code'], share_code=code, frozen_eligibility=row['eligibility'],
            required_field_groups=len(FIELDS), covered_field_groups=len(FIELDS)-len(missing), missing_fields=missing, complete=not missing))
    for field in FIELDS:
        covered = [code for code in members if by_cell[(code, field)]]
        field_summary.append(dict(field_group=field, formal_source_entries=sum(e['field_group']==field and bool(e['formal_exact_codes']) for e in registry),
            exact_shares_covered=len(covered), exact_shares_missing=sorted(set(members)-set(covered)), has_formal_source=bool(covered), complete=len(covered)==79))
    write(REG + '.json', registry); csvwrite(REG + '.csv', registry)
    write(P + '-observations.json', observations)
    csvwrite('SOURCE02-FORMAL-PRODUCTION-ROLE-MAP-20261018.csv', roles)
    csvwrite(P + '-sources.csv', registry); csvwrite(P + '-fields.csv', field_summary)
    csvwrite(P + '-exact-scope.csv', exact); csvwrite(P + '-blockers.csv', blockers)
    disposition = []
    for h in inventory:
        es = [e for e in registry if e['host'] == h['official_host']]
        disposition.append(dict(host=h['official_host'], source_id=h['source_id'], previous_current_role=h['current_role_candidate'],
            current_formal_field_entries=sum(bool(e['formal_exact_codes']) for e in es),
            disposition='FIELD_SCOPED_PRODUCTION_PATHS_ONLY' if any(e['formal_exact_codes'] for e in es) else
                'NON_PRODUCTION_FALLBACK' if es else 'HISTORICAL_EVIDENCE_ONLY',
            no_host_wide_admission=True))
    csvwrite(P + '-host-role-disposition.csv', disposition)
    if new_log.exists():
        manifest.extend(dict(json.loads(line), origin='CURRENT_NORMAL_HTTP_SINGLE_ATTEMPT', network_request=True)
                        for line in new_log.read_text(encoding='utf-8').splitlines())
    if browser_path.exists():
        manifest.extend(dict(e, origin='CURRENT_NORMAL_BROWSER_SINGLE_NAVIGATION', network_request=True)
                        for e in load(browser_path.name))
    with (D / (P + '-request-manifest.jsonl')).open('w', encoding='utf-8', newline='\n') as stream:
        unique = {json.dumps(x, sort_keys=True, ensure_ascii=False): x for x in manifest}
        for x in unique.values():
            stream.write(json.dumps(x, ensure_ascii=False) + '\n')
    counts = Counter(e['formal_status'] for e in registry)
    summary = dict(RESULT='WU014_BLOCKED_BY_FORMAL_FIELD_SOURCE_COVERAGE',
        CURRENT_ROLE_SOURCE_PATHS=len({e['source_id'] for e in registry}), FORMAL_V1_SOURCE_ENTRIES=counts['FORMAL_V1'],
        FORMAL_V1_PARTIAL_ENTRIES=counts['FORMAL_V1_PARTIAL_SCOPE'], TECHNICALLY_BLOCKED=counts['TECHNICALLY_NOT_FETCHABLE'],
        SEMANTICS_NOT_VALIDATED=counts['SEMANTICS_NOT_VALIDATED'], EXPLICIT_PROHIBITION=counts['EXPLICIT_CURRENT_PROHIBITION'],
        HISTORICAL_ONLY=counts['HISTORICAL_ONLY'], REQUIRED_FIELD_GROUPS=len(FIELDS),
        FIELD_NOT_PRESENT=counts['FIELD_NOT_PRESENT'],
        FORMAL_FIELD_GROUPS_COVERED=sum(r['has_formal_source'] for r in field_summary),
        FORMAL_FIELD_GROUPS_MISSING=[r['field_group'] for r in field_summary if not r['has_formal_source']],
        SOURCE02_FIELD_SOURCE_COVERAGE='COMPLETE' if all(r['has_formal_source'] for r in field_summary) else 'PARTIAL',
        FORMAL_SOURCE_EXACT_SHARE_COVERAGE=str(sum(r['complete'] for r in exact))+'/79',
        EXACT_FIELD_CELLS_COVERED=sum(bool(v) for v in by_cell.values()), EXACT_FIELD_CELLS_REQUIRED=79*len(FIELDS),
        MISSING_EXACT_FIELD_CELLS=len(blockers), CURRENT_SOURCE_USE_ADMITTED_FOR_V1='NOT_PASS', SOURCE02_STATUS='NOT_PASS',
        SOURCE_REVIEW='PENDING', WU014_IMPLEMENTED='NO', TARGET_PARENT_COUNT=23, EXACT_SHARE_ROWS=79,
        AVAILABLE=29, TEMPORARY=48, INELIGIBLE=2, UNRESOLVED=0,
        SNAPSHOT_VERSION=None, MANIFEST_HASH=None, PARTIAL_REPLACEMENT_PROTECTION='NOT_RUN', HISTORY_IMMUTABILITY='NOT_RUN',
        OWNER_ADJUDICATION_PROVENANCE='PRESERVED_IN_FROZEN_INPUT_NOT_PROMOTED_TO_OFFICIAL',
        TARGETED_TESTS='ASSESSMENT_VERIFIER_ONLY; RUNTIME_NOT_RUN', FRESH_CODE_REVIEW='NOT_RUN',
        FRESH_FULL_BACKEND='NOT_RUN', FULL_BACKEND_TEST_COUNT=None,
        NAV_OWNER_SCOPE=dict(TOTAL_AVAILABLE=29,NAV_REQUIRED_CNY=23,NAV_NOT_REQUIRED_USD=6,NAV_REQUIRED_GAPS=0,NAV_REQUIRED_SCOPE_STATUS='CLOSED'),
        SOURCE01_MODIFIED='NO', WU016_STARTED='NO', WU020_STARTED='NO', SCHEDULER_ENABLED='NO', CLEANUP_ENABLED='NO',
        THIRD_PARTY_BUSINESS_SOURCES_USED=0, FINANCIAL_LOGIN_USED='NO', SECURITY_GUARD_BYPASS_USED='NO',
        PUSH='NOT_PERFORMED', MERGE='NOT_PERFORMED', BRANCH='wu014-field-scoped-formal-source-admission-20261018',
        NEXT_ACTION='RETURN_TO_OWNER_WITH_ONLY_MISSING_AUTOMATIC_OFFICIAL_FIELD_SOURCES')
    write(P + '.json', summary)
    print(json.dumps(summary, ensure_ascii=True))


if __name__ == '__main__':
    main()
