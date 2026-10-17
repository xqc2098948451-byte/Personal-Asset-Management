"""Verbatim, limited DOM excerpts observed in the normal browser (not HTTP body bytes)."""
from pathlib import Path
import json
D=Path(__file__).resolve().parent;P='FUND-MANAGER-SITE-CLOSURE-20261017'
rows=[
('519601','https://www.hftfund.com/products/qdii/519601/index.html','海富通中国海外混合(QDII) - 海富通基金管理有限公司',
'基金代码：519601\n基金全称\n海富通中国海外精选混合型证券投资基金\n投资目标\n本基金以在香港、美国等海外证券交易所上市的具有“中国概念”的上市公司为主要投资对象。本基金管理人将深入研究全球及内地经济状况以及政策导向，采取主动精选证券和适度资产配置的投资策略，实施全程风险管理，在保证资产良好流动性的前提下，在一定风险限度内实现基金资产的长期最大化增值。\n投资策略\n根据对境内外证券市场投资经验的认识和对证券市场的实证分析，本基金管理人将基金的整体投资策略分为二个层次：第一层次为适度主动的资产配置，以控制或规避市场系统性风险；第二层次为积极主动的精选证券，以分散或规避个券风险。主动精选证券是本基金投资策略的重点，本基金不积极谋求寻找市场的拐点，主要从控制系统性风险出发适度调整资产配置。'),
('511060','https://www.hftfund.com/products/zhaiquan/511060/index.html','海富通上证5年期地方政府债ETF - 海富通基金管理有限公司',
'基金代码：511060\n基金类型：债券型\n基金全称\n海富通上证5年期地方政府债交易型开放式指数证券投资基金\n风险收益特征\n本基金属于债券型基金，其预期收益及预期风险水平低于股票型基金、混合型基金，高于货币市场基金。\n本基金属于指数基金，采用分层抽样复制策略，跟踪上证5年期地方政府债指数，其风险收益特征与标的指数所表征的债券市场组合的风险收益特征相似。'),
('511270','https://www.hftfund.com/products/zhaiquan/511270/index.html','海富通上证10年期地方政府债ETF - 海富通基金管理有限公司',
'基金代码：511270\n基金全称\n上证10年期地方政府债交易型开放式指数证券投资基金\n风险收益特征\n本基金属于债券型基金，其预期收益及预期风险水平低于股票型基金、混合型基金，高于货币市场基金。本基金属于指数基金，采用分层抽样复制策略，跟踪上证10年期地方政府债指数，其风险收益特征与标的指数所表征的债券市场组合的风险收益特征相似。'),
('501300','https://www.hftfund.com/contents/2017/2/10-9f68ebbfc4f142f195f97d58a6821fcb.html','海富通全球美元收益债券型证券投资基金(LOF)开放日常申购、赎回业务公告',
'时间：2017-02-13\n1 公告基本信息\n基金名称 海富通全球美元收益债券型证券投资基金(LOF)\n基金主代码 501300\n基金运作方式 契约型、开放式\n基金合同生效日 2016年11月28日\n基金管理人名称 海富通基金管理有限公司\n公告依据 依据《中华人民共和国证券投资基金法》及其配套法规以及《海富通全球美元收益债券型证券投资基金(LOF)基金合同》、《海富通全球美元收益债券型证券投资基金(LOF)招募说明书》的相关规定\n注：本基金暂不开放场外份额（含人民币份额和美元份额）的申购。')
]
file=D/(P+'-browser-root.json');old=json.loads(file.read_text('utf-8'))
for code,url,title,body in rows:
    if any(x['primary_code']==code for x in old):continue
    old.append(dict(primary_code=code,manager='海富通基金管理有限公司',source_url=url,title=title,capture_type='NORMAL_BROWSER_VISIBLE_DOM_EXCERPT',HTTP_status=None,http_status_note='Verbatim visible DOM excerpt; browser exposes no HTTP response status; not original server bytes.',browser_evidence=body,page_or_anchor='产品页标题及#productChild→基金概况；或正式公告1 公告基本信息'))
file.write_text(json.dumps(old,ensure_ascii=False,indent=2),encoding='utf-8')
