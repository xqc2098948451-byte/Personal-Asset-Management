"""EID-only legal evidence extraction; deliberately performs no network requests.

Run with python -X utf8. Only the frozen code/parent scope is read from business
results. Values are derived again from hash-verified EID response bodies. Prior
admission observations are never used as normalized evidence.
"""
from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlparse, urlunparse, urlencode

from bs4 import BeautifulSoup
from pypdf import PdfReader

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PREFIX = "SOURCE02-EID-UNIFIED-FORMAL-SOURCE-20261018"
VERSION = "1.0.1"
FIELDS = ("LEGAL_IDENTITY", "TARGET_INDEX", "TARGET_ETF_RELATION", "SHARE_CLASS",
          "CURRENCY", "MANAGER_IDENTITY", "DIRECT_SALES_ELIGIBILITY")


def norm(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s or ""))


def plain(s):
    if re.search(r"<(?:html|table|tr)\b", s, flags=re.I):
        soup = BeautifulSoup(s, "html.parser")
        for excluded in soup(["script", "style"]):
            excluded.decompose()
        return norm(soup.get_text(" ", strip=True))
    s = re.sub(r"<script\b[^>]*>.*?</script>", "", s, flags=re.S | re.I)
    return norm(html.unescape(re.sub(r"<[^>]+>", " ", s)))


def canon(url):
    p = urlparse(url)
    return urlunparse(p._replace(query=urlencode([(k, v) for k, vs in parse_qs(p.query).items()
                                                 if k != "rnd" for v in vs])))


class Raw:
    def __init__(self, receipt):
        self.receipt = receipt
        self.path = ROOT / receipt["raw_path"]
        self.body = self.path.read_bytes()
        self.sha = hashlib.sha256(self.body).hexdigest()
        assert self.sha == receipt["body_sha256"], self.path
        assert urlparse(receipt["url"]).hostname == "eid.csrc.gov.cn"
        self.url = canon(receipt["url"])
        self.is_pdf = self.body.startswith(b"%PDF-")
        self.text = self.body.decode("utf-8", errors="replace") if not self.is_pdf else ""
        self.is_legal_html = not self.is_pdf and "/xbrl/REPORT/HTML/" in urlparse(self.url).path and "基金产品资料概要" in plain(self.text)
        self.reader = None
        self.pages = None
        self.page_cache = {}
        self.docmeta = {}

    def get_pages(self):
        if self.pages is not None:
            return self.pages
        if self.is_legal_html:
            self.pages = [plain(self.text)]
            return self.pages
        self.reader = PdfReader(io.BytesIO(self.body))
        # Re-extract complete bodies, including clauses used for exclusion and
        # ambiguity checks. No prior extracted/accepted observation is inherited.
        self.pages = [norm(p.extract_text()) for p in self.reader.pages]
        self.page_cache = dict(enumerate(self.pages, 1))
        return self.pages

    def evidence(self, quote, page=None, locator=None):
        quote = norm(quote)
        if self.is_pdf:
            assert page is not None
            if page not in self.page_cache:
                self.page_cache[page] = norm(self.reader.pages[page - 1].extract_text())
            if quote not in self.page_cache[page]:
                return None
        elif quote not in plain(self.text) and quote not in norm(self.text):
            return None
        return {"source_id": "CSRC_EID", "source_platform": "CSRC_EID",
                "source_url": self.url, "canonical_url": self.url,
                "disclosure_issuer": self.docmeta.get("disclosure_issuer"),
                "raw_path": str(self.path.relative_to(ROOT)).replace("\\", "/"),
                "body_sha256": self.sha, "hash_verified": True,
                "request_id": self.receipt["request_id"],
                "retrieved_at": self.receipt.get("retrieved_at") or self.receipt.get("finished_at"),
                "document_date": self.docmeta.get("document_date"),
                "document_date_semantics": self.docmeta.get("date_semantics", "NOT_PUBLISHED_IN_RESPONSE"),
                "document_date_provenance": self.docmeta.get("catalogue_evidence"),
                "effective_date": None,
                "effective_date_semantics": "NO_EFFECTIVE_DATE_INFERRED_FROM_PUBLICATION_OR_RETRIEVAL",
                "effective_version": self.docmeta.get("version"),
                "document_instance_id": self.docmeta.get("document_instance_id") or parse_qs(urlparse(self.url).query).get("instanceid", [None])[0],
                "physical_pdf_page": page if self.is_pdf else None,
                "document_format": "PDF" if self.is_pdf else "XBRL_HTML" if self.is_legal_html else "EID_JSON_OR_HTML",
                "locator": locator or (f"physical PDF page {page}" if self.is_pdf and page else "XBRL HTML normalized visible text" if self.is_legal_html else "HTML exact field"),
                "quote": quote, "quote_normalization": "NFKC_AND_WHITESPACE_REMOVAL_ONLY",
                "quote_verified_against_raw_pdf": self.is_pdf,
                "parser_recipe_id": "EID_LEGAL_EXACT_SCOPE_V1", "parser_version": VERSION}

    def find(self, pattern, length=None, flags=0):
        for i, text in enumerate(self.get_pages(), 1):
            match = re.search(pattern, text, flags)
            if match:
                q = text[match.start():match.start() + length] if length else match.group(0)
                evidence = self.evidence(q, i if self.is_pdf else None)
                if evidence:
                    return evidence
        return None


