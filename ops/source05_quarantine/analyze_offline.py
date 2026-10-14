"""No network. Emit redacted structure only, never raw field values."""
import hashlib
import json
from pathlib import Path
import sys
import quarantine as q
import capture

def main():
    if len(sys.argv)!=1: raise q.Reject('NO_CALLER_OVERRIDES')
    metadata=json.loads(capture.OUTPUT.read_text(encoding='utf-8-sig'))
    if not metadata['raw_captured']: raise q.Reject('NO_QUARANTINE_RAW')
    q.verify_private(q.DESTINATION)
    path=q.checked_path(q.DESTINATION/'response.raw.json')
    q.verify_private(path)
    body=path.read_bytes()
    if hashlib.sha256(body).hexdigest()!=metadata['sha256']: raise q.Reject('RAW_HASH_MISMATCH')
    value=q.parse_strict(body)
    report=q.inventory(value)
    report.update(raw_sha256=metadata['sha256'],raw_size=metadata['size'],
                  BodyStore_admission=False,source_status='NOT_PASS',WU017='NOT_IMPLEMENTED',
                  raw_values_exported=False)
    schema=q.schema_from_inventory(report)
    if not q.validate_shape(value,schema): raise q.Reject('SELF_SHAPE_INVALID')
    del value,body
    for name,content in (('source05-quarantine-structural-inventory-20261014.json',report),
                         ('source05-quarantine-real-schema-candidate-20261014.json',schema)):
        path=capture.EVIDENCE/name
        with path.open('x',encoding='utf-8') as file:
            json.dump(content,file,indent=2,ensure_ascii=False);file.write('\n')
    print(json.dumps({'scan_complete':report['scan_complete'],'object_paths':len(report['objects']),
                      'array_paths':len(report['arrays']),'value_pattern_paths':len(report['value_pattern_hits']),
                      'BodyStore_admission':False,'SOURCE05':'NOT_PASS'}))

if __name__=='__main__':
    try: main()
    except Exception:
        print('OFFLINE_ANALYSIS_STOPPED_LOCAL_GATE_OR_BUDGET')
        sys.exit(1)
