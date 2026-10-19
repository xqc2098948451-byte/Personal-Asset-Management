"""Offline EID transaction extraction. Only this script and its two outputs change.

Document-specific recipes are checked against fresh pypdf text from hash-verified
EID raw bodies. A recipe is evidence extraction, never a business freeze import.
Current admission additionally requires a complete, bounded EID catalogue chain.
Run: python -X utf8 docs/work-units/<this-file>.py
"""
from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from pypdf import PdfReader

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PREFIX = "SOURCE02-EID-UNIFIED-FORMAL-SOURCE-20261018"
AS_OF = "2026-10-18"
VERSION = "1.2.0"
RECIPE = "EID_TRANSACTION_EXACT_SCOPE_CHRONOLOGY_V1"
DATE = r"\d{4}年\d{1,2}月\d{1,2}日"


def norm(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s or ""))


def date(s):
    n = re.findall(r"\d+", s)
    return f"{int(n[0]):04d}-{int(n[1]):02d}-{int(n[2]):02d}"


def canon(url):
    p = urlparse(url)
    return urlunparse(p._replace(query=urlencode([(k, v) for k, vs in parse_qs(p.query).items()
                                                 if k != "rnd" for v in vs])))


class Raw:
    def __init__(self, receipt):
        self.r = receipt
        self.body = (ROOT / receipt["raw_path"]).read_bytes()
        assert hashlib.sha256(self.body).hexdigest() == receipt["body_sha256"]
        assert urlparse(receipt["url"]).hostname == "eid.csrc.gov.cn"
        self.url = canon(receipt["url"])
        self.pages = None
        self.layout_pages = None

    def text(self):
        if self.pages is None:
            self.layout_pages = [p.extract_text() or "" for p in PdfReader(io.BytesIO(self.body)).pages]
            self.pages = [norm(p) for p in self.layout_pages]
        return "".join(self.pages)

    def evidence(self, quote, effective=None, locator=None):
        quote = norm(quote)
        if self.body.startswith(b"%PDF-"):
            self.text()
            found = next(((i, p) for i, p in enumerate(self.pages, 1) if quote in p), None)
            if found is None:
                return None
            page = found[0]
        else:
            assert quote in norm(self.body.decode("utf-8", errors="replace"))
            page = None
        text = self.text() if self.body.startswith(b"%PDF-") else ""
        docdate = re.search(r"公告送出(?:日期|时间):(" + DATE + ")", text)
        issuer = re.search(r"基金管理人名称(.{2,45}?公司)", text)
        return dict(source_id="CSRC_EID", source_platform="CSRC_EID", source_url=self.url,
                    canonical_url=self.url, disclosure_issuer=issuer[1] if issuer else None,
                    raw_path=self.r["raw_path"], body_sha256=self.r["body_sha256"],
                    hash_verified=True, request_id=self.r["request_id"],
                    retrieved_at=self.r.get("retrieved_at"),
                    document_date=date(docdate[1]) if docdate else None,
                    document_date_semantics="PDF_ANNOUNCEMENT_SENT_DATE" if docdate else None,
                    effective_date=effective, document_instance_id=parse_qs(urlparse(self.url).query).get("instanceid", [None])[0],
                    physical_pdf_page=page, locator=locator, quote=quote,
                    quote_normalization="NFKC_AND_WHITESPACE_REMOVAL_ONLY",
                    quote_verified_against_raw_pdf=page is not None,
                    parser_recipe_id=RECIPE, parser_version=VERSION)


def code_table(text):
    m = code_table_match(text)
    return re.findall(r"\d{6}", m[1]) if m else []


def code_table_match(text):
    return re.search(r"(?:交易代码|基金份额的代码)(.{6,240}?)(?=该|下属|本基金|2[.、])", text)


