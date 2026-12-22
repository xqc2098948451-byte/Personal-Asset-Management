"""Read-only prospectus worker: first 100 pages, bounded memory/CPU, no sockets."""
from functools import partial
from pathlib import Path
import socket,sys

def denied(*a,**k):raise PermissionError('No network in PDF worker')

def main():
    if sys.platform!='win32':
        import resource
        resource.setrlimit(resource.RLIMIT_AS,(192*1024*1024,192*1024*1024))
        resource.setrlimit(resource.RLIMIT_CPU,(20,20))
    socket.socket=socket.create_connection=denied
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from fund_pdf_worker import cascade, render_text
    body=sys.stdin.buffer.read(16*1024*1024+1)
    return cascade(body, 512, partial(render_text, prospectus=True))

if __name__=='__main__':
    try:sys.exit(main())
    except Exception:sys.exit(6)
