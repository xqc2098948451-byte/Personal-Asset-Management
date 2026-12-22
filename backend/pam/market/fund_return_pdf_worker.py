"""Read-only, network-disabled bounded performance-table extraction process."""
from pathlib import Path
import re
import json
import math
import socket
import sys


def denied(*args,**kwargs):
    raise PermissionError('Report PDF worker cannot access the network.')


class PageLayout:
    """Collect horizontal runs only. Ambiguous coordinates disable the hint."""
    def __init__(self):
        self.runs = []
        self.size = 0
        self.valid = True

    def visit(self, text, cm, tm, font, size):
        text = text.strip()
        if not text or not self.valid:
            return
        self.size += len(text)
        if self.size > 100_000 or len(self.runs) >= 5000 or len(text) > 2048:
            self.valid = False
            return
        try:
            x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            if (any(not math.isfinite(v) or abs(v) > 100_000 for v in (x, y))
                    or cm[1] or cm[2] or tm[1] or tm[2] or cm[0]*tm[0] <= 0 or cm[3]*tm[3] <= 0):
                self.valid = False
                return
            self.runs.append((y, x, text))
        except (ArithmeticError, IndexError, TypeError, ValueError):
            self.valid = False

    def rows(self):
        if not self.valid:
            return None
        bands = []
        for y, x, text in sorted(self.runs, reverse=True):
            if not bands or bands[-1][0] - y > 2:
                bands.append((y, []))
            bands[-1][1].append((x, text))
        rows = []
        for _, band in bands:
            band.sort()
            if len(band) > 128 or any(b - a < 0.5 for (a, _), (b, _) in zip(band, band[1:])):
                return None
            rows.append([text for _, text in band])
        return rows


def selected_pages(reader):
    count = len(reader.pages)
    if count <= 24:
        return range(count)
    # Keep the cover and roster. Rank section boundaries and performance
    # rows above generic NAV mentions, including adjacent continuation pages.
    scores = [0] * count
    for index, page in enumerate(reader.pages):
        try:
            text = page.extract_text() or ''
        except Exception:
            text = page.extract_text(extraction_mode='layout') or ''
        if len(text) > 600_000:
            raise OverflowError
        line = ''.join(text.split())
        if re.search(r'(?<![0-9.])[23]\.2\.[12](?![0-9])', line):
            scores[index] = 6
        elif re.search(r'过去(?:三个月|一年)[^%]{0,80}%', line):
            scores[index] = 5
        elif '份额净值增长率' in line:
            scores[index] = 4
        elif re.search(r'净值表现|净值增长率|业绩比较基准|下属分级基金|基金主代码|份额净值', line):
            scores[index] = 2

    def priority(i):
        neighbours = scores[max(0, i-1):i+2]
        return max(scores[i], min(3, max(neighbours)-1))

    return sorted([*range(6), *sorted(range(6, count), key=priority, reverse=True)[:18]])


def main():
    if sys.platform!='win32':
        import resource
        resource.setrlimit(resource.RLIMIT_AS,(192*1024*1024,192*1024*1024))
        resource.setrlimit(resource.RLIMIT_CPU,(15,15))
    socket.socket=socket.create_connection=denied
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from fund_pdf_worker import cascade
    raw=sys.stdin.buffer.read(16*1024*1024+1)
    return cascade(raw, 512, render)


def render(reader, fallback):
    pages = []
    layout = []
    total = 0
    try:
        indices = selected_pages(reader)
    except OverflowError:
        return 4
    for index in indices:
        page=reader.pages[index]
        hints = PageLayout()
        if fallback:
            try:
                page_text = page.extract_text()
            except Exception:
                page_text = None
            page_text = page_text or page.extract_text(extraction_mode='layout') or ''
        else:
            page_text = page.extract_text(visitor_text=hints.visit) or ''
        total += len(page_text) + 3
        if total > 600_000:
            return 4
        pages.append(page_text)
        layout.append(hints.rows())
    if not any(page.strip() for page in pages):
        return 5
    raw_text = ''.join(page + '\n\f\n' for page in pages)
    output = raw_text.encode('utf-8')
    if '--layout' in sys.argv:
        output = b'PAM-TEXT/1\n' + output
    if '--layout' in sys.argv and any(layout):
        payload = json.dumps(dict(version=1, text=raw_text, pages=layout),
                             ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        if len(payload) <= 600_000 * 4:
            output = b'PAM-PDF/1\n' + payload
    sys.stdout.buffer.write(output)
    return 0


if __name__=='__main__':
    try:sys.exit(main())
    except Exception:sys.exit(6)