def recipes():
    """Every amount/date is captured from PDF, rather than copied from old facts.

    Exact code lists below are selectors for original table columns/explicit
    clauses. A selector absent from the hash-verified document is rejected.
    """
    rs = []

    def add(i, codes, state, ep, amount=None, currency=None, aggregation=None,
            tokens=(), channel="ALL_CHANNELS_INCLUDING_MANAGER_DIRECT", transactions=None):
        rs.append(dict(instance=str(i), codes=codes.split(), state=state,
                       effective_pattern=ep, amount_pattern=amount, currency=currency,
                       aggregation=aggregation, required_tokens=tokens, channel=channel,
                       transactions=transactions or ["SUBSCRIPTION", "REGULAR_INVESTMENT"]))

    pause = r"暂停申购(?:业务)?起始日(" + DATE + ")"
    limit = r"(?:调整|暂停|限制)大额申购(?:\(含定期定额投资\)|业务金额限制)?起始日(" + DATE + ")"
    perclass = "PER_EXACT_SHARE_CLASS_PER_FUND_ACCOUNT_PER_DAY"
    combined = "COMBINED_ACROSS_LISTED_SHARE_CLASSES_PER_FUND_ACCOUNT_PER_DAY"
    add(1500819, "000834 008971", "LIMITED_OPEN", limit,
        r"直销渠道.{0,170}?累计金额应不超过([\d,.]+)元人民币", "CNY", perclass,
        ("本公司直销渠道", "A类或C类份额"), "MANAGER_DIRECT")
    for i, codes, d in [(1580422, "007721 007722", "022523"),
                         (1580423, "018043 018044", "022525")]:
        add(i, codes, "FULLY_SUSPENDED", pause, tokens=("A类基金份额、C类基金份额", "暂停"))
        predecessor = 1573957 if i == 1580422 else 1573958
        add(predecessor, d, "LIMITED_OPEN", r"恢复申购日(" + DATE + ")",
            r"单笔金额([\d,.]+)元以上", "CNY", perclass,
            ("单个基金账户单日累计申购单个基金份额",))
    add(1548362, "015299 015300", "FULLY_SUSPENDED", pause,
        tokens=("直销电子交易平台", "直销柜台及代销机构仍暂停办理"))
    add(1548363, "018064 018065", "FULLY_SUSPENDED", pause,
        tokens=("直销电子交易平台", "直销柜台及代销机构仍暂停办理"))
    add(1392652, "015518", "FULLY_SUSPENDED", pause,
        tokens=("015518(美元现汇)", "该基金份额类别是否暂停申购及定期定额申购业务是是"))
    add(1392428, "018066", "FULLY_SUSPENDED", pause,
        tokens=("018066(美元现汇)", "该基金份额类别是否暂停申购及定期定额申购业务是是"))
    add(1391840, "016055 016056 016057 016058", "FULLY_SUSPENDED",
        r"(" + DATE + r")起,本基金\(A类、C类基金份额\)暂停申购",
        tokens=("是是是是是",))
    add(1391840, "024237", "FULLY_SUSPENDED", pause, tokens=("I类基金份额", "是是是是是"))
    add(1521869, "016452 016453", "LIMITED_OPEN", limit,
        r"A类、C类基金份额限额([\d,.]+)元", "CNY", perclass,
        ("各类基金份额的申请金额每类单独计算",), transactions=["SUBSCRIPTION", "REGULAR_INVESTMENT", "CONVERSION_IN"])
    add(1530893, "021000", "LIMITED_OPEN", limit,
        r"调整后限额([\d,.]+)元", "CNY", perclass,
        ("各类基金份额的申请金额每类单独计算",), transactions=["SUBSCRIPTION", "REGULAR_INVESTMENT", "CONVERSION_IN"])
    add(1432279, "016532 016533 016534 016535 021838", "FULLY_SUSPENDED", pause,
        tokens=("是是是是是",))
    add(1366381, "017028 017030", "FULLY_SUSPENDED", pause, tokens=("是是",))
    for i, cny, usd in [(1543694, "017641 019305", "017642 017643"),
                         (1543695, "019172 019173", "019174 019175")]:
        add(i, cny, "LIMITED_OPEN", limit,
            r"单个人民币份额类别的单日申购、定期定额投资及转换转入金额累计限额为([\d,.]+)元",
            "CNY", perclass, transactions=["SUBSCRIPTION", "REGULAR_INVESTMENT", "CONVERSION_IN"])
        add(i, usd, "LIMITED_OPEN", limit,
            r"单个美元份额类别的单日申购及定期定额投资金额累计限额为([\d,.]+)美元",
            "USD", perclass)
    add(1587379, "018966 018967 018968 018969 021773", "FULLY_SUSPENDED", pause,
        tokens=("是是是是是",))
    add(1586689, "019441 019442", "LIMITED_OPEN", limit,
        r"直销渠道.{0,80}?累计金额限制仍为([\d,.]+)元", "CNY", combined,
        ("A类、C类份额合并计算",), "MANAGER_DIRECT")
    add(1585867, "019524 019525 022664", "LIMITED_OPEN", limit,
        r"限制申购金额\(单位:人民币元\)([\d,.]+)", "CNY", combined,
        ("A、C、I份额合并计算",))
    add(1593178, "019547 019548", "FULLY_SUSPENDED", pause)
    add(1587707, "019736 019737", "LIMITED_OPEN", limit,
        r"本基金每一类基金份额单日申购\(含定期定额投资\)限制金额调整为([\d,.]+)元",
        "CNY", perclass, ("每一类基金份额单日每个基金账户",))
    add(1586711, "040046 014978", "LIMITED_OPEN", limit,
        r"本公司直销机构.{0,100}?金额应不超过([\d,.]+)元", "CNY", perclass,
        ("本次暂停相关业务仅针对A类人民币基金份额",), "MANAGER_DIRECT")
    add(1235546, "040047 040048", "FULLY_SUSPENDED", pause,
        tokens=("是是是是",))
    add(1487831, "013425 050025 006075 013499", "FULLY_SUSPENDED", pause,
        tokens=("是是是是否", "A、C两类份额暂停申购"))
    add(1553145, "018738", "FULLY_SUSPENDED", pause, tokens=("E类份额暂停申购",))
    add(1585966, "160213", "FULLY_SUSPENDED", pause)
    add(1444273, "161125 012860 003718 012861", "FULLY_SUSPENDED", pause,
        tokens=("本次暂停相关业务针对本基金所有基金份额类别",))
    add(1444269, "161130 012870 003722 012871", "FULLY_SUSPENDED", pause,
        tokens=("本次暂停相关业务针对本基金所有基金份额类别",))
    add(1593287, "270042 006479 021778", "FULLY_SUSPENDED", pause, tokens=("是是是--", "人民币份额暂停申购"))
    add(1577289, "000055 006480", "FULLY_SUSPENDED", pause, tokens=("---是是", "美元份额暂停申购"))
    add(1553296, "539001 012752", "LIMITED_OPEN", limit,
        r"直销渠道投资.{0,180}?金额高于([\d,.]+)元", "CNY", perclass,
        ("不同份额分别计算",), "MANAGER_DIRECT")
    add(1553296, "023422", "LIMITED_OPEN", limit,
        r"人民币份额.{0,150}?累计高于([\d,.]+)元", "CNY", perclass,
        ("不同份额分别计算",))
    add(1553296, "012751 012753", "LIMITED_OPEN", limit,
        r"美元份额.{0,150}?累计高于([\d,.]+)美元", "USD", perclass,
        ("不同份额分别计算",))
    return rs


