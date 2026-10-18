"""Bounded EID collection from the frozen CSV; research-only, no manager network."""
import csv, importlib.util, json
from urllib.parse import urlencode
from pathlib import Path

DOCS = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('eid_capture', DOCS / 'FUND-EID-NAV-VALIDATION-20261018-capture.py')
cap = importlib.util.module_from_spec(spec); spec.loader.exec_module(cap)

def query(code, offset=0, length=20):
    values = [('sEcho',1),('iColumns',5),('sColumns',''),('iDisplayStart',offset),('iDisplayLength',length),
        ('mDataProp_0','fund'),('mDataProp_1','fund'),('mDataProp_2','fund'),('mDataProp_3','fund'),('mDataProp_4','valuationDate'),
        ('fundType','all'),('fundCompanyShortName',''),('fundCode',code),('fundName',''),('startDate','2026-09-18'),('endDate','2026-10-18')]
    return 'http://eid.csrc.gov.cn/fund/disclose/getPublicFundJZInfoMore.do?' + urlencode({'aoData':json.dumps([{'name':k,'value':v} for k,v in values],separators=(',',':'))})

if __name__ == '__main__':
    rows=list(csv.DictReader((DOCS/'FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-CLOSED.csv').open(encoding='utf-8-sig')))
    assert len(rows)==len({r['share_code'] for r in rows})==29
    assert all(r['eligibility']=='CURRENTLY_AVAILABLE' for r in rows)
    ids=set()
    for r in rows:
        code=r['share_code']
        # Pilot page0/length10 already exists for this code; get disjoint page1.
        ranges=[(0,10),(10,10)] if code=='000834' else [(0,20)]
        for offset,length in ranges:
            rec=cap.capture(query(code,offset,length),'Exact-share recent NAV: '+code+'; bounded 30-day window; offset '+str(offset),
                'R0004 official retrieveData()/initDataTable(); frozen eligible exact-code input')
            if rec['http_status']!=200: raise SystemExit('Stop after non-200; retain evidence, no repeated security requests')
            data=json.loads((cap.ROOT/rec['raw_path']).read_text('utf-8'))
            assert isinstance(data.get('aaData'),list)
            matching=[x for x in data['aaData'] if x['code']==code and x.get('shareNetValue') not in ('',None)]
            ids.update(str(x['fund']['idStr']) for x in matching)
            print(json.dumps({'code':code,'rows_received':len(data['aaData']),'available':data['iTotalRecords'],'usable':len(matching),
                'first':{k:matching[0][k] for k in ('code','shortName','valuationDate','shareNetValue','totalNetValue')} if matching else None},ensure_ascii=False),flush=True)
    for fid in sorted(ids,key=int):
        rec=cap.capture('http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId='+fid,
            'Verify detail identity, labelled NAV and child-share links for fundId '+fid,
            'R0004 defaultColumns render row.fund.idStr; exact NAV JSON fund.idStr; R0002 detail route')
        if rec['http_status']!=200: raise SystemExit('Stop after non-200 detail')
