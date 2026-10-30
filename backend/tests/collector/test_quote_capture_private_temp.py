"""Actual temporary-directory/argv seam; no browser, process, DNS or HTTP."""
from datetime import date
from pathlib import Path
import os
import stat
import tempfile


def test_read_only_opt_binary_uses_only_private_body_neighbor_for_profile(tmp_path,monkeypatch):
    from pam.market import quote_capture as mod
    from pam.market.evidence import BodyStore
    data=tmp_path/'data';data.mkdir(mode=0o700)
    store=BodyStore(data/'raw-bodies')
    binary=Path('/opt/pam-wu042/chromium-1248/chrome-headless-shell-linux64/chrome-headless-shell')
    expected=data/'source05-browser';created=[]
    class FakeCDP:
        def __init__(self,actual_binary,*,temporary_root):
            assert actual_binary==binary
            assert Path(temporary_root)==expected  # Reject /opt before any mkdir there.
            assert expected.resolve().parent==data.resolve() and not expected.is_symlink()
            self.temp=tempfile.TemporaryDirectory(prefix='source05-cdp-',dir=temporary_root)
            self.profile=Path(self.temp.name);created.append(self.profile)
            argv=mod.browser_arguments(actual_binary,self.profile)
            assert argv[0]==str(binary)
            assert '--user-data-dir='+str(self.profile) in argv
            assert self.profile.parent==expected and self.profile.is_dir()
            if os.name=='posix':
                assert stat.S_IMODE(expected.stat().st_mode)==0o700
                assert expected.stat().st_uid==os.geteuid()
        def close(self):self.temp.cleanup()
    class Runner:
        def __init__(self,*args,**kwargs):pass
        def handle(self,event):raise AssertionError('No live events in the argv-only fixture.')
        def run(self):return 'argv-constructed-only'
    monkeypatch.setattr(mod,'_BrowserCapture',Runner)
    monkeypatch.setattr('pam.market.quote_navigation.capture_run', Runner.run)
    capture=mod.SandboxedQuoteCapture(store,binary=binary,cdp_factory=FakeCDP)
    assert capture._browser(date(2026,10,30),lambda:None)=='argv-constructed-only'
    assert expected.is_dir() and not created[0].exists()
    sentinel=expected/'unrelated-session-marker';sentinel.write_text('keep',encoding='ascii')
    assert capture._browser(date(2026,10,30),lambda:None)=='argv-constructed-only'
    assert created[0]!=created[1] and not created[1].exists()
    assert sentinel.read_text(encoding='ascii')=='keep'