def extract_rule(rule, obj, identities):
    s = obj.text()
    m = re.search(rule["effective_pattern"], s)
    if not m:
        return [], "EFFECTIVE_DATE_PATTERN_NOT_MATCHED"
    eff = date(m[1])
    quotes = [m[0]]
    for token in rule["required_tokens"]:
        token = norm(token)
        if token not in s:
            return [], "SEMANTICS_REQUIRED_LITERAL_NOT_FOUND:" + token
        quotes.append(token)
    amount = None
    if rule["amount_pattern"]:
        a = re.search(rule["amount_pattern"], s)
        if not a:
            return [], "LIMIT_AMOUNT_PATTERN_NOT_MATCHED"
        amount = float(a[1].replace(",", ""))
        quotes.append(a[0])
    table = code_table(s)
    events = []
    for code in rule["codes"]:
        # A master/parent header alone is insufficient to prove an exact share.
        cm = None
        if code in table:
            cm = code_table_match(s)
        if cm is None:
            cm = re.search(r"(?:基金代码[为:]?|基金代码为)" + code, s)
        if cm is None and code in identities and identities[code]["share_class"] == "UNLETTERED_SINGLE_CLASS":
            cm = re.search(r"基金主代码" + code, s)
        if cm is None:
            continue
        provenance = []
        for q in quotes + [cm[0]]:
            e = obj.evidence(q, eff, "Document-specific exact-code/effective-date/channel/amount recipe")
            if e is None:
                # Cross-page quotes are split at original page boundaries, never fabricated.
                parts = [p[max(0, p.find(q[:min(16, len(q))])):] for p in obj.pages if q[:min(16, len(q))] in p]
                return [], "QUOTE_CROSSES_PDF_PAGE_REQUIRES_RECIPE_REFINEMENT"
            provenance.append(e)
        docdate = next((e["document_date"] for e in provenance if e["document_date"]), None)
        events.append(dict(share_code=code, state=rule["state"], effective_date=eff,
                           document_date=docdate, instance_id=rule["instance"],
                           limit_amount=amount, currency=rule["currency"],
                           channel_scope=rule["channel"], aggregation=rule["aggregation"],
                           transactions_combined=rule["transactions"],
                           exact_scope_codes=rule["codes"], provenance=provenance,
                           binding_method="PDF_EXPLICIT_EXACT_CODE_TABLE_OR_CLAUSE"))
        if code in identities:
            events[-1]["share_class"] = identities[code]["share_class"]
            events[-1]["share_currency"] = identities[code]["currency"]
            events[-1]["identity_bridge"] = identities[code]["provenance"]
            if identities[code]["share_class"] == "UNLETTERED_SINGLE_CLASS":
                events[-1]["provenance"].extend(identities[code]["provenance"])
    return events, None


