"""Bounded, no-network prospectus text extraction outside DB transactions."""
from pathlib import Path
import subprocess,sys


def extract_prospectus(body):
    if type(body) is not bytes or not body.startswith(b'%PDF-') or len(body)>16*1024*1024:
        raise ValueError('EID_SUMMARY_PDF_LIMIT')
    from pam.jobs.collection_pdf_admission import pdf_admission
    with pdf_admission(30) as limits:
        try:
            r=subprocess.run([sys.executable,'-I','-B',str(Path(__file__).with_name('fund_prospectus_worker.py'))],
                input=body,capture_output=True,check=False,**limits)
        except subprocess.TimeoutExpired as exc:raise ValueError('EID_SUMMARY_PDF_TIMEOUT') from exc
        if r.returncode:
            from .fund_pdf_worker import PDF_ERRORS
            raise ValueError('EID_SUMMARY_PDF_' + PDF_ERRORS.get(r.returncode, 'UNAVAILABLE'))
        if len(r.stdout)>2_400_000:raise ValueError('EID_SUMMARY_PDF_TEXT_LIMIT')
        text=r.stdout.decode('utf-8')
        if not text.strip() or len(text)>600_000:raise ValueError('EID_SUMMARY_PDF_TEXT_LIMIT')
        return text
