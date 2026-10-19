"""Independently rebind a reviewed candidate after CRLF-to-LF-only CSV serialization."""
from pathlib import Path
from datetime import datetime,timezone
import csv,hashlib,io,json
D=Path(__file__).resolve().parent;P='FUND-MANAGER-SITE-CLOSURE-20261017'
S=Path(r'D:\Asset Manage\fund-manager-site-closure-evidence-20261017\serialization-review-before')
review_path=D/(P+'-accuracy-review.json')
review=json.loads(review_path.read_text('utf-8'))
summary=json.loads((D/(P+'.json')).read_text('utf-8'))
prior=review['reviewed_artifact_sha256']
assert review['result']=='PASS' and len(prior)==9
expected_changed={P+'-results.csv',P+'-non-targets.csv',P+'-evidence.csv'}
new_bindings={};checks=[];changed=set();changed_fields=[]
for name,previous_sha in prior.items():
    old=(S/name).read_bytes();new=(D/name).read_bytes()
    old_sha=hashlib.sha256(old).hexdigest();new_sha=hashlib.sha256(new).hexdigest()
    assert old_sha==previous_sha,(name,'OLD_COPY_NOT_PREVIOUSLY_REVIEWED_BYTES')
    assert old.replace(b'\r\n',b'\n')==new,(name,'DIFFERENCE_BEYOND_CRLF_TO_LF')
    assert b'\r\n' not in new,(name,'CRLF_REMAINS')
    new_bindings[name]=new_sha
    if old!=new:changed.add(name)
    item=dict(artifact=name,old_sha256=old_sha,new_sha256=new_sha,old_crlf_occurrences=old.count(b'\r\n'),new_crlf_occurrences=new.count(b'\r\n'),byte_identity_after_crlf_to_lf=True,changed=old!=new)
    if name.endswith('.csv'):
        old_reader=csv.DictReader(io.StringIO(old.decode('utf-8-sig'),newline=''))
        new_reader=csv.DictReader(io.StringIO(new.decode('utf-8-sig'),newline=''))
        old_rows=list(old_reader);new_rows=list(new_reader)
        assert old_reader.fieldnames==new_reader.fieldnames and len(old_rows)==len(new_rows)
        for i,(a,b) in enumerate(zip(old_rows,new_rows),1):
            assert set(a)==set(b)
            for field,old_value in a.items():
                assert isinstance(old_value,str) and isinstance(b[field],str)
                assert old_value.replace('\r\n','\n')==b[field],(name,i,field,'FIELD_SEMANTICS_CHANGED')
                if old_value!=b[field]:changed_fields.append(dict(artifact=name,row_ordinal_1=i,primary_code=a.get('primary_code'),evidence_id=a.get('evidence_id'),field=field,crlf_occurrences=old_value.count('\r\n')))
        item.update(parsed_rows=len(old_rows),parsed_fields=len(old_reader.fieldnames),all_parsed_values_equal_after_crlf_to_lf=True)
    checks.append(item)
assert changed==expected_changed,(changed,expected_changed)
assert new_bindings==summary['reviewed_artifact_sha256']
assert sum(c['old_crlf_occurrences'] for c in checks)==10
delta=dict(result='PASS',review_type='EXACT_BYTE_AND_PARSED_FIELD_SERIALIZATION_DELTA',reviewer_task='/root/final_independent_accuracy',reviewed_at=datetime.now(timezone.utc).isoformat(),previous_reviewed_artifact_sha256=prior,new_reviewed_artifact_sha256=new_bindings,old_reviewed_bytes_directory=str(S),changed_artifacts=sorted(changed),unchanged_artifacts=sorted(set(prior)-changed),changed_fields=changed_fields,checks=checks,conclusion='Only 10 embedded CRLF sequences across results/non-targets/evidence CSV became LF. All nine files equal the previously reviewed bytes after that exact byte substitution; all parsed CSV values preserve equivalence after the same substitution. Classifications, counts, relationships, dates, manager mappings, raw hashes and manifest are unchanged. Prior substantive evidence and accuracy checks remain applicable.')
workpaper=D/(P+'-independent-serialization-review.json')
workpaper.write_text(json.dumps(delta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
review['serialization_delta_review']=delta
review['reviewed_artifact_sha256']=new_bindings
review['reviewed_at']=delta['reviewed_at']
review['result']='PASS'
review['audit_workpaper_bindings'][workpaper.name]=hashlib.sha256(workpaper.read_bytes()).hexdigest()
review_path.write_text(json.dumps(review,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
md_path=D/(P+'-accuracy-review.md');md=md_path.read_text('utf-8')
for name,old_sha in prior.items():md=md.replace(old_sha,new_bindings[name])
md+='\n序列化差异独立复核（'+delta['reviewed_at']+'）：**PASS**。九份旧文件副本均精确匹配前次PASS签定哈希；当前九文件逐字节等于旧文件仅将CRLF替换为LF的结果。仅results、non-targets、evidence三CSV共10处字段内换行变化，其余六文件字节完全相同。逐行逐字段解析确认只发生相同换行规范化，分类、数量、关系、日期、管理人、raw哈希及manifest均不变。原实质审查继续有效；以上精确SHA256已更新为本次重新签定字节，完整差异证据见serialization review工作稿。\n'
md_path.write_text(md,encoding='utf-8',newline='\n')
print(json.dumps({'result':'PASS','changed_artifacts':sorted(changed),'changed_field_count':len(changed_fields),'total_embedded_crlf_replacements':10,'reviewed_artifact_sha256':new_bindings},ensure_ascii=False))