def verified_identities(raws):
    """Reuse source parsing only after checking exact binding raw/hash/quotes.

    No assessment label is an input to the proof: every binding must reverify
    against a manifest-backed EID body and contain the exact code. Class/currency
    bridge values are retained together with the source quotations.
    """
    path = HERE / (PREFIX + "-legal-cells.json")
    if not path.exists():
        return {}
    bypath = {o.r["raw_path"]: o for o in raws}
    out = {}
    for c in json.loads(path.read_text(encoding="utf-8")):
        if c.get("field_group") != "LEGAL_IDENTITY" or not c.get("normalized_output"):
            continue
        b = c.get("exact_scope_evidence") or {}; value = c["normalized_output"]
        code = c["share_code"]; checked = []
        for p in b.get("provenance", []):
            o = bypath.get(p.get("raw_path"))
            if o is None or p.get("body_sha256") != o.r["body_sha256"]:
                checked = []; break
            q = norm(p.get("quote"))
            if o.body.startswith(b"%PDF-"):
                o.text(); page = p.get("physical_pdf_page")
                valid = bool(page and page <= len(o.pages) and q in o.pages[page - 1])
            else:
                body = o.body.decode("utf-8", errors="replace")
                body = re.sub(r"<script\b[^>]*>.*?</script>", "", body, flags=re.S | re.I)
                valid = q in norm(html.unescape(re.sub(r"<[^>]+>", " ", body)))
            if not valid:
                checked = []; break
            checked.append(p)
        if checked and any(code in norm(p["quote"]) for p in checked):
            out[code] = dict(share_class=value.get("share_class"), currency=value.get("currency"),
                             parent_code=c["parent_code"], provenance=checked,
                             name=value.get("official_share_name"))
    return out


def continuation_anchors(events, documents):
    # Official later continuations preserve the original effective date rather
    # than inventing a new start from a catalogue/publication/retrieval date.
    for code in ("040047", "040048"):
        if code not in events or "1586711" not in documents:
            continue
        obj = documents["1586711"]; s = obj.text()
        p = re.search(r"本次暂停相关业务仅针对.{0,320}?2025年3月5日发布的相关公告", s)
        if p and code in p[0] and "暂停申购等相关业务请查阅" in p[0]:
            for e in events[code]:
                if e["instance_id"] == "1235546":
                    ev = obj.evidence(p[0], e["effective_date"], "Later exact-USD continuation references original 2025-03-05 suspension")
                    if ev:
                        e["document_date"] = ev["document_date"]
                        e["latest_continuation_instance_id"] = "1586711"
                        e["provenance"].append(ev)
    if "1590895" in documents:
        obj = documents["1590895"]; s = obj.text()
        phrases = ["本公司决定继续暂停本基金的申购(包含转换转入、定期定额及不定额投资)业务",
                   "2026年9月10日发布的《关于广发纳斯达克100交易型开放式指数证券投资基金联接基金(QDII)美元份额暂停申购(含定期定额和不定额投资)业务的公告》"]
        if all(p in s for p in phrases):
            for code in ("000055", "006480"):
                for e in events[code]:
                    if e["instance_id"] != "1577289":
                        continue
                    evs = [obj.evidence(p, e["effective_date"], "Explicit continuation citing the exact original USD suspension") for p in phrases]
                    if all(evs):
                        # No explicit sent date exists here. The final signature
                        # has a literal date, which is independently captured.
                        dm = re.search(r"广发基金管理有限公司(" + DATE + r")$", s)
                        if dm:
                            e["document_date"] = date(dm[1]); e["latest_continuation_instance_id"] = "1590895"
                            e["provenance"].extend(evs)
                            e["provenance"].append(obj.evidence(dm[0], e["effective_date"], "Signed continuation document date"))


