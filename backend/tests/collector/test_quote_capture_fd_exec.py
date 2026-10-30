"""POSIX helper exec FD3/4 NUL loopback; standalone CLI uses only stdlib."""
import ast
from hashlib import sha256
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import time


def extracted_helper(source):
    tree=ast.parse(source)
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='CDPPipeClient')
    init=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='__init__')
    assignment=next(n for n in ast.walk(init) if isinstance(n,ast.Assign)
        and any(isinstance(t,ast.Name) and t.id=='helper' for t in n.targets))
    value=ast.literal_eval(assignment.value)
    if type(value) is not str:raise ValueError('Helper must be a literal.')
    return value


def probe(source_path):
    if os.name!='posix':return dict(status='SKIP',reason='POSIX_REQUIRED')
    raw=Path(source_path).read_bytes();helper=extracted_helper(raw)
    # Recreate the production collision deterministically: r=5, w=4, fd3 free.
    # Preserve the source helper verbatim and execute it before a fresh execv.
    launcher='''import fcntl,os,sys
r=fcntl.fcntl(int(sys.argv[1]),fcntl.F_DUPFD_CLOEXEC,10)
w=fcntl.fcntl(int(sys.argv[2]),fcntl.F_DUPFD_CLOEXEC,20)
helper=sys.argv[3]; echo=sys.argv[4]
os.dup2(r,5,inheritable=True); os.dup2(w,4,inheritable=True)
os.closerange(6,65536)
try:os.close(3)
except OSError:pass
sys.argv=['source-helper','5','4',sys.executable,'-I','-B','-c',echo]
exec(helper)
'''
    echo='''import os
try:valid=os.get_inheritable(3) and os.get_inheritable(4)
except OSError:
 os.write(2,b'FD3_OR_FD4_CLOSED\\n');os._exit(41)
if not valid:os._exit(42)
data=bytearray()
while b'\\0' not in data:
 part=os.read(3,128)
 if not part:os._exit(43)
 data.extend(part)
 if len(data)>1024:os._exit(44)
while data:
 count=os.write(4,data)
 if count<=0:os._exit(45)
 del data[:count]
'''
    child_read,parent_write=os.pipe();parent_read,child_write=os.pipe()
    process=None;received=bytearray();frame=b'{"id":17,"method":"probe.echo"}\0'
    try:
        process=subprocess.Popen([sys.executable,'-I','-B','-c',launcher,str(child_read),str(child_write),helper,echo],
            pass_fds=(child_read,child_write),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,env={'PATH':os.defpath,'LANG':'C'},start_new_session=True)
        os.close(child_read);child_read=None;os.close(child_write);child_write=None
        try:os.write(parent_write,frame)
        except BrokenPipeError:pass
        os.close(parent_write);parent_write=None
        deadline=time.monotonic()+5
        while b'\0' not in received:
            remaining=deadline-time.monotonic()
            if remaining<=0 or not select.select([parent_read],[],[],remaining)[0]:break
            chunk=os.read(parent_read,1024)
            if not chunk:break
            received.extend(chunk)
            if len(received)>1024:break
        stdout,stderr=process.communicate(timeout=5)
        passed=process.returncode==0 and bytes(received)==frame and not stdout and not stderr
        return dict(status='PASS' if passed else 'FAIL',source_sha256=sha256(raw).hexdigest(),
            helper_sha256=sha256(helper.encode()).hexdigest(),exit_code=process.returncode,
            nul_loopback_exact=bytes(received)==frame,stderr=stderr.decode('ascii',errors='replace')[:128])
    finally:
        if process is not None and process.poll() is None:process.kill();process.wait(timeout=5)
        for descriptor in (child_read,parent_write,parent_read,child_write):
            if descriptor is not None:os.close(descriptor)


def test_literal_production_helper_exec_keeps_fd3_fd4_for_nul_loopback():
    import pytest
    if os.name!='posix':pytest.skip('POSIX FD inheritance/exec requires POSIX; Windows is not a pass.')
    source=Path(__file__).resolve().parents[2]/'pam/market/quote_capture.py'
    result=probe(source)
    assert result['status']=='PASS',result


if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Usage: python -I -B test_quote_capture_fd_exec.py SOURCE_QUOTE_CAPTURE.py')
    result=probe(sys.argv[1]);print(json.dumps(result,sort_keys=True))
    raise SystemExit(0 if result['status']=='PASS' else 77 if result['status']=='SKIP' else 1)
