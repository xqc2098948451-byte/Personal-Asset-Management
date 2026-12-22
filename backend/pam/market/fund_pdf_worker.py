"""Bounded, network-disabled public PDF text worker; reads bytes only from stdin."""
import io
import socket
import sys

PDF_ERRORS = {2: 'ENCRYPTED', 3: 'PAGE_LIMIT', 4: 'TEXT_LIMIT', 5: 'EMPTY_TEXT', 6: 'CORRUPT'}


def cascade(raw, limit, render):
    from pypdf import PdfReader
    if not raw.startswith(b'%PDF-') or len(raw) > 16 << 20:
        return 6
    failure = 6
    for strict, fallback in ((True, False), (False, False), (False, True)):
        try:
            reader = PdfReader(io.BytesIO(raw), strict=strict)
            if reader.is_encrypted:
                return 2
            if not 1 <= len(reader.pages) <= limit:
                return 3
            status = render(reader, fallback)
            if status != 5:
                return status
            failure = 5
        except MemoryError:
            return 4
        except Exception:
            # Only retry parsing. Policy limits and encryption are terminal.
            continue
    return failure


def render_text(reader, fallback, *, prospectus=False):
    mode = 'plain' if prospectus != fallback else 'layout'
    text = ''
    for page in reader.pages[:100]:
        text += (page.extract_text(extraction_mode=mode) or '') + '\n\f\n'
        if len(text) > (600_000 if prospectus else 200_000):
            return 4
    if not text.strip():
        return 5
    sys.stdout.buffer.write(text.encode('utf-8'))
    return 0


def disabled(*args, **kwargs):
    raise PermissionError('PDF worker cannot access a network.')


def main():
    if sys.platform != 'win32':
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (192*1024*1024, 192*1024*1024))
        resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
    socket.socket = socket.create_connection = disabled
    raw = sys.stdin.buffer.read(16*1024*1024+1)
    return cascade(raw, 16, render_text)


if __name__ == '__main__':
    try: sys.exit(main())
    except Exception: sys.exit(6)
