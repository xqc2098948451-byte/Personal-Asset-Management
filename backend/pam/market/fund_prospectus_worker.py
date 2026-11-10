"""Read-only prospectus worker: first 100 pages, bounded memory/CPU, no sockets."""
import io,socket,sys

def denied(*a,**k):raise PermissionError('No network in PDF worker')

def main():
    if sys.platform!='win32':
        import resource
        resource.setrlimit(resource.RLIMIT_AS,(192*1024*1024,192*1024*1024))
        resource.setrlimit(resource.RLIMIT_CPU,(20,20))
    socket.socket=socket.create_connection=denied
    from pypdf import PdfReader
    body=sys.stdin.buffer.read(16*1024*1024+1)
    if not body.startswith(b'%PDF-') or len(body)>16*1024*1024:return 1
    reader=PdfReader(io.BytesIO(body),strict=True)
    if reader.is_encrypted or not 0<len(reader.pages)<=512:return 1
    text=''
    for page in reader.pages[:100]:
        text+=(page.extract_text() or '')+'\n\f\n'
        if len(text)>600_000:return 1
    if not text.strip():return 1
    sys.stdout.buffer.write(text.encode('utf-8'));return 0

if __name__=='__main__':
    try:sys.exit(main())
    except Exception:sys.exit(1)