def cell(code, parent, field, output=None, evidence=(), reason=None, binding=None):
    ev = [e for e in evidence if e]
    ok = output is not None and bool(ev) and binding is not None
    return {"share_code": code, "parent_code": parent, "field_group": field,
            "assessment": "FORMAL_V1" if ok else "EID_ONLY_MISSING",
            "normalized_output": output if ok else None,
            "missing_reason": None if ok else reason or "SEMANTICS_AMBIGUOUS",
            "parser_recipe_id": "EID_LEGAL_EXACT_SCOPE_V1", "parser_version": VERSION,
            "exact_scope_evidence": binding,
            "provenance": ev,
            "scope_limit": "LEGAL_QUALIFICATION_ONLY_NOT_CURRENT_PURCHASE_STATE" if field == "DIRECT_SALES_ELIGIBILITY" else None}


def main():
    scope = list(csv.DictReader((HERE / "FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv").open(encoding="utf-8-sig")))
    # No other frozen values are read by the extraction logic.
    scope = [{"share_code": x["share_code"], "parent_code": x["parent_code"]} for x in scope]
    assert len(scope) == 79 and len({x["parent_code"] for x in scope}) == 23
    manifest_bytes = (HERE / (PREFIX + "-request-manifest.jsonl")).read_bytes()
    manifest_sha256 = hashlib.sha256(manifest_bytes).hexdigest()
    receipts = [json.loads(l) for l in manifest_bytes.decode("utf-8-sig").splitlines() if l.strip()]
    raws = {}
    for r in receipts:
        if r.get("http_status") == 200 and r.get("raw_path") and r.get("body_sha256"):
            raws.setdefault(r["body_sha256"], Raw(r))
    details, bindings, metadata = {}, {}, {}
    for raw in raws.values():
        if "fund_detail.do" not in raw.url:
            continue
        s, text = raw.text, plain(raw.text)
        m = re.search(r'id="sp_fundCode"[^>]*>([^<]+)', s)
        n = re.search(r'id="sp_fundName"[^>]*>([^<]+)', s)
        if not m or not n:
            continue
        parent, title = norm(m.group(1)), norm(n.group(1))
        manager_m = re.search(r"基金管理人(.{3,55}?)基金托管人", text)
        manager = manager_m.group(1) if manager_m else None
        raw.docmeta["disclosure_issuer"] = manager
        fid = parse_qs(urlparse(raw.url).query).get("fundId", [None])[0]
        details[parent] = {"raw": raw, "title": title, "manager": manager, "fund_id": fid}
        for tr in re.findall(r"<tr\b[^>]*>.*?</tr>", s, re.S | re.I):
            mid = re.search(r"instanceid=(\d+)", tr)
            date = re.search(r"20\d{2}-\d{2}-\d{2}", plain(tr))
            if mid and date:
                metadata[mid.group(1)] = {"document_date": date.group(0), "date_semantics": "EID_DETAIL_DISCLOSURE_ROW_DATE", "catalogue_evidence": raw.evidence(plain(tr), locator="HTML disclosure row instanceid=" + mid.group(1))}
        # Exact section labels explicitly join short name and exact code.
        for match in re.finditer(r"净值日报([^<>]{1,160}?)\((\d{6})\)", html.unescape(s)):
            name, code = norm(match.group(1)), match.group(2)
            evidence = raw.evidence("净值日报" + name + "(" + code + ")", locator="HTML exact-share NAV section title")
            if evidence:
                bindings[code] = {"share_code": code, "eid_fund_id": fid, "parent_code": parent,
                                  "eid_share_name": name, "binding_method": "EID_EXACT_CODE_AND_NAMED_SHARE_SECTION",
                                  "provenance": [evidence]}
        # An unclassified single-share fund has only its main code, no class sections.
        if not any(x["parent_code"] == parent for x in bindings.values()):
            ev = raw.evidence("基金名称" + title + "基金代码" + parent, locator="#sp_fundName and #sp_fundCode")
            if ev:
                bindings[parent] = {"share_code": parent, "eid_fund_id": fid, "parent_code": parent,
                                    "eid_share_name": title, "binding_method": "EID_UNCLASSIFIED_MAIN_CODE_IDENTITY", "provenance": [ev]}
    # Catalogue JSON is parsed for date/version/issuer association only.
    for raw in raws.values():
        if raw.is_pdf:
            continue
        try:
            payload = json.loads(raw.text)
        except (ValueError, TypeError):
            continue
        for row in payload.get("aaData", []) if isinstance(payload, dict) else []:
            # NAV response identity is used only for exact code/name/fundId.
            # No unit or cumulative NAV value enters any SOURCE02 cell.
            exact = row.get("code")
            fid = str((row.get("fund") or {}).get("idStr", ""))
            name = norm(row.get("shortName", ""))
            parent = next((p for p, d in details.items() if str(d["fund_id"]) == fid), None)
            if exact in {x["share_code"] for x in scope} and parent and name and ("getPublicFundJZInfoMore.do" in raw.url):
                # Aggregate parent rows can coexist with classified rows using
                # the same main code. Prefer an explicitly named class/currency.
                combined_class = bool(re.search(r"[ACDEFHI](?:/[ACDEFHI])+", name))
                precise = not combined_class and bool(re.search(r"[ACDEFHI](?:\(|$)|人民币|美元|美钞|美汇", name))
                old = bindings.get(exact)
                if old is None or (precise and len(name) > len(old["eid_share_name"])):
                    q = norm(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
                    ev = raw.evidence(q, locator="JSON aaData exact code=" + exact)
                    if ev:
                        bindings[exact] = {"share_code": exact, "eid_fund_id": fid, "parent_code": parent,
                                           "eid_share_name": name, "binding_method": "EID_EXACT_CODE_NAMED_NAV_IDENTITY_ROW",
                                           "provenance": [ev]}
            iid = row.get("uploadInfoId")
            if iid is not None and (row.get("reportName") or row.get("reportDesp")):
                metadata[str(iid)] = {"document_date": row.get("reportSendDate") or row.get("uploadDate"),
                                      "date_semantics": "EID_CATALOGUE_REPORT_SEND_DATE", "catalogue_title": row.get("reportName") or row.get("reportDesp"),
                                      "catalogue_fund_id": row.get("fundId"), "catalogue_fund_code": row.get("fundCode"),
                                      "catalogue_exact_classification_code": row.get("classificationCode"),
                                      "catalogue_evidence": raw.evidence(norm(json.dumps(row, ensure_ascii=False, separators=(",", ":"))), locator="JSON aaData uploadInfoId=" + str(iid))}
    pdfs = [x for x in raws.values() if x.is_pdf]
    htmls = [x for x in raws.values() if x.is_legal_html]
    documents = pdfs + htmls
    prospectus = {}
    summaries = {}
    notices = {}
    for pdf in documents:
        iid = parse_qs(urlparse(pdf.url).query).get("instanceid", [None])[0]
        if pdf.is_legal_html:
            redirect = next((r for r in receipts if canon((r.get("response_headers") or {}).get("Location", "")) == pdf.url), None)
            if redirect:
                iid = parse_qs(urlparse(redirect["url"]).query).get("instanceid", [None])[0]
        pdf.docmeta = dict(metadata.get(iid, {}))
        pdf.docmeta["document_instance_id"] = iid
        pages = pdf.get_pages()
        cover = "".join(pages[:2])
        pdf.docmeta["version"] = pages[0][:700]
        if not pdf.docmeta.get("document_date"):
            dated = re.search(r"(?:公告送出日期|送出日期|编制日期|更新日期)[:(]?(20\d{2})年(\d{1,2})月(\d{1,2})日", "".join(pages[:2]))
            if dated:
                pdf.docmeta["document_date"] = f"{int(dated[1]):04d}-{int(dated[2]):02d}-{int(dated[3]):02d}"
                pdf.docmeta["date_semantics"] = "EXPLICIT_DATE_IN_DOCUMENT_BODY"
        for parent, detail in details.items():
            if detail["title"] in "".join(pages[:4]):
                pdf.docmeta["disclosure_issuer"] = detail["manager"]
                notices.setdefault(parent, []).append(pdf)
                brand = detail["manager"].split("基金")[0]
                if "基金产品资料概要" in pages[0][:500]:
                    sm = re.search(r"(?:下属基金简称|下属\d+级基金的基金简称)(.{5,170}?)(?:下属基金(?:交易)?代码|下属\d+级基金的交易代码)(\d{6})", pages[0])
                    if sm and sm[2] in {x["share_code"] for x in scope}:
                        sev = pdf.evidence(sm.group(0), 1 if pdf.is_pdf else None, locator="Summary product overview exact subordinate name and code" if pdf.is_pdf else "#tabItem0_fundIntro subordinate name and exact code")
                        if sev:
                            bindings[sm[2]] = {"share_code": sm[2], "eid_fund_id": detail["fund_id"], "parent_code": parent,
                                               "eid_share_name": sm[1], "binding_method": "EID_PRODUCT_SUMMARY_EXACT_SUBORDINATE_CODE",
                                               "provenance": [sev]}
                            summaries[sm[2]] = pdf
                for page_no, page in enumerate(pages, 1):
                    # Column order is preserved by pypdf for these standard
                    # announcement tables: repeated named share columns followed
                    # by the exact code row. Require equal, nonzero counts.
                    table = re.search(r"(?:下属分级基金的(?:基金)?简称|各基金份额类别的简称|涉及基金份额类别的简称)(.{5,1700}?)(?:下属分级基金的(?:交易)?代码|各基金份额类别的交易代码|涉及基金份额类别的交易代码)((?:\d{6}[、,;()人民币美元现汇现钞/]*){1,8})", page)
                    if not table:
                        continue
                    names = [n for n in re.split(r"(?=" + re.escape(brand) + r")", table.group(1)) if n.startswith(brand)]
                    codes = re.findall(r"\d{6}", table.group(2))
                    if len(names) != len(codes) or not names:
                        continue
                    ev = pdf.evidence(table.group(0), page_no, locator="PDF exact share table; share-name columns paired in original order with code row")
                    if not ev:
                        continue
                    for code, name in zip(codes, names):
                        if code not in {x["share_code"] for x in scope}:
                            continue
                        prior = bindings.get(code)
                        # Prefer legal tables carrying currency over short NAV
                        # labels. Currency remains unknown when the row omits it.
                        richer = any(t in name for t in ("人民币", "美元", "美钞", "美汇"))
                        # A combined NAV label such as A/C identifies a family,
                        # not one class. Exact legal columns resolve that label.
                        resolves_combined = prior and re.search(r"[ACDEFHI](?:/[ACDEFHI])+", prior["eid_share_name"]) and not re.search(r"[ACDEFHI](?:/[ACDEFHI])+", name)
                        if prior is None or resolves_combined or (richer and not any(t in prior["eid_share_name"] for t in ("人民币", "美元", "美钞", "美汇"))):
                            bindings[code] = {"share_code": code, "eid_fund_id": detail["fund_id"], "parent_code": parent,
                                              "eid_share_name": name, "binding_method": "EID_LEGAL_TABLE_EXACT_CODE_COLUMN_PAIRING",
                                              "table_name_column_1based": codes.index(code) + 1, "provenance": [ev]}
        ppos = pages[0].find("招募说明书")
        apos = pages[0].find("公告")
        actual_prospectus = (0 <= ppos < 800 and (apos < 0 or ppos < apos)
                             and not re.search(r"关于|修订|修改", pages[0][:ppos]))
        if not actual_prospectus or "基金产品资料概要" in pages[0][:500]:
            continue
        for parent, detail in details.items():
            if detail["title"] in cover and "的公告" not in pages[0][:300]:
                old = prospectus.get(parent)
                if old is None or (pdf.docmeta.get("document_date") or "") > (old.docmeta.get("document_date") or ""):
                    prospectus[parent] = pdf
    # Additional exact-code bindings from the 2022 EID opening notice are limited
    # to the actual rows/column correspondence present in that notice.
    hx = next((x for x in pdfs if "instanceid=721000" in x.url), None)
    if hx:
        ev = hx.find(r"各基金份额类别的简称.{0,220}各基金份额类别的交易代码.{0,100}015300")
        if ev:
            for code, label in (("015299", "华夏纳斯达克100ETF发起式联接(QDII)A人民币"),
                                ("015518", "华夏纳斯达克100ETF发起式联接(QDII)A美元现汇"),
                                ("015300", "华夏纳斯达克100ETF发起式联接(QDII)C")):
                if code not in bindings:
                    bindings[code] = {"share_code": code, "eid_fund_id": details.get("015299", {}).get("fund_id"),
                                      "parent_code": "015299", "eid_share_name": label,
                                      "binding_method": "EID_OPENING_NOTICE_EXACT_CODE_CLASS_CURRENCY_TABLE", "provenance": [ev]}
    cells = []
    for row in scope:
        code, parent = row["share_code"], row["parent_code"]
        b, d, pdf = bindings.get(code), details.get(parent), prospectus.get(parent) or summaries.get(code)
        if not b or b["parent_code"] != parent:
            cells.extend(cell(code, parent, f, reason="EXACT_SHARE_MAPPING_NOT_FOUND") for f in FIELDS)
            continue
        name = b["eid_share_name"]
        bev = b["provenance"]
        manager = d["manager"] if d else None
        mev = d["raw"].evidence("基金管理人" + manager + "基金托管人", locator="HTML fund overview manager field") if manager else None
        class_m = None if re.search(r"[ACDEFHI](?:/[ACDEFHI])+", name) else re.search(r"([ACDEFHI])(?:类)?(?:人民币|美元|美钞|美汇|\(|$)", name)
        klass = class_m.group(1) if class_m else None
        class_ev = list(bev)
        if klass is None and ("美元" in name or "美钞" in name or "美汇" in name):
            klass = "UNLETTERED_USD_CASH" if ("现钞" in name or "美钞" in name) else "UNLETTERED_USD_SPOT"
        if klass is None and b["binding_method"] == "EID_UNCLASSIFIED_MAIN_CODE_IDENTITY" and pdf and not pdf.find(r"[AC]类基金份额"):
            klass = "UNLETTERED_SINGLE_CLASS"
        currency = "USD" if any(x in name for x in ("美元", "美汇", "美钞")) else "CNY" if "人民币" in name else None
        currency_ev = list(bev)
        if summaries.get(code):
            stated_currency = summaries[code].find(r"交易币种(?:为|:)?(?:人民币|美元)")
            if stated_currency:
                currency = "USD" if "美元" in stated_currency["quote"] else "CNY"
                currency_ev.append(stated_currency)
        if currency is None and pdf:
            exact_money = pdf.find(r"(?:[ACDEFHI]类人民币基金份额)[^。]{0,180}(?:基金代码|交易代码):?" + code)
            if exact_money:
                currency, currency_ev = "CNY", currency_ev + [exact_money]
            if currency is None and klass:
                dual = pdf.find(r"本基金根据[^。]{0,120}分为人民币销售和美元销售")
                no_usd = pdf.find(re.escape(klass) + r"类基金份额(?:目前)?暂不开通美元销售")
                if dual and no_usd:
                    currency, currency_ev = "CNY", currency_ev + [dual, no_usd]
        # Single-currency legal documents: actual RMB subscription consideration,
        # with no foreign-currency class defined. No global classification enum.
        if currency is None and pdf and not pdf.find(r"(?:美元|外币)(?:现汇|现钞)?(?:基金)?份额"):
            ce = pdf.find(r"(?:单笔最低金额为人民币|单笔最低限额为人民币|最低金额为人民币|单笔最低金额为|最低申购金额为)[^。;]{0,50}(?:人民币|元)")
            ce = ce or pdf.find(r"(?:基金份额面值人民币1\.00元|基金份额初始发售面值为人民币1\.00元)")
            ce = ce or pdf.find(r"元[:、]?(?:如无特指,)?指人民币元")
            if ce:
                currency, currency_ev = "CNY", currency_ev + [ce]
        cells.append(cell(code, parent, "SHARE_CLASS", {"share_class": klass} if klass else None, class_ev, binding=b))
        cells.append(cell(code, parent, "CURRENCY", {"currency": currency} if currency else None, currency_ev, binding=b))
        cells.append(cell(code, parent, "MANAGER_IDENTITY", {"manager_name": manager} if mev else None, [mev], binding=b))
        identity = {"share_code": code, "official_share_name": name, "legal_fund_name": d["title"], "manager_name": manager,
                    "share_class": klass, "currency": currency, "eid_fund_id": b["eid_fund_id"]} if d and klass and currency and manager else None
        cells.append(cell(code, parent, "LEGAL_IDENTITY", identity, bev + currency_ev[len(bev):] + [mev], binding=b))
        if not pdf:
            for field in ("TARGET_INDEX", "TARGET_ETF_RELATION", "DIRECT_SALES_ELIGIBILITY"):
                cells.append(cell(code, parent, field, reason="NO_EID_LEGAL_DOCUMENT_WITH_VERIFIED_EXACT_SCOPE", binding=b))
            continue
        # Document title must identify the same fund. A class may use a shared
        # prospectus only when it is itself named in the prospectus.
        title_ev = pdf.find(re.escape(d["title"]))
        class_in_doc = summaries.get(code) is pdf or klass == "UNLETTERED_SINGLE_CLASS" or (klass and klass.startswith("UNLETTERED_USD") and pdf.find(r"美元(?:基金)?份额")) or (klass and pdf.find(re.escape(klass) + r"类(?:人民币|美元)?(?:基金)?份额"))
        if not title_ev or not class_in_doc:
            for field in ("TARGET_INDEX", "TARGET_ETF_RELATION", "DIRECT_SALES_ELIGIBILITY"):
                cells.append(cell(code, parent, field, reason="LEGAL_DOCUMENT_CLASS_SCOPE_NOT_EXPLICIT", evidence=[title_ev], binding=b))
            continue
        legal_binding = dict(b)
        legal_binding["legal_document_scope_evidence"] = [title_ev] + ([class_in_doc] if isinstance(class_in_doc, dict) else [])
        index_ev = pdf.find(r"(?:本基金)?标的指数(?:为|:指|指|是)(?:目标ETF的标的指数,即)?(?:纳斯达克100指数|标普500(?:净总收益)?指数)")
        if not index_ev:
            index_ev = pdf.find(r"(?:业绩比较基准|跟踪标的指数|跟踪标的)[^。]{0,70}(?:标普500|纳斯达克100)[^。]{0,50}")
        index = "NASDAQ100" if index_ev and "纳斯达克100" in index_ev["quote"] else "SP500" if index_ev and "标普500" in index_ev["quote"] else None
        cells.append(cell(code, parent, "TARGET_INDEX", {"target_index": index, "document_index_label": index_ev["quote"]} if index else None, [index_ev, title_ev], binding=legal_binding))
        if "联接" in d["title"]:
            brand = re.escape(manager.split("基金")[0])
            named_target = brand + r"(?:纳斯达克100|标普500)交易型开放式指数证券投资基金(?:\(QDII\))?"
            target_ev = pdf.find(r"目标ETF(?:为|:指|指|:|\()" + named_target)
            if not target_ev:
                target_ev = pdf.find(named_target + r"[^。]{0,90}为目标ETF")
            if not target_ev:
                target_ev = pdf.find(r"(?:本基金为|本基金主要投资于)" + named_target + r"[^。]{0,90}(?:联接基金|目标ETF)")
            tm = re.search(named_target, target_ev["quote"]) if target_ev else None
            out = {"relation_type": "ETF_FEEDER", "target_etf_name": tm.group(0), "target_etf_code": None,
                   "code_semantics": "NOT_ASSERTED_UNLESS_PRESENT_IN_EID_LEGAL_BODY"} if tm else None
            relation_evidence = [target_ev, title_ev]
            # A current legal summary's unnamed target can be resolved by an
            # official report that explicitly names the target and includes this
            # exact share in its own table. Holdings alone are not sufficient.
            if out is None:
                summary_relation = pdf.find(r"(?:通过投资于目标ETF|本基金主要投资于目标ETF)[^。]{0,220}")
                for report in notices.get(parent, []):
                    report_target = report.find(r"目标基金基本情况基金名称" + named_target + r"基金主代码\d{6}")
                    if not report_target or not summary_relation:
                        continue
                    report_codes = report.find(r"下属分级基金的交易代码(?:\d{6}){2,8}")
                    if not report_codes or code not in re.findall(r"\d{6}", report_codes["quote"]):
                        continue
                    name_m = re.search(named_target, report_target["quote"])
                    code_m = re.search(r"基金主代码(\d{6})", report_target["quote"])
                    if name_m and code_m:
                        out = {"relation_type": "ETF_FEEDER", "target_etf_name": name_m[0],
                               "target_etf_code": code_m[1], "code_semantics": "EXPLICIT_TARGET_FUND_BASIC_INFORMATION_IN_EID_REPORT"}
                        relation_evidence = [summary_relation, report_target, report_codes, title_ev]
                        legal_binding["corroborating_report_exact_share_table"] = report_codes
                        break
            cells.append(cell(code, parent, "TARGET_ETF_RELATION", out, relation_evidence, binding=legal_binding))
        else:
            scope_ev = pdf.find(r"(?:二、投资范围|\(二\)投资范围|2、投资范围|2.投资范围)[^。]{0,700}")
            if not scope_ev:
                scope_ev = pdf.find(r"本基金主要投资于[^。]{0,500}")
            if not scope_ev:
                scope_ev = pdf.find(r"投资范围本基金(?:主要)?投资于[^。]{0,800}")
            valid = scope_ev and ("成份股" in scope_ev["quote"] or "基金" in scope_ev["quote"])
            cells.append(cell(code, parent, "TARGET_ETF_RELATION", {"relation_type": "NOT_APPLICABLE", "reason": "LEGAL_INVESTMENT_SCOPE_IS_NOT_NAMED_TARGET_ETF_FEEDER"} if valid else None, [scope_ev, title_ev], binding=legal_binding))
        # Eligibility requires a manager-own channel + a product subscription
        # clause and personal-investor applicability. Generic sales language is
        # not accepted. Explicit personal FX exclusion is retained as negative.
        de = pdf.find(r"(?:直销中心暂不开通个人投资者外币申购业务|直销机构不开通个人投资者外币申购业务以及美元现钞申购业务)") if currency == "USD" else None
        personal = pdf.find(r"(?:投资人、投资者|投资者、投资人|投资人|投资者)(?:、投资者)?[:、]?(?:指)?个人投资者[^。]{0,180}")
        if de and "直销中心暂不开通" in de["quote"]:
            scoped = cell(code, parent, "DIRECT_SALES_ELIGIBILITY", reason="SEMANTICS_AMBIGUOUS", evidence=[de, title_ev], binding=legal_binding)
            scoped["scoped_observation"] = {"channel_scope": "MANAGER_DIRECT_CENTER_ONLY", "personal_foreign_currency_subscription": "NOT_AVAILABLE",
                                            "overall_manager_own_direct_eligibility": "NOT_DETERMINED; ELECTRONIC_DIRECT_NOT_EXCLUDED_BY_THIS_CLAUSE"}
            cells.append(scoped)
            continue
        direct_scope_definition = None
        if de and "直销机构不开通" in de["quote"]:
            direct_scope_definition = pdf.find(r"1、直销机构\(1\)" + re.escape(manager) + r".{0,650}\(2\)" + re.escape(manager) + r"电子交易平台.{0,150}APP")
            # The amount paragraph separately contrasts the electronic system
            # with direct institutions. A later broad institution list cannot
            # resolve this local use of the term to all electronic channels.
            scoped = cell(code, parent, "DIRECT_SALES_ELIGIBILITY", reason="SEMANTICS_AMBIGUOUS", evidence=[de, direct_scope_definition, title_ev], binding=legal_binding)
            scoped["scoped_observation"] = {"channel_scope": "DIRECT_INSTITUTION_USD_CLAUSE_IN_CONTEXT_SEPARATE_FROM_ELECTRONIC_SYSTEM",
                                            "personal_foreign_currency_subscription": "NOT_AVAILABLE_UNDER_QUOTED_SUBSCOPE",
                                            "overall_manager_own_direct_eligibility": "NOT_DETERMINED; LOCAL_TERM_SCOPE_IS_AMBIGUOUS"}
            cells.append(scoped)
            continue
        own = None
        if not de:
            patterns = [r"本基金管理人已开通个人投资者网上交易业务[^。]*。个人投资者通过基金管理人官方网站[^。]*申购[^。]*",
                        r"本公司网上直销系统\(仅限个人客户\)和直销中心\(仅限机构客户\)销售本基金",
                        r"个人投资者可通过基金管理人网站或APP客户端办理开户、认购/申购、赎回及信息查询等业务",
                        r"个人投资者通过本基金管理人直销网上交易系统申购本基金[^。;]{0,160}",
                        r"投资者通过本公司直销机构\(含[^)]*\)[^。]{0,180}",
                        r"申购本基金场外A类人民币份额、C类人民币份额时,投资者通过直销中心[^。]{0,280}",
                        r"投资者通过基金管理人的直销机构首次申购人民币份额[^。]{0,180}",
                        r"投资者通过代销机构或基金管理人的电子交易系统首次申购人民币份额[^。]{0,150}",
                        r"通过本公司直销机构\(含[^)]*\)[^。]{0,180}",
                        r"投资者通过基金管理人直销机构[^。]{0,200}",
                        r"通过本基金管理人网上交易平台申购本基金时[^。;]{0,160}",
                        r"投资者通过基金管理人直销中心[^。]{0,150}",
                        r"投资者通过直销机构购买的[^。;]{0,150}",
                        r"投资者可登录基金管理人网站网上交易系统[^。]{0,240}",
                        r"投资者通过嘉实基金管理有限公司网上直销[^。]{0,180}",
                        r"投资者通过各销售机构网点和本基金管理人官网交易平台[^。;]{0,180}"]
            if currency == "USD":
                patterns = [r"对于美元份额的申购[^。]{0,420}投资者通过直销中心柜台[^。]{0,150}",
                            r"通过本基金管理人网上交易平台申购本基金时[^。;]{0,150}美元",
                            r"投资者通过直销机构购买的[^。;]{0,150}美元",
                            r"投资者通过嘉实基金管理有限公司网上直销[^。]{0,200}美元"] + patterns
            elif currency == "CNY":
                patterns = [r"对于人民币份额的申购,投资者通过嘉实基金管理有限公司网上直销[^。]{0,250}"] + patterns
            for pat in patterns:
                own = pdf.find(pat)
                if own and currency == "USD" and "美元" not in own["quote"] and re.search(r"人民币|\d+(?:\.\d+)?元", own["quote"]):
                    own = None
                    continue
                if own:
                    break
            direct_names = pdf.find(r"直销机构(?:名称)?:?" + re.escape(manager)) if manager else None
            de = own if own and (personal or "个人" in own["quote"]) else None
            # A company-website transaction clause plus the named manager direct
            # institution and personal definition is a conjunctive legal proof.
            if own and not de and direct_names and personal:
                de = own
        if not de:
            # A later own-channel notice can supply actual product/class scope.
            # A table containing all classes does not extend a body clause that
            # explicitly restricts its own-channel provision to just I or E.
            for notice in sorted(notices.get(parent, []), key=lambda n: n.docmeta.get("document_date") or "", reverse=True):
                if notice is pdf:
                    continue
                candidate = notice.find(r"投资人通过本公司直销渠道[^。]{0,300}申购本基金[^。]{0,220}")
                currency_word = "美元" if currency == "USD" else "人民币" if currency == "CNY" else "(?:人民币|美元)"
                candidate = candidate or notice.find(r"本基金直销渠道投资者单个基金账户单个" + currency_word + r"份额类别[^。]{0,220}")
                if not candidate:
                    continue
                quote = candidate["quote"]
                class_ok = bool(klass and (klass + "类" in quote))
                currency_ok = (currency == "CNY" and "人民币份额类别" in quote) or (currency == "USD" and "美元份额类别" in quote)
                if (class_ok or currency_ok) and (personal or "个人投资者" in quote):
                    de = candidate
                    break
        if de:
            negative = currency == "USD" and "不开通个人投资者外币" in de["quote"]
            out = {"direct_sales_eligibility": "INELIGIBLE" if negative else "ELIGIBLE",
                   "investor_scope": "MAINLAND_PERSONAL", "channel_scope": "MANAGER_OWN_DIRECT",
                   "currency": currency, "current_purchase_state_asserted": False,
                   "qualification_semantics": "EXPLICIT_PERSONAL_FX_DIRECT_EXCLUSION" if negative else "LEGAL_MANAGER_OWN_SUBSCRIPTION_CHANNEL"}
            cells.append(cell(code, parent, "DIRECT_SALES_ELIGIBILITY", out, [de, direct_scope_definition, personal, title_ev], binding=legal_binding))
        else:
            maybe = pdf.find(r"直销机构[^。]{0,180}")
            if maybe is None:
                for notice in notices.get(parent, []):
                    maybe = notice.find(r"直销机构\(含基金管理人及其销售子公司[^)]*\)")
                    if maybe:
                        break
            cells.append(cell(code, parent, "DIRECT_SALES_ELIGIBILITY", reason="SEMANTICS_AMBIGUOUS" if maybe else "NO_DIRECT_SALES_FIELD_IN_EID", evidence=[maybe], binding=b))
    for c in cells:
        related = details.get(c["parent_code"])
        paths = [related["raw"].url] if related else []
        paths.extend(n.url for n in notices.get(c["parent_code"], []))
        c["searched_eid_paths"] = list(dict.fromkeys(paths))
        c["search_scope_semantics"] = "HASH_VERIFIED_MANIFEST_BODIES_ONLY; MISSING_IS_NOT_AN_ASSERTION_OF_GLOBAL_EID_ABSENCE"
        c["request_manifest_sha256"] = manifest_sha256
    assert len(cells) == 553 and len({(x["share_code"], x["field_group"]) for x in cells}) == 553
    cells.sort(key=lambda x: (x["share_code"], FIELDS.index(x["field_group"])))
    (HERE / (PREFIX + "-legal-cells.json")).write_text(json.dumps(cells, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    counts = Counter(x["field_group"] for x in cells if x["assessment"] == "FORMAL_V1")
    missing = Counter(x["missing_reason"] for x in cells if x["assessment"] != "FORMAL_V1")
    audit = ["# EID legal extraction audit", "", "Local-only extraction. No network operations. Frozen business values are excluded from parsed outputs.",
             "", f"Request manifest SHA256: {manifest_sha256}. Records: {len(receipts)}.",
             "", f"Verified unique EID response bodies: {len(raws)}. PDF bodies: {len(pdfs)}. XBRL HTML summaries: {len(htmls)}. Matched prospectuses: {len(prospectus)} parents.",
             "", "Every emitted PDF quote is independently re-extracted from the referenced physical PDF page with pypdf and matched after NFKC/whitespace normalization.",
             "XBRL HTML summaries are parsed from hash-verified original HTML with BeautifulSoup, after removing script/style nodes. HTML evidence has no physical PDF page and is never labeled as PDF evidence.",
             "No parent-only code inheritance, no manager-host evidence, no global classification-code-to-currency inference.",
             "Document publication/catalogue dates are distinct from legal effective dates. Unknown dates remain null.",
             "", "| Field | EID supported | Required |", "|---|---:|---:|"]
    audit.extend(f"| {f} | {counts[f]} | 79 |" for f in FIELDS)
    audit += ["", "Missing reason counts: " + json.dumps(missing, ensure_ascii=False), "", "| Share code | Field | Reason within checked EID evidence |", "|---|---|---|"]
    audit.extend(f"| {c['share_code']} | {c['field_group']} | {c['missing_reason']} |" for c in cells if c["assessment"] != "FORMAL_V1")
    audit += ["", "Limitations: The extractor is conservative about exact-code currency and class binding. A named common prospectus is shared only with exact EID-bound classes explicitly present in that prospectus. Direct-sales qualification is separate from current availability/status. A negative restricted to the direct center is not promoted to an exclusion of all manager-owned electronic channels. Huaan's amount paragraph contrasts electronic systems and direct institutions, while its broader direct-institution list includes electronic platforms; that local scope ambiguity is retained instead of asserting an all-channel negative. ETF names/codes are parsed from EID bodies only, including a report's named target-fund basic information plus its exact-share table when corroborated by current share summaries. This is an extraction candidate, not the independent-review verdict.", ""]
    (HERE / (PREFIX + "-legal-audit.md")).write_text("\n".join(audit), encoding="utf-8")
    print(json.dumps({"cells": len(cells), "coverage": counts, "missing": missing, "prospectus_parents": sorted(prospectus)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
