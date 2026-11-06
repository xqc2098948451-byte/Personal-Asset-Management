"""Strict finite HTML decoders; capture time never substitutes for market date."""
from datetime import date, time
from decimal import Decimal, InvalidOperation, localcontext
from html.parser import HTMLParser
import re
from zoneinfo import ZoneInfo
from pam.core.values import require_utc
from .daily_reference_legacy_contracts import MAX_BYTES, VERSION, feed, source_spec


class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.canonicals, self.frequencies, self.tables, self.units = [], [], [], []
        self.table = self.row = self.cell = None
        self.frequency = None
        self.unit = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonicals.append(attrs.get("href"))
        if tag == "span" and "series-meta-value-frequency" in attrs.get("class", "").split():
            self.frequency = []
        if tag == "span" and "series-meta-value-units" in attrs.get("class", "").split():
            self.unit = []
        if tag == "table":
            if self.table is not None:
                raise ValueError("REFERENCE_NESTED_TABLE")
            self.table = {"id": attrs.get("id"), "rows": []}
        if tag == "tr" and self.table is not None:
            if self.row is not None:
                raise ValueError("REFERENCE_ROW_NESTING")
            self.row = []
        if tag in {"td", "th"} and self.row is not None:
            if self.cell is not None:
                raise ValueError("REFERENCE_CELL_NESTING")
            self.cell = []
        if tag == "br" and self.frequency is not None:
            self.frequency.append(" ")

    def handle_data(self, text):
        if self.cell is not None:
            self.cell.append(text)
        if self.frequency is not None:
            self.frequency.append(text)
        if self.unit is not None:
            self.unit.append(text)

    def handle_endtag(self, tag):
        if tag == "span" and self.unit is not None:
            self.units.append(" ".join("".join(self.unit).split()))
            self.unit = None
        if tag == "span" and self.frequency is not None:
            self.frequencies.append(" ".join("".join(self.frequency).split()))
            self.frequency = None
        if tag in {"td", "th"} and self.cell is not None:
            if self.row is None:
                raise ValueError("REFERENCE_CELL_ORDER")
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        if tag == "tr" and self.row is not None:
            if self.cell is not None:
                raise ValueError("REFERENCE_CELL_UNCLOSED")
            self.table["rows"].append(self.row)
            self.row = None
        if tag == "table" and self.table is not None:
            if self.row is not None or self.cell is not None:
                raise ValueError("REFERENCE_TABLE_UNCLOSED")
            self.tables.append(self.table)
            self.table = None


def _number(text, *, positive=False):
    if not re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,12})?", text):
        raise ValueError("REFERENCE_NUMBER_INVALID")
    try:
        value = Decimal(text.replace(",", ""))
    except InvalidOperation as exc:
        raise ValueError("REFERENCE_NUMBER_INVALID") from exc
    if not value.is_finite() or abs(value) >= Decimal("1e12") or positive and value <= 0:
        raise ValueError("REFERENCE_NUMBER_INVALID")
    return value


def _finished(day, at, *, sge=False):
    local = at.astimezone(ZoneInfo("Asia/Shanghai" if sge else "America/New_York"))
    if day > local.date() or day == local.date() and local.time() < time(18 if sge else 16):
        raise ValueError("REFERENCE_SESSION_UNFINISHED")


def parse_close(feed_key, body, *, captured_at, requested_date=None):
    require_utc(captured_at)
    source_spec(feed_key)
    if type(body) is not bytes or not body or len(body) > MAX_BYTES:
        raise ValueError("REFERENCE_BODY_BOUND")
    page = _Page()
    try:
        page.feed(body.decode("utf-8", errors="strict"))
        page.close()
    except UnicodeError as exc:
        raise ValueError("REFERENCE_ENCODING_INVALID") from exc
    if page.table is not None:
        raise ValueError("REFERENCE_TABLE_TRUNCATED")
    item = feed(feed_key)
    if feed_key != "SGE_AU9999":
        if (page.canonicals != [item["source_url"]] or not page.frequencies
                or {re.sub(r"\s+", "", value) for value in page.frequencies} != {"Daily,Close"}):
            raise ValueError("REFERENCE_SERIES_OR_FREQUENCY_MISMATCH")
        if not page.units or set(page.units) != {"Index"}:
            raise ValueError("REFERENCE_UNIT_MISMATCH")
        tables = [table for table in page.tables if table["id"] == "recent-obs"]
        if len(tables) != 1:
            raise ValueError("REFERENCE_OBSERVATIONS_MISSING")
        values = []
        seen = set()
        for row in tables[0]["rows"]:
            if len(row) < 2:
                continue
            text = row[0].removesuffix(":")
            day = date.fromisoformat(text)
            if text != day.isoformat() or day in seen or values and day >= values[-1][0]:
                raise ValueError("REFERENCE_OBSERVATIONS_ORDER")
            seen.add(day)
            _finished(day, captured_at)
            if row[1] == ".":
                continue
            values.append((day, _number(row[1], positive=True)))
        if len(values) < 2:
            raise ValueError("REFERENCE_PREVIOUS_CLOSE_MISSING")
        (day, close), (previous_day, previous) = values[:2]
        change = close - previous
        with localcontext() as context:
            context.prec = 40
            percent = (change / previous * 100).quantize(Decimal(".000000000001"))
        basis = "PREVIOUS_PUBLISHED_CLOSE"
    else:
        tables = [table for table in page.tables if table["rows"] and table["rows"][0][:8] ==
                  ["日期", "合约", "开盘价", "最高价", "最低价", "收盘价", "涨跌（元）", "涨跌幅"]]
        rows = [row for table in tables for row in table["rows"][1:] if len(row) >= 8 and row[1] == "Au99.99"]
        if len(tables) != 1 or len(rows) != 1 or type(requested_date) is not date:
            raise ValueError("REFERENCE_SGE_EXACT_CLOSE_MISSING")
        row = rows[0]
        day = date.fromisoformat(row[0])
        if row[0] != day.isoformat() or day != requested_date:
            raise ValueError("REFERENCE_REQUEST_DATE_MISMATCH")
        _finished(day, captured_at, sge=True)
        close, change = _number(row[5], positive=True), _number(row[6])
        if not row[7].endswith("%"):
            raise ValueError("REFERENCE_PERCENT_UNIT")
        percent = _number(row[7][:-1])
        previous_day = previous = None
        basis = "SOURCE_REPORTED"
    return dict(version=VERSION, feed_key=feed_key, business_date=day.isoformat(), close=str(close),
        previous_date=previous_day.isoformat() if previous_day else None,
        previous_close=str(previous) if previous is not None else None, change=str(change), change_percent=str(percent),
        change_basis=basis, currency=item["currency"], unit=item["unit"], variant="CLOSE" if feed_key == "SGE_AU9999" else "PRICE")
