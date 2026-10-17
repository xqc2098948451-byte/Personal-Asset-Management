"""Reconcile logical table excerpts and serialized JSON against original saved bytes."""
from pathlib import Path
import json,csv,re,importlib.util
from lxml import html
D=Path(__file__).resolve().parent;P='FUND-MANAGER-SITE-CLOSURE-20261017'
spec=importlib.util.spec_from_file_location('audit',D/(P+'-independent-final-audit.py'))
a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
data=a.js(D/(P+'-independent-final-audit-data.json'))
ev={x['evidence_id']:x for x in a.csvr(D/(P+'-evidence.csv'))}
resolved=[];unresolved=[]
for miss in data['quote_misses']:
    e=ev[miss['id']];b=Path(e['raw_path']).read_bytes()
    texts=[]
    for enc in ('utf-8-sig','gb18030'):
        try:
            s=b.decode(enc);texts.append(s)
            if miss['format']=='HTML':
                for block in re.split(r'(?i)(?=<!doctype|<html)',s):
                    if '<' not in block:continue
                    try:
                        tree=html.fromstring(block)
                        for x in tree.xpath('//script|//style'):x.drop_tree()
                        texts.append(tree.text_content())
                    except Exception:pass
        except UnicodeError:pass
    q=e['quote'].replace('\\n','\n').replace('\\t','\t')
    if any(a.norm(q) in a.norm(s) for s in texts):
        resolved.append(dict(id=e['evidence_id'],method='DIRECT_ORIGINAL_SERIALIZATION_OR_CONCATENATED_HTML_SEGMENT'))
        continue
    lines=[x.strip() for x in q.split('\n') if x.strip()]
    failures=[x for x in lines if not any(a.norm(x) in a.norm(s) for s in texts)]
    if not failures:
        ordered=False
        for source in texts:
            text=a.norm(source);cursor=0
            for line in lines:
                pos=text.find(a.norm(line),cursor)
                if pos<0:break
                cursor=pos+len(a.norm(line))
            else:ordered=True;break
        if ordered:resolved.append(dict(id=e['evidence_id'],method='INDEPENDENT_LOGICAL_TABLE_ROWS_IN_RECORDED_ORDER',lines=len(lines)))
        elif '#sp_fundName; #sp_fundCode' in e['page_or_anchor']:
            tree=html.fromstring(b)
            name=tree.xpath('//*[@id="sp_fundName"]')[0].text_content()
            code=tree.xpath('//*[@id="sp_fundCode"]')[0].text_content()
            assert a.norm(lines[0])==a.norm(name) and a.norm(lines[1])==a.norm(code)==e['primary_code']
            resolved.append(dict(id=e['evidence_id'],method='INDEPENDENT_EXPLICIT_DOM_IDS_AND_LABELLED_TABLE_ROWS_NOT_CONTINUOUS_PROSE',lines=len(lines),verified_dom_ids=['sp_fundName','sp_fundCode']))
        else:unresolved.append(dict(id=e['evidence_id'],failed_lines=['INDIVIDUAL_LINES_PRESENT_BUT_ORDER_NOT_CONFIRMED'],locator=e['page_or_anchor'],sha256=e['sha256']))
    else:unresolved.append(dict(id=e['evidence_id'],failed_lines=failures,locator=e['page_or_anchor'],sha256=e['sha256']))
out=dict(initial_direct_substring_misses=len(data['quote_misses']),resolved_count=len(resolved),resolved=resolved,remaining_count=len(unresolved),remaining=unresolved)
(D/(P+'-independent-quote-reconciliation.json')).write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps(out,ensure_ascii=False))