def carried_usd_assertions(identities, documents):
    out = {}
    for code, parent, instance in [("015518", "015299", "1548362"), ("018066", "018064", "1548363")]:
        identity = identities.get(code); obj = documents.get(instance)
        if not identity or identity["currency"] != "USD" or identity["parent_code"] != parent or obj is None:
            continue
        s = obj.text()
        phrases = ["本基金美元销售币种在本公司直销电子交易平台的申购、定期定额申购业务仍暂停办理",
                   "本基金各销售币种在本公司直销柜台及代销机构仍暂停办理申购及定期定额申购业务"]
        if not all(p in s for p in phrases):
            continue
        evs = [obj.evidence(p, locator="USD-specific carried full suspension; original USD start date is not stated here") for p in phrases]
        if all(evs):
            out[code] = dict(share_code=code, parent_code=parent, state="FULLY_SUSPENDED",
                             effective_date=None, document_date=evs[0]["document_date"],
                             instance_id=instance, share_class=identity["share_class"], share_currency="USD",
                             date_limitation="2026-08-10 is the new CNY suspension start, not the original USD start; not transferred to USD",
                             binding_method="RAW_VERIFIED_EXACT_LEGAL_USD_IDENTITY_PLUS_SAME_FUND_EXPLICIT_USD_CONTINUATION",
                             provenance=evs + identity["provenance"])
    return out


def non_override_proof(instance, obj, event):
    if instance == "1588878":
        s = obj.text()
        ps = [r"自(" + DATE + r")\(含当日\)起取消.{0,120}?24亿元总规模上限",
              r"直销渠道单日[^。;]{0,100}?累计金额限制为([\d,.]+)元\(不含[\d,.]+元\)\(A类、C类份额合并计算\)"]
        matches = [re.search(p, s) for p in ps]
        if all(matches) and event["limit_amount"] == float(matches[1][1]) and event["aggregation"].startswith("COMBINED_"):
            return [obj.evidence(m[0], event["effective_date"], "Later removal of total-scale ceiling explicitly keeps identical direct-sales A/C combined amount") for m in matches]
    if instance == "1592653" and event["share_code"] in ("000055", "006480"):
        ps = ["人民币份额恢复申购", "交易代码270042006479021778000055006480", "是是是--"]
        if all(p in obj.text() for p in ps):
            return [obj.evidence(p, locator="RMB-only restoration; exact USD columns are '-' and do not restore USD") for p in ps]
    return None


def calendar_proof(instance, obj):
    if instance not in {"1411046", "1413003", "1408553", "1408555"}:
        return None
    s = obj.text()
    if instance == "1411046":
        pairs = re.findall(r"(?m)^\s*(\d{1,2})\s+(\d{1,2})\s+美国", "\n".join(obj.layout_pages))
        dates = [f"2026-{int(m):02d}-{int(d):02d}" for m, d in pairs]
        table = re.search(r"月份日期节日名称(.*?)如本基金因其他原因", s)
        phrases = [table[0] if table else "", "并自下列节假日的下一开放日恢复本基金的上述业务",
                   "如本基金因其他原因暂停申购、赎回或有其他交易状态限制的,具体业务办理以相关公告为准"]
    elif instance == "1413003":
        dates = [f"2026-{int(m):02d}-{int(d):02d}" for m, d in re.findall(r"2026/(\d{1,2})/(\d{1,2})", s)]
        table = re.search(r"日期节假日市场(.*?)第2页", s)
        phrases = [table[1] if table else "", "并自下一开放日恢复本基金上述业务",
                   "A类美元现汇基金份额(基金代码:040048)已暂停申购等业务的办理"]
    else:
        dates = [date(d) for d in re.findall(DATE, s) if d.startswith("2026年")]
        table = re.search(r"境外主要市场节假日暂停原因(.*?)纳斯达克证券交易所", s)
        phrases = [table[1] if table else "", "并将自该境外主要投资市场节假日的下一开放日恢复办理上述业务",
                   "如本基金因其他原因暂停申购、赎回、定期定额投资及大额申购业务或有其他交易状态限制的,具体业务办理以相关公告为准"]
    if len(set(dates)) != 7 or AS_OF in dates or not all(p and p in s for p in phrases):
        return None
    evs = [obj.evidence(p, locator="Full annual calendar; 2026-10-18 not a listed foreign-market closure and persistent other-reason restrictions remain controlling") for p in phrases]
    return dict(dates=sorted(set(dates)), provenance=evs) if all(evs) else None


def catalogue_groups(raws):
    groups = defaultdict(list)
    for o in raws:
        if "advanced_search_report.do" not in o.url:
            continue
        q = parse_qs(urlparse(o.url).query)
        if "aoData" not in q:
            continue
        a = {x["name"]: str(x["value"]) for x in json.loads(q["aoData"][0])}
        if a.get("reportType") != "FC" or a.get("endUploadDate") != AS_OF:
            continue
        if not str(o.r.get("retrieved_at", "")).startswith(AS_OF):
            continue
        d = json.loads(o.body.decode("utf-8-sig"))
        groups[(a.get("fundCode"), a.get("startUploadDate"), a.get("endUploadDate"))].append((o, a, d))
    return groups


