"""Isolated positional extraction only. Input and output are bounded pipes."""
import io
import json
import math
import socket
import sys


def deny_network(event, args):
    if event.startswith('socket.'):
        raise PermissionError('PDF_NETWORK_DISABLED')


def extract(page):
    runs = []
    size = 0

    def visit_text(text, cm, tm, font, font_size):
        nonlocal size
        text = text.strip()
        if not text:
            return
        size += len(text)
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        if (size > 100_000 or len(runs) >= 10000 or len(text) > 4096
                or not all(math.isfinite(v) and abs(v) < 100000 for v in (x, y))):
            raise ValueError('PDF_LAYOUT_BOUND')
        if not (cm[1] or cm[2] or tm[1] or tm[2]):
            runs.append((round(y, 2), round(x, 2), text))

    page.extract_text(visitor_text=visit_text)
    lines = []
    baseline = None
    for y, x, text in sorted(runs, key=lambda r: (-r[0], r[1])):
        if baseline is None or baseline - y > 2:
            lines.append((y, []))
            baseline = y
        lines[-1][1].append((x, text))
    for _, line in lines:
        line.sort(key=lambda r: r[0])
    return lines


def main():
    if sys.platform != 'win32':
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
        resource.setrlimit(resource.RLIMIT_CPU, (35, 35))
    sys.addaudithook(deny_network)
    # -I -S skips site, .pth files and the invoking project.
    sys.path.append(sys.argv[1])
    from pypdf import PdfReader

    raw = sys.stdin.buffer.read((16 << 20) + 1)
    if not raw.startswith(b'%PDF-') or len(raw) > 16 << 20:
        return 1
    reader = PdfReader(io.BytesIO(raw), strict=True)
    if reader.is_encrypted or not 1 <= len(reader.pages) <= 512:
        return 1
    pages = []
    total = 0
    for page in reader.pages:
        data = json.dumps(extract(page), ensure_ascii=False, separators=(',', ':')).encode()
        total += len(data) + 1
        if total > 16 << 20:
            return 1
        pages.append(data)
    sys.stdout.buffer.write(b'[' + b','.join(pages) + b']')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        sys.exit(1)
