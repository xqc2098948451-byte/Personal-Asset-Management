"""Import an explicitly hashed public-source bundle; never fetch network data."""
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from .fund_return_contracts import INDEX_TICKERS,period_bounds
from .fund_return_parsers import extract_report_pdf,parse_domestic_report,parse_us_factsheet,parse_fx_endpoint
from .fund_return_store import archive_evidence,accept_input,publish_comparison


def import_bundle(manifest_path,expected_hash,*,store,at,write_guard):
    path=Path(manifest_path).resolve();raw=path.read_bytes()
    if len(raw)>256*1024 or sha256(raw).hexdigest()!=expected_hash:raise ValueError('FUND_RETURN_BUNDLE_HASH')
    manifest=json.loads(raw)
    if manifest['version']!='FUND_RETURN_BOOTSTRAP_V1' or not 1<=len(manifest['documents'])<=128:raise ValueError('FUND_RETURN_BUNDLE_LIMIT')
    # Verify the complete input set before any database write.
    documents=[]
    for doc in manifest['documents']:
        source=(path.parent/doc['file']).resolve()
        if not source.is_relative_to(path.parent) or source.is_symlink() or not source.is_file():raise ValueError('FUND_RETURN_BUNDLE_PATH')
        if not 0<source.stat().st_size<=16*1024*1024:raise ValueError('FUND_RETURN_BUNDLE_SIZE')
        body=source.read_bytes()
        if sha256(body).hexdigest()!=doc['sha256']:raise ValueError('FUND_RETURN_BUNDLE_BODY_HASH')
        documents.append((doc,body))
    count=0;periods=set()
    for doc,body in documents:
        write_guard();captured=datetime.fromisoformat(doc['captured_at'])
        if doc['kind']=='DOMESTIC':
            parsed=parse_domestic_report(doc['identity'],doc['period'],extract_report_pdf(body))
            values=[(r['share_code'],dict(nav_return_pct=r['nav_return_pct'],publication_date=doc['publication_date'],reason=r['reason'])) for r in parsed]
        elif doc['kind']=='BENCHMARK':
            r=parse_us_factsheet(doc['identity'],doc['period'],extract_report_pdf(body))
            values=[(doc['identity'],dict(nav_return_pct=r['nav_return_pct'],as_of_date=period_bounds(doc['period'])['end'],reason=r['reason']))]
        elif doc['kind']=='FX':values=[(doc['identity'],parse_fx_endpoint(body,doc['identity']))]
        else:raise ValueError('FUND_RETURN_BUNDLE_KIND')
        evidence=archive_evidence(body=body,url=doc['url'],captured_at=captured,store=store,write_guard=write_guard)
        for identity,payload in values:
            accept_input(doc['kind'],identity,doc['period'],payload,evidence,observed_at=at,write_guard=write_guard);count+=1
        periods.add(doc['period'])
    outputs=[]
    for period in sorted(periods):
        period_bounds(period)
        for index in INDEX_TICKERS:
            row=publish_comparison(index,period,at=at,write_guard=write_guard)
            outputs.append(dict(index=index,period=period,id=str(row.pk),available=sum(r['status']=='AVAILABLE' for r in row.payload['rows']),pending=sum(r['status']=='PENDING' for r in row.payload['rows'])))
    return dict(inputs=count,comparisons=outputs,HTTP_requests=0)
