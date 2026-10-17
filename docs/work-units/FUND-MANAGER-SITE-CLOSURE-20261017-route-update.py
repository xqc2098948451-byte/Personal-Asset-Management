"""Observed post-review single public routes from saved official source attributes."""
from pathlib import Path
import json
D=Path(__file__).resolve().parent;P='FUND-MANAGER-SITE-CLOSURE-20261017'
fs={f['code']:f for f in json.loads((D/(P+'-navigation-input.json')).read_text('utf-8'))['funds']}
routes=[(c,'http://www.jtamc.com/products/'+c+'/index.html') for c in ['009043','009874','010120','011500','011589']]
routes += [('020748','http://www.glfund.com/cpzx/'),('026338','https://e.gtfund.com/Etrade/Jijin/view/id/026338'),('025242','https://e.gtfund.com/Etrade/Jijin/view/id/025242'),('018153','https://www.cjhxfund.com/ws/scripts/thinkiveJs.min.js')]
routes += [('027506','https://www.yhfund.com.cn/main/home/index.shtml'),('027500','https://www.xqfunds.com/products/index.html'),('018094','https://www.bosera.com/fund/018094.html'),('022627','https://www.bosera.com/fund/022627.html')]
routes += [(c,'http://www.jtamc.com/products/'+c+'/summary/index.html') for c in ['009043','009874','010120','011500','011589']]
routes += [('020748','http://www.glfund.com/c/2024-05-08/16419.shtml'),('020981','https://www.huaan.com.cn/funds/020981/index.shtml')]
seen={r.get('url',r['source_url']) for r in [json.loads(s) for s in Path(r'D:\Asset Manage\fund-manager-site-closure-evidence-20261017\requests.jsonl').read_text('utf-8').split('\n') if s.strip()]}
out=[]
for code,url in routes:
    if url in seen:continue
    f=fs[code];out.append(dict(manager=f['manager'],primary_codes=[code],url=url,approved_domains=[f['domains'][0].removeprefix('www.')],kind='OBSERVED_OFFICIAL_PRODUCT_OR_SHARED_DIRECTORY',discovery_path='Saved actual official homepage href/template, reviewed group A'))
(D/(P+'-route-update-queue.jsonl')).write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in out),encoding='utf-8')
