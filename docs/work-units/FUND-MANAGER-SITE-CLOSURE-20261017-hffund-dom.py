from pathlib import Path
import json
D=Path(__file__).resolve().parent;P='FUND-MANAGER-SITE-CLOSURE-20261017';f=D/(P+'-browser-root.json');rows=json.loads(f.read_text('utf-8'))
code='516980'
if not any(r['primary_code']==code for r in rows):
    rows.append(dict(primary_code=code,manager='华富基金管理有限公司',source_url='https://www.hffund.com/agate/jweb/#/fund?secondtype=516980&etfflag=1',title='华富基金管理有限公司：华富证券先锋ETF (代码:516980)',capture_type='NORMAL_BROWSER_VISIBLE_DOM_EXCERPT',HTTP_status=None,http_status_note='Visible DOM excerpts, not HTTP body bytes; response status not exposed.',page_or_anchor='基金概况 #pane-ove；基金名称、基金代码、基金管理人、投资目标',browser_evidence='基金名称 华富证券先锋ETF\n基金代码 516980\n基金类型 指数型基金\n成立日期 2021-06-15\n基金管理人 华富基金管理有限公司\n投资目标 本基金采用指数化投资策略，紧密跟踪中证证券公司先锋策略指数。在正常市场情况下， 力争将基金的净值增长率与业绩比较基准之间的日均跟踪偏离度绝对值控制在 0.20%以 内，年跟踪误差控制在 2%以内。'))
    f.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
