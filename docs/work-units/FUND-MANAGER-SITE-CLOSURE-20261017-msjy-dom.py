from pathlib import Path
import json
D=Path(__file__).resolve().parent;P='FUND-MANAGER-SITE-CLOSURE-20261017';f=D/(P+'-browser-root.json');rows=json.loads(f.read_text('utf-8'))
if not any(r['primary_code']=='690008' for r in rows):
    rows.append(dict(primary_code='690008',manager='民生加银基金管理有限公司',source_url='https://www.msjyfund.com.cn/osoa/views/funds/fundDetail.html?fund_code=8FnOuFe0jqE=&fund_type=M0Uo0ORwvYw=',title='民生加银中证内地资源指数A(690008)—官方基本信息',capture_type='NORMAL_BROWSER_VISIBLE_DOM_EXCERPT',HTTP_status=None,http_status_note='Normal browser visible own-fund details; verbatim selected fields/paragraphs, not HTTP body bytes; response status unknown.',page_or_anchor='基本信息→基金名称/代码/管理人；投资目标；投资范围段末直接标的句',browser_evidence='基金名称 民生加银中证内地资源主题指数型证券投资基金（A类份额）(简称 "民生加银中证内地资源指数A")\n基金代码 690008\n基金类型 指数型\n成立日期 2012年3月8日\n基金管理人 民生加银基金管理有限公司\n投资目标 本基金采取全样本复制法进行被动指数化投资，力求实现跟踪偏离度与跟踪误差的最小化，获得与标的指数收益相似回报。\n投资范围\n基金的投资组合比例为：本基金投资于中证内地资源主题指数成份股及备选成份股的比例不低于基金资产净值的90%；权证投资比例占基金资产净值的比例不高于3%；保持不低于基金资产净值5%的现金或者到期日在一年以内的政府债券。\n本基金标的指数为中证内地资源主题指数。'))
    f.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
