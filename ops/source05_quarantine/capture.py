"""One fixed UDR-008 live opportunity, only after exact-file independent review."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

import quarantine as q
import transport_candidate as t

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[1]
EVIDENCE = Path('D:/Asset Manage/continuation-evidence')
REVIEW = EVIDENCE / 'source05-quarantine-tool-review-20261014.json'
OUTPUT = EVIDENCE / 'source05-quarantine-once-capture-20261014.json'
QUOTATION_DATE = '2026-10-14'
BACKEND = 'b98b44f2904151f0aee7996c995145a5fd7147e9'

def git(*args):
    return subprocess.check_output(['git','-C',str(REPOSITORY),*args],text=True,stderr=subprocess.DEVNULL).strip()

def preconditions():
    if not REVIEW.exists() or OUTPUT.exists(): raise q.Reject('CAPTURE_GATE_CLOSED')
    receipt = json.loads(REVIEW.read_text(encoding='utf-8-sig'))
    if receipt.get('verdict') != 'PASS' or receipt.get('material_findings') != 0:
        raise q.Reject('REVIEW_REQUIRED')
    work = receipt['exact_work_sha']
    if (git('branch','--show-current') != 'main' or git('status','--porcelain')
            or git('merge-base',work,'HEAD') != work or git('rev-parse','HEAD:backend') != BACKEND):
        raise q.Reject('REVIEWED_MAIN_REQUIRED')
    expected = {p.name for p in HERE.iterdir() if p.is_file()}
    bound = {Path(row['path']).name:row['sha256'] for row in receipt['files']}
    if expected != set(bound): raise q.Reject('FILESET_REVIEW_REQUIRED')
    for path in HERE.iterdir():
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() != bound[path.name]:
            raise q.Reject('FILE_HASH_REVIEW_REQUIRED')
    counts = []
    for manifest in ('docs/BASELINE_MANIFEST.md','docs/architecture/ARCHITECTURE_MANIFEST.md',
                     'docs/implementation/IMPLEMENTATION_MANIFEST.md'):
        text = (REPOSITORY/manifest).read_text(encoding='utf-8-sig')
        rows = re.findall(r'\| \[([^]]+)\]\(([^)]+)\) \| `([a-f0-9]{40})`',text)
        counts.append(len(rows))
        for _,target,blob in rows:
            path=(REPOSITORY/Path(manifest).parent/target).resolve().relative_to(REPOSITORY).as_posix()
            if git('rev-parse','HEAD:'+path) != blob: raise q.Reject('FROZEN_BLOB_MISMATCH')
    if counts != [7,32,14]: raise q.Reject('GOVERNANCE_PUBLICATION_REQUIRED')
    return receipt

def main():
    if len(sys.argv) != 1: raise q.Reject('NO_CALLER_OVERRIDES')
    preconditions()
    q.initialize_private(q.DESTINATION)
    q.initialize_private(q.DESTINATION/'.transport-ledger')
    # A prior same-host opportunity must not still own its interval lock.
    old_lock = EVIDENCE/'source05-wave3-diagnostics-20261014-v2/.transport-ledger/host.lock'
    if old_lock.exists(): raise q.Reject('PREVIOUS_HOST_BUSY')
    started=datetime.now(timezone.utc)
    response=t.FixedChinaBondQuoteAssessment().assess(QUOTATION_DATE,t.OPPORTUNITY_ID)
    report={'kind':'UDR008_ONE_PRIVATE_QUARANTINE_CAPTURE_NOT_SOURCE_PASS',
            'main':git('rev-parse','HEAD'),'capture_started_at_utc':started.isoformat(),
            'capture_completed_at_utc':datetime.now(timezone.utc).isoformat(),
            'endpoint':t.URL,'traderCode':'0002','requested_quotationDate':QUOTATION_DATE,
            'request_date_is_not_row_date_proof':True,'transport':response.metadata,
            'wire_complete':response.complete,'exactly_one_opportunity_id':t.OPPORTUNITY_ID,
            'raw_captured':False,'private_quarantine_status':'NOT_CAPTURED',
            'BodyStore_admission':False,'BodyStore_writes':0,'accepted_quotes':0,
            'calculation_inputs':0,'SOURCE05':'NOT_PASS','WU017':'NOT_IMPLEMENTED',
            'scheduler':'DISABLED','cleanup':'DISABLED',
            'review_receipt_sha256':hashlib.sha256(REVIEW.read_bytes()).hexdigest()}
    if response.complete:
        try:
            mime=response.content_type.decode('ascii',errors='strict')
            result=q.persist_provisional(response.body,mime,q.DESTINATION)
            report.update(result)
            report.update(raw_captured=True,body_retention='PRIVATE_QUARANTINE',private_quarantine_status='HELD_PRIVATE_PENDING_OFFLINE_SECURITY_REVIEW')
        except q.Reject as exc:
            report['quarantine_failure']=str(exc) # Closed local enums only.
            if (q.DESTINATION/'response.raw.json').exists():
                report['private_quarantine_status']='PRIVATE_FILE_REQUIRES_INTEGRITY_REVIEW'
        except OSError:
            report['quarantine_failure']='PRIVATE_IO_FAILURE'
            report['private_quarantine_status']='PRIVATE_FILE_REQUIRES_INTEGRITY_REVIEW'
    del response
    with OUTPUT.open('x',encoding='utf-8') as file:
        json.dump(report,file,indent=2,ensure_ascii=False); file.write('\n')
    print(json.dumps({'metadata_path':str(OUTPUT),'raw_captured':report['raw_captured'],
                      'transport_status':report['transport']['status'],'SOURCE05':'NOT_PASS'}))

if __name__=='__main__':
    try:
        main()
    except Exception:
        print('CAPTURE_STOPPED_LOCAL_GATE_OR_IO_FAILURE')
        sys.exit(1)
