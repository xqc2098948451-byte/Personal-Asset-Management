"""Read-only, network-disabled bounded performance-table extraction process."""
import io
import socket
import sys


def denied(*args,**kwargs):
    raise PermissionError('Report PDF worker cannot access the network.')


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
    text=''
    for index in range(min(24,len(reader.pages))):
        page=reader.pages[index]
        text+=(page.extract_text() or '')+'\n\f\n'
        if len(text)>600_000:return 1
    if not text.strip():return 1
    sys.stdout.buffer.write(text.encode('utf-8'))
    return 0


if __name__=='__main__':
    try:sys.exit(main())
    except Exception:sys.exit(1)
