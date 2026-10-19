from pathlib import Path
import json
D=Path(__file__).resolve().parent;P='FUND-MANAGER-SITE-CLOSURE-20261017';f=D/(P+'-browser-root.json');rows=json.loads(f.read_text('utf-8'))
if not any(r['primary_code']=='159923' for r in rows):
    rows.append(dict(primary_code='159923',manager='大成基金管理有限公司',source_url='https://www.dcfund.com.cn/main/fund/productdetail/index.shtml?product_code=159923',title='大成中证A100交易型开放式指数证券投资基金159923—官网基金档案',capture_type='NORMAL_BROWSER_VISIBLE_DOM_EXCERPT',HTTP_status=None,http_status_note='Verbatim visible DOM excerpt; not HTTP body bytes; response status not exposed.',page_or_anchor='基金档案→基金详情；基金全称、基金代码、基金类型、基金管理人、投资目标',browser_evidence='基金全称 大成中证A100交易型开放式指数证券投资基金\n运作方式 ETF基金\n基金简称 大成中证A100ETF\n成立日期 2013-02-07\n基金代码 159923\n基金类型 场内ETF\n基金管理人 大成基金管理有限公司\n投资目标 本基金进行被动式指数化投资，紧密跟踪标的指数，追求跟踪偏离度和跟踪误差的最小化。'))
    f.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
