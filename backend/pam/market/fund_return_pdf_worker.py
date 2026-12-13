"""Read-only, network-disabled bounded performance-table extraction process."""
import io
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


def main():
    if sys.platform!='win32':
        import resource
        resource.setrlimit(resource.RLIMIT_AS,(192*1024*1024,192*1024*1024))
        resource.setrlimit(resource.RLIMIT_CPU,(15,15))
    socket.socket=socket.create_connection=denied
    from pypdf import PdfReader
    raw=sys.stdin.buffer.read(16*1024*1024+1)
    if not raw.startswith(b'%PDF-') or len(raw)>16*1024*1024:return 1
    reader=PdfReader(io.BytesIO(raw),strict=True)
    if reader.is_encrypted or not 0<len(reader.pages)<=512:return 1
    pages = []
    layout = []
    total = 0
    for index in range(min(24,len(reader.pages))):
        page=reader.pages[index]
        hints = PageLayout()
        page_text = page.extract_text(visitor_text=hints.visit) or ''
        total += len(page_text) + 3
        if total > 600_000:
            return 1
        pages.append(page_text)
        layout.append(hints.rows())
    if not any(page.strip() for page in pages):
        return 1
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
    except Exception:sys.exit(1)
