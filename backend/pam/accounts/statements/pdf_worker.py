"""Standalone stdin -> stdout PDF decoder. Never import Django in this process."""
import io
import json
import logging
import math
import os
import socket
import sys

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 200
MAX_OUTPUT = 4 * 1024 * 1024
PREFIX = b'PAM-PDF/1\n'
INVALID, ENCRYPTED, EMPTY, TOO_LARGE, TIMEOUT = range(10, 15)
ERRORS = {INVALID: 'INVALID_PDF', ENCRYPTED: 'ENCRYPTED_PDF', EMPTY: 'SCANNED_OR_EMPTY_PDF',
          TOO_LARGE: 'STATEMENT_TOO_LARGE', TIMEOUT: 'EXTRACTION_TIMEOUT'}


def _deny(*args, **kwargs):
    raise PermissionError


def _isolate():
    logging.disable(logging.CRITICAL)
    socket.socket = socket.create_connection = _deny
    if os.name == 'posix':
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_CPU, (12, 14))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def main():
    _isolate()
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        return TOO_LARGE
    if not raw.startswith(b'%PDF-'):
        return INVALID

    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(raw), strict=True)
    if reader.is_encrypted:
        return ENCRYPTED
    if len(reader.pages) > MAX_PAGES:
        return TOO_LARGE
    output = bytearray(PREFIX + b'{"pages":[')
    found = False
    for index, page in enumerate(reader.pages):
        output.extend(b',[' if index else b'[')

        def visit(text, cm, tm, font, size):
            nonlocal found
            text = text.strip()
            if not text:
                return
            x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            if not all(math.isfinite(n) for n in (x, y)):
                raise ValueError
            if output[-1] != ord('['):
                output.append(ord(','))
            output.extend(json.dumps((round(y, 3), round(x, 3), text), ensure_ascii=False,
                                     separators=(',', ':')).encode('utf-8'))
            if len(output) > MAX_OUTPUT:
                raise MemoryError
            found = True

        page.extract_text(visitor_text=visit)
        output.append(ord(']'))
    if not found:
        return EMPTY
    output.extend(b']}')
    if len(output) > MAX_OUTPUT:
        return TOO_LARGE
    sys.stdout.buffer.write(output)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except MemoryError:
        sys.exit(TOO_LARGE)
    except Exception:
        sys.exit(INVALID)
