"""Read exact report identities and NAV fractions from positioned PDF cells."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from importlib.util import find_spec
import json
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

from .eid_transport import MAX_BYTES
from .fund_portfolio_transport import check_code


@dataclass(frozen=True)
class Position:
    instrument_kind: str
    market: str
    security_id: str
    name: str
    weight_of_nav: Decimal


@dataclass(frozen=True)
class Report:
    parent_code: str
    share_codes: tuple[str, ...]
    report_type: str
    report_end_date: date
    holdings: tuple[Position, ...]
    target_etf: Position | None


class _Line(list):
    """Preserve the public sequence of x/text pairs plus its physical baseline."""
    def __init__(self, page, y, cells):
        super().__init__(cells)
        self.page = page
        self.y = y


def extract_layout(body):
    if type(body) is not bytes or not body.startswith(b'%PDF-') or len(body) > MAX_BYTES:
        raise ValueError('PORTFOLIO_PDF_BOUND')
    worker = Path(__file__).with_name('fund_portfolio_pdf_worker.py')
    packages = Path(find_spec('pypdf').origin).resolve().parent.parent
    try:
        result = subprocess.run([sys.executable, '-I', '-S', '-B', str(worker), str(packages)],
                                input=body, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=45, env={})
    except subprocess.TimeoutExpired as exc:
        raise ValueError('PORTFOLIO_PDF_TIMEOUT') from exc
    if result.returncode or not result.stdout or len(result.stdout) > MAX_BYTES:
        raise ValueError('PORTFOLIO_PDF_LAYOUT')
    return [[_Line(index, y, cells) for y, cells in page]
            for index, page in enumerate(json.loads(result.stdout))]


def compact(value):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', value))


def _calendar_text(text):
    digits = compact(text).translate(str.maketrans('〇○零一二三四五六七八九', '000123456789'))

    def tens(match):
        return str(int(match[1] or '1') * 10 + int(match[2] or '0'))

    return re.sub(r'(?<=[年月])([1-3]?)十([1-9]?)(?=[月日])', tens, digits)


def period(title):
    match = re.search(r'(20[0-9]{2})年?(?:第?([1-4])季度|(中期|半年度|年度))报告', _calendar_text(title))
    if not match:
        raise ValueError('PORTFOLIO_TITLE')
    if match[2]:
        month = 3 * int(match[2])
        kind = 'FB030'
    else:
        month = 12 if match[3] == '年度' else 6
        kind = 'FB010'
    return kind, date(int(match[1]), month, 31 if month in (3, 12) else 30)


def _cover(lines, full_lines=()):
    # A running title can follow the manager block, just above section one.
    cover = []
    for line in lines:
        if line.startswith(('§1', '§2', '2.1基金基本情况')):
            break
        if (re.fullmatch(r'第[0-9]+页共[0-9]+页', line)
                or re.match(r'基金(?:管理|托管)人:', line) and not re.search('年|季度|报告期末', line)):
            continue
        cover.append(line)
    header = _calendar_text(''.join(cover))
    # Running headers on pages 2+ repeat the exact full title unbroken when cover digits float.
    try:
        kind, end = period(header)
    except ValueError:
        running = next((l for l in full_lines if re.search(r'(?:季度|年度|中期)报告$', l)), '')
        kind, end = period(running or header)
    date_pattern = r'(20[0-9]{2})年([0-9]{1,2})月([0-9]{1,2})日'
    declared = re.findall(r'报告期末(?:日期)?:?' + date_pattern, header)
    # Publication and review dates are distinct from the portfolio date.
    cleaned = re.sub(r'(?:送出|披露|复核|签署)(?:报告)?日期:?' + date_pattern, '', header)
    dates = {date(int(y), int(m), int(d)) for y, m, d in
             (declared or re.findall(date_pattern, cleaned))}
    if not dates and full_lines:
        sec1 = _calendar_text(''.join(full_lines[:80]))
        m = re.search(r'本报告期自' + date_pattern + r'(?:起)?至' + date_pattern + r'止?', sec1)
        if m:
            dates = {date(int(m[4]), int(m[5]), int(m[6]))}
    if dates != {end}:
        raise ValueError('PORTFOLIO_END_DATE')
    return kind, end


_CLASS_LABEL = r'下属(?:分级基金|各类基金份额|基金份额|各级基金份额)(?:的)?(?:交易)?代码'
_CODE_LABEL = re.compile(r'(?:基金主代码|' + _CLASS_LABEL + r'):?')


def _align_name(rows, lines, index):
    """Join right-column text above and below a centered 基金名称 label."""
    line = rows[index][0]
    left = line[0][0]
    values = {index: lines[index].removeprefix('基金名称').lstrip(':')}
    for direction in (-1, 1):
        for step in range(1, 4):
            k = index + direction * step
            if not 0 <= k < len(rows) or rows[k][0][0][0] < left + 60:
                break
            if not lines[k] or re.fullmatch(r'[0-9]{6}', lines[k]):
                break
            values[k] = lines[k]
    for k in values:
        lines[k] = ''
    lines[index] = '基金名称' + ''.join(values[k] for k in sorted(values))


def _align_codes(rows):
    """Reassemble a label and its right-hand code cells within a single field."""
    lines = [text for _, text in rows]
    claimed = set()
    for i, (line, text) in enumerate(rows):
        if text.startswith('基金名称'):
            _align_name(rows, lines, i)
            continue
        if not text.startswith(('基金主', '下属')):
            continue
        left = line[0][0]
        # CJK glyph runs may start several characters into the label. An
        # inline code can also start before the usual 100pt field boundary.
        boundary = min([left + 100] + [x for x, t in line if x > left and compact(t).isdigit()])
        label = ''
        candidates = []
        for j in range(i, min(i+3, len(rows))):
            parts = rows[j][0]
            label += ''.join(compact(t) for x, t in parts if x < boundary)
            if _CODE_LABEL.fullmatch(label):
                break
        else:
            continue  # Inline label and code or a different field.
        for direction, edge in ((-1, i), (1, j)):
            for step in (1, 2):
                k = edge + direction * step
                if not 0 <= k < len(rows) or rows[k][0][0][0] < boundary:
                    break  # Never cross another left-column label.
                if k in claimed:
                    continue
                if direction == 1 and k + 1 < len(rows) and rows[k + 1][0][0][0] < boundary and candidates:
                    # Value immediately preceding the next left-column label belongs to it when upward match exists.
                    continue
                if re.fullmatch(r'(?:[0-9]{6})+', lines[k]):
                    candidates.append((k, lines[k]))
        inline = ''.join(compact(t) for parts, _ in rows[i:j+1] for x, t in parts if x >= boundary)
        if inline:
            # An adjacent single main code is not a second class roster.
            candidates = [(k, c) for k, c in candidates if c != inline[:6]]
            candidates.append((i, inline))
        if label.startswith('基金主代码'):
            candidates = [(k, c) for k, c in candidates if len(c) == 6]
        if len(candidates) != 1 or not re.fullmatch(r'(?:[0-9]{6})+', candidates[0][1]):
            raise ValueError('PORTFOLIO_AMBIGUOUS_CODE')
        k, codes = candidates[0]
        claimed.add(k)
        lines[k] = ''
        lines[i:j+1] = [label + codes] + [''] * (j-i)
    return '\n'.join(s for s in lines if s)


def _identity(rows, lines, share, parent):
    starts = [i for i, s in enumerate(lines) if re.match(r'^(?:§?2[.、]?基金(?:产品概况|简介)|2\.1基金基本情况)', s)]
    if not starts:
        raise ValueError('PORTFOLIO_SECTION_2')
    start = starts[-1]
    stop = next((i for i in range(start + 1, len(lines))
                 if re.match(r'^(?:§?3[.、]?主要|3\.1|2\.[2-9]|§?[58]\.)', lines[i])), len(lines))
    section = _align_codes(rows[start:stop])
    main, *target = re.split(r'2\.1\.1目标(?:ETF|基金)(?:的)?基本情况', section, flags=re.I)
    codes = re.findall(r'基金主代码:?([0-9]{6})(?![0-9])', main)
    if codes != [parent] or len(target) > 1:
        raise ValueError('PORTFOLIO_PARENT')
    labels = re.findall(_CLASS_LABEL + r':?([0-9]+)', main)
    if labels:
        if len(labels) != 1 or len(labels[0]) % 6:
            raise ValueError('PORTFOLIO_CLASSES')
        shares = tuple(re.findall('[0-9]{6}', labels[0]))
    elif '下属' in main or '各类基金份额代码' in main:
        raise ValueError('PORTFOLIO_CLASSES')
    else:
        shares = (parent,)
    if share not in shares or parent not in shares or len(set(shares)) != len(shares):
        raise ValueError('PORTFOLIO_SHARE')
    if not target:
        return shares, None, stop
    codes = re.findall(r'基金主代码:?([0-9]{6})(?![0-9])', target[0])
    names = re.findall(r'基金名称:?(.{2,160}?)(?=基金简称|基金主代码|基金运作方式|场内简称|交易代码|\n|$)', target[0])
    if len(codes) != 1 or codes[0] in (*shares, parent) or len(names) != 1:
        raise ValueError('PORTFOLIO_TARGET_IDENTITY')
    return shares, (codes[0], names[0]), stop


def _security(code, exchange):
    suffix = r'(?:US|UW|UN|UQ|UA|UP|UR)' if any(s in exchange for s in ('美国', '纽约', '纳斯达克', 'NYSE', 'NASDAQ', 'US')) else 'US'
    code = re.sub(r'\s+' + suffix + '$', '.US', code.upper())
    code = compact(code)
    if re.fullmatch('[0-9]{6}(?:[.](?:SH|SZ|BJ))?', code):
        return 'CN', code[:6]
    if re.fullmatch(r'[0-9]{1,5}(?:\.?HK)?', code) and (
            code.endswith('HK') or '香港' in exchange or len(code) == 5):
        return 'HK', code.removesuffix('HK').rstrip('.').zfill(5)
    if re.fullmatch(r'[A-Z]{1,6}(?:[.-][A-Z])?(?:\.US)?', code):
        if exchange and not any(s in exchange for s in ('美国', '纽约', '纳斯达克', 'NYSE', 'NASDAQ', 'US')):
            raise ValueError('PORTFOLIO_MARKET')
        return 'US', code.removesuffix('.US')
    raise ValueError('PORTFOLIO_SECURITY')


def _etf_name(name):
    return re.sub(r'交易型开放式指数证券投资基金$', 'ETF', compact(name))


def clean_security_name(name):
    return re.sub(r'(?<=[\u3400-\u9fff])\s+|\s+(?=[\u3400-\u9fff])', '', re.sub(r'\s+', ' ', name.strip()))


def _position(cells, kind, target):
    raw = compact(cells['weight'])
    if not re.fullmatch(r'[0-9]{1,3}(?:\.[0-9]{1,8})?%?', raw):
        raise ValueError('PORTFOLIO_PERCENT')
    weight = Decimal(raw.rstrip('%')) / 100
    if weight > 1:
        raise ValueError('PORTFOLIO_PERCENT')
    code = cells.get('code', '')
    name = cells.get('name', '').strip()
    if kind == 'EQUITY':
        name = clean_security_name(name)
    if kind == 'TARGET':
        if not target or _etf_name(name) != _etf_name(target[1]) or code and compact(code) != target[0]:
            raise ValueError('PORTFOLIO_TARGET_MISMATCH')
        return Position('FUND', 'CN', target[0], name, weight)
    if kind == 'FUND':
        if not name:
            raise ValueError('PORTFOLIO_FUND_NAME')
        # Many FOFs disclose only the legal name. Do not manufacture a ticker.
        if not code:
            return Position(kind, 'FUND', compact(name).upper(), name, weight)
    market, security = _security(code, compact(cells.get('exchange', '')))
    return Position(kind, market, security, name, weight)


_UNIT = re.compile(r'(?:\((?:%|股|份|元|人民币元)\)|(?:人民币)?元\)|%|\(|\))+')
_HEADER_WORDS = (
    '序号', '证券代码', '股票代码', '基金代码', '公司名称', '英文', '中文', '股票名称',
    '公司名称英文', '公司名称中文', '基金名称', '基金类型', '基金运作方式', '基金管理人名称',
    '所在证券市场', '证券交易所', '所属国家地区', '数量股', '持有份额', '公允价值人民币元',
    '占基金资产净值的比例', '占基金资产净值比例',
)


def _header_fragment(line):
    # A single data cell (including a Chinese company name) ends the header.
    for _, value in line:
        text = re.sub(r'[()%/、]', '', compact(value))
        if text and not _UNIT.fullmatch(compact(value)) and not any(text in word for word in _HEADER_WORDS):
            return False
    return True


def _columns(header, kind):
    # Associate wrapped labels by x before interpreting their text. A NAV
    # denominator in the caption or a neighbouring column is insufficient.
    groups, units = [], []
    for line in header:
        for x, text in line:
            if _UNIT.fullmatch(compact(text)):
                units.append((x, compact(text)))
                continue
            nearby = [g for g in groups if abs(g[0] - x) <= 14]
            if nearby:
                min(nearby, key=lambda g: abs(g[0] - x))[1] += compact(text)
            else:
                groups.append([x, compact(text)])
    groups.sort()
    for x, unit in units:
        # A centered suffix can be far from the left edge of a wide column.
        # It must never introduce another horizontal boundary.
        column = next((g for g in reversed(groups) if -5 <= x - g[0] <= 135), None)
        if column is not None:
            column[1] += unit
    indices = {}
    for i, (x, label) in enumerate(groups):
        if re.fullmatch(r'占基金资产净值(?:的)?比例(?:[(（]?(?:%|％)?[)）]?)?', label):
            key = 'weight'
            weight_x = x
        elif '代码' in label:
            key = 'code'
        elif ('名称' in label or label == '股票简称') and '中文' not in label and '管理人' not in label:
            key = 'name'
        elif '市场' in label or '交易所' in label:
            key = 'exchange'
        elif '公允价值' in label:
            key = 'value'
        elif label == '序号':
            key = 'rank'
        else:
            continue
        if key in indices:
            raise ValueError('PORTFOLIO_AMBIGUOUS_COLUMN')
        indices[key] = i
    edges = [-float('inf')]
    for i in range(1, len(groups)):
        left, right = groups[i-1][0], groups[i][0]
        edge = (left + right) / 2
        # Wrapped target names can fill most of the gap between centered
        # labels. Reserve the outer quarter for rank or unmapped metadata.
        if kind == 'TARGET':
            if indices.get('name') == i and indices.get('rank') == i-1:
                edge = (left + edge) / 2
            elif indices.get('name') == i-1 and i not in indices.values():
                edge = (edge + right) / 2
        edges.append(edge)
    edges.append(float('inf'))
    columns = {key: (edges[i], edges[i+1]) for key, i in indices.items()}
    if 'weight' not in columns:
        raise ValueError('PORTFOLIO_NAV_DENOMINATOR')
    if 'value' in columns and columns['value'][1] == columns['weight'][0]:
        # A right-aligned amount can wrap its cents past the two headers'
        # midpoint. Keep the adjacent NAV column close to its own label.
        boundary = max(columns['weight'][0], weight_x - 14)
        columns['value'] = columns['value'][0], boundary
        columns['weight'] = boundary, columns['weight'][1]
    if 'rank' not in columns or ('code' if kind == 'EQUITY' else 'name') not in columns:
        raise ValueError('PORTFOLIO_COLUMNS')
    return columns


def _table_lines(rows, kind):
    # Remove repeated headers before joining fragments across page boundaries.
    headers = []
    for index, (_, text) in enumerate(rows):
        if text.startswith(('注', '本基金', '合计', '说明')):
            rows = rows[:index]
            break
        if not text.startswith('序'):
            continue
        top = index
        while top > max(0, index - 8) and _header_fragment(rows[top-1][0]):
            top -= 1
        headers.append((top, index))
    for (top, rank), (stop, _) in zip(headers, headers[1:] + [(len(rows), None)]):
        end = rank + 1
        while end < stop and _header_fragment(rows[end][0]):
            end += 1
        columns = _columns([line for line, _ in rows[top:end]], kind)
        for line, _ in rows[end:stop]:
            parts = {}
            for key, (left, right) in columns.items():
                value = ' '.join(t.strip() for x, t in line if left <= x < right)
                if value and (key != 'rank' or re.fullmatch('[0-9]+', compact(value))):
                    parts[key] = value
            if parts:
                if isinstance(line, _Line):
                    parts['baseline'] = (line.page, line.y)
                yield parts


def _weights(parts):
    """Keep each printed percentage independent, joining only decimal continuations."""
    spans = []
    for i, row in enumerate(parts):
        if 'weight' not in row:
            continue
        raw = compact(row['weight'])
        if spans:
            first, last, prev = spans[-1]
            if (prev.endswith('.') or raw.startswith('.') or raw == '%'
                    or re.fullmatch(r'[0-9]+\.[0-9]', prev) and re.fullmatch('[0-9]%?', raw)
                    and not row.keys() & {'code', 'rank', 'value'}):
                if any('rank' in p for p in parts[last+1:i+1]) and 'rank' in parts[first]:
                    raise ValueError('PORTFOLIO_PERCENT')
                spans[-1] = first, i, prev + raw
                continue
        spans.append((i, i, raw))
    return spans


def _rank_groups(parts, ranks, spans, kind):
    """Match ordered NAV cells to ranks; a centered rank may span two classes."""
    if len(spans) < len(ranks) or not ranks or kind != 'EQUITY' and len(spans) != len(ranks):
        raise ValueError('PORTFOLIO_PERCENT')
    if len(spans) == len(ranks):
        return [[s] for s in spans]
    groups = [[] for _ in ranks]
    aligned = {first for first, _, _ in spans}
    index = 0
    for span in spans:
        first, last, _ = span
        while index+1 < len(ranks):
            a, b = ranks[index:index+2]
            before, after = first - a, b - last
            # Page-local y coordinates restart at the top of every page.
            if ('baseline' in parts[a] and
                    len({parts[k]['baseline'][0] for k in (a, b, first, last)}) == 1):
                before = parts[a]['baseline'][1] - parts[first]['baseline'][1]
                after = parts[last]['baseline'][1] - parts[b]['baseline'][1]
            if before < after:
                break
            if before == after:
                # A rank already aligned to a NAV cell should not absorb a
                # neighbouring class belonging to a vertically centered rank.
                if a in aligned and b in aligned and 'name' not in parts[first]:
                    break
                if (a in aligned) == (b in aligned):
                    raise ValueError('PORTFOLIO_CLASS_ALIGNMENT')
                if b in aligned:
                    break
            index += 1
        groups[index].append(span)
    if any(not 1 <= len(g) <= 2 for g in groups):
        raise ValueError('PORTFOLIO_CLASS_ALIGNMENT')
    return groups


def _boundary(parts, left, right):
    # Prefer a complete monetary cell followed by a new one. Long wrapped
    # values and tickers can extend past the center of the intervening space.
    cut = (left + right) // 2 + 1
    if 'baseline' in parts[left] and 'baseline' in parts[right]:
        page, top = parts[left]['baseline']
        last_page, bottom = parts[right]['baseline']
        if page == last_page:
            cut = next(i for i in range(left+1, right+1)
                       if parts[i]['baseline'][1] < (top + bottom) / 2)
    for i in range(left, right):
        if 'value' in parts[i] and re.search(r'\.[0-9]{2}$', compact(parts[i]['value'])):
            for j in range(i+1, right+1):
                if 'value' in parts[j]:
                    return max(i+1, min(cut, j))
    return cut


def _positions(block, spans, kind, target):
    name = ' '.join(row['name'] for row in block if 'name' in row)
    split = len(block)
    if len(spans) == 2:
        split = _boundary(block, spans[0][1], spans[1][0])
    start = 0
    for i, (_, _, raw) in enumerate(spans):
        end = split if i == 0 else len(block)
        rows = block[start:end]
        cells = dict(name=name, weight=raw)
        for key in ('code', 'exchange'):
            cells[key] = ' '.join(row[key] for row in rows if key in row)
        # Never turn two separate securities into one syntactically valid
        # short ticker when the second percentage is missing.
        amounts = [compact(row['value']) for row in rows if 'value' in row]
        if sum(bool(re.fullmatch(r'[0-9,]+\.[0-9]{2}', v)) for v in amounts) > 1:
            raise ValueError('PORTFOLIO_CLASS_INCOMPLETE')
        if len(spans) > 1 and (not cells['code'] or not any('value' in row for row in rows)):
            raise ValueError('PORTFOLIO_CLASS_INCOMPLETE')
        yield _position(cells, kind, target)
        start = end


def _table(rows, kind, target):
    parts = list(_table_lines(rows, kind))
    ranks = [i for i, row in enumerate(parts) if 'rank' in row]
    if not parts and any('未持有' in text or text in ('无', '无。') for _, text in rows):
        return []
    for number, index in enumerate(ranks, 1):
        if compact(parts[index]['rank']) != str(number):
            raise ValueError('PORTFOLIO_SEQUENCE')
    groups = _rank_groups(parts, ranks, _weights(parts), kind)
    result = []
    start = 0
    for i, group in enumerate(groups):
        stop = len(parts)
        if i+1 < len(groups):
            left = max(ranks[i], group[-1][1])
            right = min(ranks[i+1], groups[i+1][0][0])
            if left >= right:
                raise ValueError('PORTFOLIO_ROW_ALIGNMENT')
            stop = _boundary(parts, left, right)
        spans = [(a-start, b-start, raw) for a, b, raw in group]
        result.extend(_positions(parts[start:stop], spans, kind, target))
        start = stop
    if not result and not any('未持有' in text or text in ('无', '无。') for _, text in rows):
        raise ValueError('PORTFOLIO_TABLE_EMPTY')
    return result


def parse_layout(pages, *, share_code, parent_code):
    check_code(share_code)
    check_code(parent_code)
    rows = []
    in_body = False
    raw_lines = []
    for page_index, page in enumerate(pages):
        for index, line in enumerate(page):
            text = compact(''.join(t for _, t in line))
            raw_lines.append(text)
            in_body |= text.startswith(('§1', '§2', '2.1基金基本情况'))
            if (not text or re.fullmatch(r'第[0-9]+页(?:共(?:[0-9]+页)?)?|共[0-9]+页', text)
                    or len(raw_lines) > 1 and re.fullmatch(r'[0-9]+页', text)
                    and re.fullmatch(r'第[0-9]+页共', raw_lines[-2])
                    or index == len(page)-1 and text == str(page_index+1) and 270 < line[0][0] < 325
                    or in_body and re.search(r'(?:季度|年度|中期)报告$', text)):
                continue
            rows.append((line, text))
    lines = [text for _, text in rows]
    kind, end = _cover(lines, raw_lines)
    shares, target, next_section = _identity(rows, lines, share_code, parent_code)
    headings = [i for i, text in enumerate(lines) if re.match(
        r'^(?:§[0-9]+|[0-9]{1,2}(?:\.[0-9]{1,2})+)[\u3400-\u9fff]', text)]
    holdings = []
    etf = None
    for start, stop in zip(headings, headings[1:] + [len(lines)]):
        if not re.match(r'^[58]\.', lines[start]) or start < next_section:
            continue
        section = rows[start+1:stop]
        caption = lines[start]
        for _, part in section[:2]:
            if '明细' in caption or part.startswith('序'):
                break
            caption += part
        if '明细' not in caption or '...' in caption or '期末' not in caption:
            continue
        if '目标基金' in caption or '目标ETF' in caption:
            category = 'TARGET'
        elif '基金投资明细' in caption:
            category = 'FUND'
        elif re.search(r'(?:股票(?:及存托凭证)?|权益)(?:投资)?明细', caption):
            category = 'EQUITY'
        else:
            continue
        if (stop < len(lines) and lines[stop].startswith(re.match(r'^[0-9.]+', lines[start])[0] + '.')
                and not any(text.startswith('序') for _, text in section)):
            continue
        positions = _table(section, category, target)
        if category == 'TARGET':
            if etf or len(positions) != 1:
                raise ValueError('PORTFOLIO_TARGET_ROWS')
            etf = positions[0]
        holdings.extend(positions)
    if bool(target) != bool(etf) or not holdings:
        raise ValueError('PORTFOLIO_INCOMPLETE')
    if len({(p.instrument_kind, p.market, p.security_id) for p in holdings}) != len(holdings):
        raise ValueError('PORTFOLIO_DUPLICATE')
    return Report(parent_code, shares, kind, end, tuple(holdings), etf)


def parse_report(body, *, share_code, parent_code):
    return parse_layout(extract_layout(body), share_code=share_code, parent_code=parent_code)