def chain_for(parent, event, groups, documents, parsed_instances):
    eligible = []
    for (code, start, end), pages in groups.items():
        if code != parent or not start or start > (event["document_date"] or event["effective_date"]):
            continue
        totals = {int(d.get("iTotalDisplayRecords", d.get("iTotalRecords", -1))) for _, _, d in pages}
        if len(totals) != 1 or min(totals) < 0:
            continue
        total = next(iter(totals)); positions = {}; provenance = []
        for o, a, d in pages:
            offset = int(a.get("iDisplayStart", 0))
            if len(d.get("aaData", [])) > int(a.get("iDisplayLength", 0)):
                continue
            for index, row in enumerate(d.get("aaData", []), offset):
                if index in positions and positions[index] != row:
                    positions[index] = None
                else:
                    positions[index] = row
            provenance.append(o.evidence('"iTotalRecords":' + str(d.get("iTotalRecords")), locator="EID FC catalogue pagination and complete bounded transaction notice index"))
        if set(positions) != set(range(total)) or any(v is None for v in positions.values()):
            continue
        eligible.append((start, total, list(positions.values()), provenance))
    if not eligible:
        return dict(complete=False, reason="NO_COMPLETE_BOUNDED_CURRENT_CATALOGUE", cutoff=AS_OF, blockers=[], provenance=[])
    start, total, rows, provenance = min(eligible, key=lambda x: x[0])
    blockers = []; exclusions = []
    for row in rows:
        instance = str(row.get("uploadInfoId")); title = norm(row.get("reportName", ""))
        sent = str(row.get("reportSendDate") or row.get("uploadDate") or "")
        calendar = "节假日" in title or "休市" in title
        relevant = bool(re.search(r"申购|定期定额|定投|总规模", title))
        if not relevant:
            exclusions.append(dict(instance_id=instance, reason="CATALOGUE_TITLE_NOT_SUBSCRIPTION_OR_LIMIT", title=title)); continue
        named_class = re.search(r"([A-Z])类份额", title)
        if named_class and event.get("share_class") and named_class[1] != event["share_class"]:
            exclusions.append(dict(instance_id=instance, reason="EXPLICIT_OTHER_CLASS_IN_CATALOGUE_TITLE_AND_RAW_VERIFIED_LEGAL_CLASS", title=title)); continue
        # Earlier non-calendar notices cannot override a later effective control.
        if sent and event["document_date"] and sent < event["document_date"] and not calendar:
            exclusions.append(dict(instance_id=instance, reason="PREDATES_CONTROLLING_DOCUMENT", title=title)); continue
        if instance in parsed_instances or instance == event.get("latest_continuation_instance_id"):
            continue
        obj = documents.get(instance)
        if obj is None:
            blockers.append(dict(instance_id=instance, title=title, reason="LATER_OR_CALENDAR_NOTICE_RAW_NOT_RETAINED")); continue
        body = obj.text(); table = code_table(body)
        if table and event["share_code"] not in table and re.search(r"[A-Z]类(?:基金)?份额", title):
            exclusions.append(dict(instance_id=instance, reason="EXPLICIT_OTHER_CLASS_CODE_TABLE", title=title)); continue
        if calendar:
            proof = calendar_proof(instance, obj)
            if proof:
                provenance.extend(proof["provenance"])
                exclusions.append(dict(instance_id=instance, reason="ANNUAL_CALENDAR_EXPLICITLY_PARSED_NO_ASOF_CLOSURE_AND_NO_OVERRIDE_OF_PERSISTENT_RESTRICTIONS", calendar_dates=proof["dates"], title=title)); continue
            blockers.append(dict(instance_id=instance, title=title, reason="CALENDAR_SCOPE_AND_RESUMPTION_NOT_PARSED")); continue
        proof = non_override_proof(instance, obj, event)
        if proof and all(proof):
            provenance.extend(proof)
            exclusions.append(dict(instance_id=instance, reason="RAW_VERIFIED_LATER_NOTICE_DOES_NOT_OVERRIDE_THIS_EXACT_SHARE_CONTROL", title=title)); continue
        blockers.append(dict(instance_id=instance, title=title, reason="LATER_TRANSACTION_NOTICE_SEMANTICS_NOT_PARSED"))
    return dict(complete=not blockers, reason=None if not blockers else "NO_CURRENT_STATE_CHAIN",
                start_date=start, cutoff=AS_OF, total_catalogue_rows=total,
                blockers=blockers, exclusions=exclusions, provenance=provenance,
                scope="Complete EID FC own-fund bounded catalogue only; not an assertion about the entire EID platform")


