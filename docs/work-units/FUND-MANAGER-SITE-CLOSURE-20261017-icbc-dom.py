from pathlib import Path
import json
D=Path(__file__).resolve().parent;P='FUND-MANAGER-SITE-CLOSURE-20261017'
rows=[('159905','红利ETF工银','深证红利交易型开放式指数证券投资基金','本基金跟踪标的指数：深证红利价格指数。'),('516060','创新药ETF工银','工银瑞信中证创新药产业交易型开放式指数证券投资基金','本基金跟踪的标的指数为中证创新药产业指数。')]
f=D/(P+'-browser-root.json');old=json.loads(f.read_text('utf-8'))
for code,title,name,mandate in rows:
    if any(r['primary_code']==code for r in old):continue
    body='基金全称：\n'+name+'\n基金简称：\n'+title+'\n基金代码：\n'+code+'\n基金管理人：\n工银瑞信基金管理有限公司\n投资目标：\n紧密跟踪标的指数，追求跟踪偏离度和跟踪误差的最小化，力争实现与标的指数表现相一致的长期投资收益。\n投资范围：\n'+mandate
    old.append(dict(primary_code=code,manager='工银瑞信基金管理有限公司',source_url='https://www.icbcubs.com.cn/jj/jjxq/'+code+'.html',title=title+'-工银瑞信基金管理有限公司',capture_type='NORMAL_BROWSER_VISIBLE_DOM_EXCERPT',HTTP_status=None,http_status_note='Verbatim visible DOM excerpt, not original HTTP bytes; response status not exposed.',browser_evidence=body,page_or_anchor='基金概况→基金全称、基金代码、基金管理人、投资目标、投资范围；段落开头完整句'))
f.write_text(json.dumps(old,ensure_ascii=False,indent=2),encoding='utf-8')
