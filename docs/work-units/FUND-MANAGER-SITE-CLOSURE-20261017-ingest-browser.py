"""Preserve an authorized browser-downloaded official legal file without claiming unobserved HTTP metadata."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, hashlib, importlib.util, json

DOCS=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('capture',DOCS/'FUND-MANAGER-SITE-CLOSURE-20261017-collector.py')
capture=importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--file',required=True)
    p.add_argument('--code',required=True)
    p.add_argument('--manager',required=True)
    p.add_argument('--domain',required=True)
    p.add_argument('--page-url',required=True)
    p.add_argument('--download-url',required=True)
    p.add_argument('--title',required=True)
    p.add_argument('--document-date',default='')
    a=p.parse_args()
    assert capture.allowed(a.page_url,[a.domain])
    assert capture.allowed(a.download_url,[a.domain])
    source=Path(a.file)
    body=source.read_bytes()
    assert body.startswith(b'%PDF')
    sha=hashlib.sha256(body).hexdigest()
    raw=capture.EVIDENCE/'raw'/(sha+'.body')
    raw.write_bytes(body)
    extracted=capture.extract(body,'application/pdf',a.page_url)
    out=capture.EVIDENCE/'extracted'/(sha+'.json')
    out.write_text(json.dumps(extracted,ensure_ascii=False),encoding='utf-8')
    now=datetime.now(timezone.utc).isoformat()
    row=dict(manager=a.manager,primary_codes=[a.code],url=a.page_url,source_url=a.page_url,
        download_url_observed=a.download_url,approved_domains=[a.domain],kind='BROWSER_OFFICIAL_LEGAL_DOWNLOAD',
        request_started_at=now,retrieved_at=now,HTTP_status=None,
        http_status_note='Browser download API exposes saved bytes and URL, not HTTP response status; no 200 inferred.',
        outcome='SUCCESS',transport='NORMAL_BROWSER_DOCUMENT_DOWNLOAD',sha256=sha,bytes=len(body),
        raw_path=str(raw),extracted_path=str(out),document_title=a.title,navigation_title=a.title,
        document_date=a.document_date,document_kind='PDF',content_type='application/pdf',browser_download_path=str(source),
        retry_count=0,discovery_path=a.page_url)
    capture.append(capture.EVIDENCE/'requests.jsonl',row)
    print(json.dumps(dict(code=a.code,sha256=sha,raw_path=str(raw),physical_pages=extracted['physical_pages']),ensure_ascii=False))

if __name__=='__main__':main()
