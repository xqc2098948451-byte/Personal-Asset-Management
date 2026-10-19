"""Apply independently identified structured-field corrections from saved evidence."""
from pathlib import Path
import hashlib,json,re,zipfile,xml.etree.ElementTree as ET
from pypdf import PdfReader
D=Path(__file__).resolve().parent;P='FUND-MANAGER-SITE-CLOSURE-20261017'
dates={'020981':'2026-07-13','021963':'2026-09-21','023070':'2026-09-14','023410':'2026-09-14','024409':'2026-07-07','024814':'2026-07-08','006555':'2026-08-13','018094':'2026-10-16','018132':'2026-09-29','020236':'2026-07-06','011267':'2026-07-07','018153':'2026-07-26','013245':'2026-01-01','014604':'2025-11-28','501301':'2025-11-12'}
found=set()
manager_fixes={'026914':('渤海汇金证券资产管理有限公司','15f45e8f951d13961a2572f220ab1e7fbbf5b60fe66da233e3c9c77a4299e957'),'027538':('上海东方证券资产管理有限公司','741ec941faaf38dff5efc2fa8d9a3ca7eef61a84ed5153faa743093cfb46d5e8'),'011267':('长盛基金管理有限公司','94d867315a741d7d89056ea5cffd61077438efa2cf31185999ca3e0b304869aa'),'027238':('交银施罗德基金管理有限公司','e50c2e165b163d8f4b3d03ad452e184a16c646365253788a84cb5594c57c6d1c')}
for g in 'abc':
    path=D/(P+'-decisions-'+g+'.json');rows=json.loads(path.read_text('utf-8-sig'))
    for r in rows:
        code=r['primary_code']
        if code in manager_fixes:
            name,h=manager_fixes[code]
            raw=Path(r'D:\Asset Manage\fund-manager-site-closure-evidence-20261017\raw')/(h+'.body')
            assert hashlib.sha256(raw.read_bytes()).hexdigest()==h
            if raw.read_bytes().startswith(b'%PDF'):
                rd=PdfReader(raw);text=re.sub(r'\s+','',rd.pages[0].extract_text())
                # This report's cover has its legal name and manager; its exact
                # code is on the following own-product-information page.
                if code=='011267':assert code in re.sub(r'\s+','',rd.pages[1].extract_text())
                else:assert code in text
            else:
                with zipfile.ZipFile(raw) as z:text=re.sub(r'\s+','',''.join(ET.fromstring(z.read('word/document.xml')).itertext()))
                assert code in text
            assert '基金管理人'+name in re.sub('[：:]','',text)
            r['fund_manager_name']=name
            if r.get('current_manager_name'):r['current_manager_name']=name
            if r.get('old_manager_name_at_cutoff') in ('长盛','交银施罗德'):r['old_manager_name_at_cutoff']=name
            r['manager_name_evidence_sha256']=h
        if code=='012126':
            ev=next(e for e in r['evidence'] if e['sha256']=='eca2423ba8c281ad714805f96e1b14b67b16d417ef771b75b612e875bef39eca')
            raw=Path(r'D:\Asset Manage\fund-manager-site-closure-evidence-20261017\raw')/(ev['sha256']+'.body')
            assert hashlib.sha256(raw.read_bytes()).hexdigest()==ev['sha256']
            benchmark='中证新能源指数收益率*80%+中证港股通能源综合指数(人民币)收益率*10%+中证综合债指数收益率*10%'
            assert benchmark in raw.read_text('utf-8')
            r['timeline'][0]['new_benchmark']=benchmark
        if code in dates:
            date=dates[code]
            proven=[e.get('effective_date') for e in r.get('timeline',[])]+[r.get('lifecycle',{}).get('liquidation_start_date')]
            assert date in proven,(code,date,proven)
            # The reviewer selected identity/type/index/lifecycle events; ordinary
            # contract inception and benchmark-only events are not substituted.
            r['identity_effective_date']=date
            found.add(code)
    path.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
assert found==set(dates)
print('Corrected benchmark field and 15 explicitly proved identity-event dates.')
