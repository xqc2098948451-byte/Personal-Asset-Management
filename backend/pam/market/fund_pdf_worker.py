"""Bounded, network-disabled public PDF text worker; reads bytes only from stdin."""
import io
import json
import socket
import sys


def disabled(*args, **kwargs):
    raise PermissionError('PDF worker cannot access a network.')


def main():
    if sys.platform != 'win32':
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (192*1024*1024, 192*1024*1024))
        resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
    socket.socket = socket.create_connection = disabled
    from pypdf import PdfReader
    raw = sys.stdin.buffer.read(16*1024*1024+1)
    if not raw.startswith(b'%PDF-') or len(raw) > 16*1024*1024: return 1
    reader = PdfReader(io.BytesIO(raw), strict=True)
    if reader.is_encrypted or not 0 < len(reader.pages) <= 16: return 1
    text = ''
    for page in reader.pages:
        text += (page.extract_text(extraction_mode='layout') or '') + '\n\f\n'
        if len(text) > 200_000: return 1
    if not text.strip(): return 1
    sys.stdout.buffer.write(text.encode('utf-8'))
    return 0


if __name__ == '__main__':
    try: sys.exit(main())
    except Exception: sys.exit(1)
