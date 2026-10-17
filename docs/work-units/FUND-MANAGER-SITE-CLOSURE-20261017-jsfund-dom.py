from pathlib import Path
import json
D=Path(__file__).resolve().parent;P='FUND-MANAGER-SITE-CLOSURE-20261017';f=D/(P+'-browser-root.json');rows=json.loads(f.read_text('utf-8'))
if not any(r['primary_code']=='014604' for r in rows):
    rows.append(dict(primary_code='014604',manager='嘉实基金管理有限公司',source_url='https://www.jsfund.cn/main/fund/014604/fundRecord.shtml',title='嘉实中证光伏产业ETF发起联接A014604—官网基金档案',capture_type='NORMAL_BROWSER_VISIBLE_DOM_EXCERPT',HTTP_status=None,http_status_note='Visible DOM excerpts from own-code basic-info table, investment objective and last sentences of investment-scope paragraph; not original HTTP bytes; response status unknown.',page_or_anchor='基金档案→基本信息；投资目标；投资范围段末“本基金投资于目标ETF”“本基金标的指数”',browser_evidence='基金全称 嘉实中证光伏产业交易型开放式指数证券投资基金发起式联接基金（A类份额）\n运作方式 普通开放式\n基金简称 嘉实中证光伏产业ETF发起联接A\n基金代码 014604\n基金类型 股票指数类\n基金管理人 嘉实基金管理有限公司\n投资目标\n通过主要投资于目标 ETF，紧密跟踪标的指数，追求跟踪偏离度及跟踪误差的最小化，本基金力争日均跟踪偏离度的绝对值不超过 0.35%，年跟踪误差不超过4%。\n投资范围\n本基金投资于目标 ETF 的比例不低于基金资产净值的 90%。本基金应当保持不低于基金资产净值 5%的现金或到期日在一年以内的政府债券，其中现金不包括结算备付金、存出保证金和应收申购款等。 本基金标的指数为中证光伏产业指数。'))
    f.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