def main():
    # Business freeze is only a two-column target vector, never a source of values.
    with (HERE / "FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv").open(encoding="utf-8-sig", newline="") as f:
        targets = [{k: r[k] for k in ("share_code", "parent_code")} for r in csv.DictReader(f)]
    assert len(targets) == 79 and len({r["share_code"] for r in targets}) == 79
    manifest_bytes = (HERE / (PREFIX + "-request-manifest.jsonl")).read_bytes()
    manifest_hash = hashlib.sha256(manifest_bytes).hexdigest()
    receipts = [json.loads(l) for l in manifest_bytes.decode("utf-8").splitlines() if l.strip()]
    raws = []; documents = {}; invalid = []
    for r in receipts:
        if r.get("http_status") != 200 or not r.get("raw_path"):
            continue
        try:
            o = Raw(r)
        except (AssertionError, OSError) as e:
            invalid.append(dict(request_id=r.get("request_id"), reason=type(e).__name__)); continue
        raws.append(o)
        instance = parse_qs(urlparse(o.url).query).get("instanceid", [None])[0]
        if instance and o.body.startswith(b"%PDF-"):
            documents[instance] = o
    events = defaultdict(list); parsed_instances = set(); failures = []
    identities = verified_identities(raws)
    for rule in recipes():
        obj = documents.get(rule["instance"])
        if obj is None:
            failures.append(dict(instance_id=rule["instance"], reason="RECIPE_PDF_NOT_RETAINED")); continue
        es, error = extract_rule(rule, obj, identities)
        if error:
            failures.append(dict(instance_id=rule["instance"], reason=error)); continue
        if not es:
            failures.append(dict(instance_id=rule["instance"], reason="EXACT_SHARE_CODE_NOT_BOUND")); continue
        parsed_instances.add(rule["instance"])
        for event in es:
            events[event["share_code"]].append(event)
    continuation_anchors(events, documents)
    carried = carried_usd_assertions(identities, documents)
    for code, assertion in carried.items():
        for e in events[code]:
            if e["instance_id"] in ("1392652", "1392428"):
                e["document_date"] = assertion["document_date"]
                e["latest_continuation_instance_id"] = assertion["instance_id"]
                e["provenance"].extend(assertion["provenance"])
                e["date_semantics"] = "EXPLICIT_RETAINED_ORIGINAL_ONSET_AND_LATER_CURRENT_CONTINUATION; COMPLETE_CATALOGUE_CHAIN_FROM_CONTINUATION_ANCHOR; NO_UNOBSERVED_INTERMEDIATE_HISTORY_CLAIM"
    groups = catalogue_groups(raws)
    cells = []
    for t in sorted(targets, key=lambda r: r["share_code"]):
        acquired = sorted(events[t["share_code"]], key=lambda e: (e["effective_date"], e["document_date"] or "", e["instance_id"]))
        applicable = [e for e in acquired if e["effective_date"] <= AS_OF]
        latest = applicable[-1] if applicable else None
        assertion = carried.get(t["share_code"]) if latest is None else None
        chain = chain_for(t["parent_code"], latest or assertion, groups, documents, parsed_instances) if latest or assertion else dict(complete=False, reason="NO_EXACT_SHARE_CURRENT_TRANSACTION_EVIDENCE", blockers=[], provenance=[])
        for field in ("PURCHASE_STATUS", "PURCHASE_LIMIT"):
            formal = latest is not None and chain["complete"]
            value = None
            if formal:
                if field == "PURCHASE_STATUS":
                    value = dict(purchase_status=latest["state"], effective_date=latest["effective_date"],
                                 assessment_cutoff=AS_OF, channel_scope=latest["channel_scope"],
                                 exact_share_code=t["share_code"], current_confirmation_document_date=latest["document_date"],
                                 date_semantics=latest.get("date_semantics", "EXPLICIT_ONSET_PLUS_COMPLETE_BOUNDED_CATALOGUE_CHAIN"))
                elif latest["state"] == "FULLY_SUSPENDED":
                    value = dict(applicability="NOT_APPLICABLE_WHILE_FULLY_SUSPENDED", limit_amount=None,
                                 effective_date=latest["effective_date"], assessment_cutoff=AS_OF,
                                 current_confirmation_document_date=latest["document_date"],
                                 reason="Current exact-share full subscription suspension proven by same EID chain")
                elif latest["limit_amount"] is not None:
                    value = {k: latest[k] for k in ("limit_amount", "currency", "aggregation", "transactions_combined", "channel_scope", "effective_date", "exact_scope_codes")}
                    value.update(applicability="APPLICABLE", limit_comparison="EXACT_REJECTION_AND_THRESHOLD_BOUNDARY_AS_QUOTED_IN_PROVENANCE", assessment_cutoff=AS_OF)
                else:
                    formal = False
            reason = None if formal else ("NO_VERIFIABLE_EFFECTIVE_DATE_FOR_CARRIED_USD_SUSPENSION" if assertion and chain["complete"] else chain.get("reason") or "NO_CURRENT_LIMIT_SEMANTICS")
            provenance = (latest["provenance"] + latest.get("identity_bridge", []) if latest else assertion["provenance"] if assertion else []) + chain.get("provenance", [])
            cells.append(dict(**t, field_group=field, assessment="FORMAL_V1" if formal else "EID_ONLY_MISSING",
                              normalized_output=value, missing_reason=reason,
                              parser_recipe_id=RECIPE, parser_version=VERSION,
                              provenance=provenance, current_chain=chain,
                              acquired_transaction_candidates=acquired + ([assertion] if assertion else []),
                              searched_eid_paths=list(dict.fromkeys(p["canonical_url"] for p in provenance)),
                              input_manifest_sha256=manifest_hash,
                              missing_reason_scope="Retained bounded EID evidence/parsed chain only; no claim that EID has no such field" if not formal else None))
    assert len(cells) == 158 and len({(r["share_code"], r["field_group"]) for r in cells}) == 158
    output = HERE / (PREFIX + "-transaction-cells.json")
    output.write_text(json.dumps(cells, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    counts = Counter(c["assessment"] for c in cells)
    reasons = Counter(c["missing_reason"] for c in cells if c["assessment"] != "FORMAL_V1")
    lines = ["# EID transaction extraction audit", "", f"As of: {AS_OF}; recipe: {RECIPE} / {VERSION}.", "",
             f"79 exact shares × 2 fields = 158 cells; FORMAL_V1={counts['FORMAL_V1']}, EID_ONLY_MISSING={counts['EID_ONLY_MISSING']}.", "",
             "本脚本只从freeze读取share_code/parent_code目标。所有值重新从manifest记录的EID raw PDF提取，body SHA256逐件核验，literal quote再次验证。未访问网络，未读旧manager值，未改业务分类。", "",
             "当前性要求同日取得、截至2026-10-18的完整分页FC own-fund catalogue，以及exact code、effective date和后续实质公告语义链。未读/未解析的后续公告或calendar保持缺口。完整有界FC查询不代表全EID平台不存在字段。未来生效公告不覆盖Oct18当前；全停limit的N/A只随已证明的current全停计算。", "",
             "华泰柏瑞5元为A/C/I合并，宝盈10元为每一类份额；万家直销100元与代销10元分开；建信A/C人民币直销50元与普通渠道10元分开；CNY/USD及各类代码分别绑定。", "",
             "华夏美元015518/018066原始全币种公告1392652/1392428明确列USD exact code与2025-11-24起始；同基金EID法律精确代码/USD身份桥接至8/7公告‘美元仍暂停’，并从8/7当前确认anchor经完整有界catalogue检至Oct18。未把CNY 8/10新暂停日期借给USD，不声称未观测中间历史始终不变。汇添富过渡迁移公告未被误解为所有原直销服务已经终止。", "",
             f"Input request manifest snapshot SHA256: `{manifest_hash}`; verified legal exact identity bridges: {len(identities)}.", "",
             "## Counts", "", "```json", json.dumps(dict(reasons), ensure_ascii=False, indent=2), "```", "",
             "## Per-share result", "", "| Share | Parent | Status | Limit | Missing reason |", "| --- | --- | --- | --- | --- |"]
    for i in range(0, len(cells), 2):
        a, b = cells[i:i+2]
        sv = a["normalized_output"] or {}; lv = b["normalized_output"] or {}
        lines.append(f"| {a['share_code']} | {a['parent_code']} | {sv.get('purchase_status', a['assessment'])} | {lv.get('limit_amount') if lv.get('applicability') == 'APPLICABLE' else lv.get('applicability', b['assessment'])} {lv.get('currency', '')} | {a['missing_reason'] or b['missing_reason'] or ''} |")
    lines += ["", "## Recipe failures / evidence blockers", "", "```json", json.dumps(dict(invalid_raws=invalid, recipe_failures=failures), ensure_ascii=False, indent=2), "```", "", "每格JSON保留acquired_transaction_candidates、逐项provenance与current_chain blockers/exclusions。候选有证据但当前链未证实仍为EID_ONLY_MISSING。脚本可在manifest增量后原命令重跑，只重写本cells与audit两份输出。"]
    (HERE / (PREFIX + "-transaction-audit.md")).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(dict(cells=len(cells), assessments=dict(counts), missing_reasons=dict(reasons), recipe_failures=failures, invalid_raws=invalid), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
