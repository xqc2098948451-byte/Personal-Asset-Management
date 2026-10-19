from pathlib import Path
import json
D=Path(__file__).resolve().parent;P='FUND-MANAGER-SITE-CLOSURE-20261017'
f=D/(P+'-browser-r.json');rows=json.loads(f.read_text('utf-8'))
extra=[dict(primary_code='410008',discovery_only=True,source_url='https://www.hffund.com/agate/jweb/#/productdetail?id=184548',download_url_observed='https://www.hffund.com//20260820/13282544991278700.pdf',title='华富中证A100交易型开放式指数证券投资基金联接基金（A类份额）基金产品资料概要更新',directory_date='2026-08-20')]
seen={r['download_url_observed'] for r in rows}
rows.extend(x for x in extra if x['download_url_observed'] not in seen)
f.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
