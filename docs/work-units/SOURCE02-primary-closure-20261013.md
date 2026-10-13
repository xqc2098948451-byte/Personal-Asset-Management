# SOURCE-02 40 项候选逐份额续查（2026-10-13）

基线：`b3f242f4e7d74e6569f265a55ab88d9ab4f1cadf`。本轮只追加只读来源评估文档及原文证据；无生产适配器、无 DNS/Clash 修改、无 `PublicHTTP`/SSRF/TLS/重定向改动。SOURCE-01/02/03/05/06 均保持 `NOT_VALIDATED`，没有 SOURCE 或发布 Gate 晋升；生产 cleanup 保持关闭。原 [v4 40 项清单](SOURCE02-index-name-candidates-20261013-v4.csv)、原证据及报告不改写。

## 核验结果

CSRC [2026-06-30 公募基金产品索引](https://www.csrc.gov.cn/csrc/c101900/c1029655/content.shtml)的 40 个名称候选仍是骨架，原 XLSX SHA256 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`。新增 [v5 候选分类](SOURCE02-index-name-candidates-20261013-v5.csv)（Git 原文字节 SHA256 `4bd0e8005f708d2efe3ce07ab059eb7db18ec51b0b82de3708cf859cc6400761`）和[逐份额表](SOURCE02-share-class-pool-20261013-v1.csv)（SHA256 `575917d2756648538ff8cae99133e284ecacae7a70f6089a12f5d08b98bce84c`）。逐份额表 41 行，覆盖 16 个候选主代码；其余 24 个主代码没有足够证据来构造“实际份额”行，继续只在 40 项分类表中出现。它不是完整现行可买池。

| 家族 | 候选 | VERIFIED_CURRENT_ELIGIBLE | EXCLUDED_WITH_EVIDENCE | HISTORICAL_ONLY | SHARE_CLASS_UNRESOLVED | OTC_ELIGIBILITY_UNRESOLVED | BENCHMARK_UNRESOLVED |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| S&P 500 | 11 | 0 | 2 | 0 | 6 | 3 | 0 |
| Nasdaq-100 | 29 | 1 | 4 | 0 | 17 | 7 | 0 |
| 合计 | 40 | 1 | 6 | 0 | 23 | 10 | 0 |

唯一 `VERIFIED_CURRENT_ELIGIBLE` 是 **019547 招商纳指 ETF 联接人民币 A，限定经理人直销渠道且受 10 元人民币限额约束**。[019547 实时产品页](https://www.cmfchina.com/web/fundDetail/019547/index.html)本次抓取原文 SHA256 `1f84e653aa8862b36fead102f5005d29919351b7f7b64d3603757e6c53ffc9c9`，确切代码页显示 A 类、`限额`、2026-10-12 净值日期及纳指基准；[A 类概要](https://www.cmfchina.com/upload/20240628/202406281719536335818.pdf) `ae147005efbf529c35a4542a13c67186a1fc4bd3bf688f60158cf323c0c32ce5` 和 [C 类概要](https://www.cmfchina.com/upload/20240628/202406281719536336088.pdf) `d1b2e575516819d74d6c9972dea098c6da7b026b0c0f6d7ddfec9fa0da74ebe0` 明确对应 019547/019548、A/C、人民币。[年度报告](https://www.cmfchina.com/fundarticle/20250328/20014547396071.pdf) `1ef5612744c5a6e4bcb314f7887b7398290fa50e5ff19d59e5d76446643d9341` 精确绑定目标 ETF 159659。[2026-09-02 起经理人直销限额公告](https://www.cmfchina.com/web/fundnoticedetail/226000/index.html) `03ce5963a3a1a6fc0171bb64b07a546cbae05810bd98e08e34292327455ff63e` 明确列 019547/019548 且超过 10 元可被拒绝；本次抓取时产品页仍显示限额。逐份额表也把 019548 C 作为额外实际份额列出。此判断不扩展到所有代销渠道、未来开放日或完整指数基金池。

两项新临时排除：

- [博时 016055 产品页](https://www.bosera.com/fund/016055.html) `8fb0c1871ff437b277582ba80bd6704308b1e7e1962225336ff5991d1595dfe0` 确切人民币 A 代码栏在本次抓取显示“暂停申购”；同页列 A/C 人民币、美金及 I 份额，但**不能**把 A 份额的状态自动复制给兄弟份额。主代码按本次状态列 `EXCLUDED_WITH_EVIDENCE / TEMPORARY_CURRENT_EXCLUSION`。
- [汇添富 018966 五份额暂停公告](https://www.99fund.com/announcement/zx/upload/2026/20260923/37d76102d2a341e5bf1825a9b369e2da.pdf) `a0f00484caea28014183b8fc58489289de210bfc1c3525595baf0ddb9ae30973` 明确列 018966/018967/018969/018968/021773，均自 2026-09-24 暂停申购与定投；[官方公告列表](https://www.99fund.com/main/products/pofund/018966/fundgg.shtml)本次抓取仍列该公告。主代码列 `EXCLUDED_WITH_EVIDENCE / TEMPORARY_CURRENT_EXCLUSION`，后续有恢复公告须重新评估。

其他分类推进限于“准确知道份额，但当前大陆场外资格未证实”： [大成 000834/008971 限额公告](https://www.dcfund.com.cn/plat_files/upload/ann_upload/20260116/202601161768555526298.pdf) `e2c513c930cb005a810b431f095d0ac8cb924e7fd50b31d09c75eec35a330972` 只证明 2026-01-19 起 A/C 直销及代销限额，不覆盖本日状态；[嘉实份额列表](https://www.jsfund.cn/Services/cn/jsp/product/DetailList.jsp) `78edf25c3d67804939dca7b530341c4496875a91f5c596c445ea0d2f4e0a470b` 显示 016532/016533/016534/016535/021838 的份额及币种，产品详情却返回未审查重定向；[国泰 017028 2024 概要](https://st.gtfund.com/pis/www/CN_50010000_017028_FA010080_20240001_017028_20240613_090000_01.pdf) `5375f70179781a633a75fe986bc52be24c95242b15ee98062ff4171ffcf4a135` 不证明当前申购；[博时兄弟份额页](https://www.bosera.com/fund/013425.html) `d14d6d0c5045ec7dbd78cb855b614dd67651b327c578f5a1ce128cdd16489c9b` 列 050025 等代码，但 013425 美元 A 的暂停提示不转嫁给 050025 人民币 A；[广发 270042 产品页](https://www.gffunds.com.cn/funds/?fromsearch=1&fundcode=270042) `694d42d742b173b9f1846e7438a1cedfa05755d4012c76aad8219aaccda1dada` 证明人民币 A 和基准，通用购买入口仍不足以证明实际现行场外通道。因此这五个主代码列 `OTC_ELIGIBILITY_UNRESOLVED`。 [华安 2025 年年报](https://www.huaan.com.cn/upload2010/2026/03/31/012109197_42f7f99b-4fb5-3021-b62c-2f52d5507d46.pdf) `f05742715faef81bc2e9d96636e98e80e7a80c9ddf43ee889746f9b0d3996668` 将 040046/014978 A/C、基准和目标 ETF 159632 绑定，但该件不够确认现行交易币种；040046 主分类仍为 `SHARE_CLASS_UNRESOLVED`。

逐字段 URL、正文哈希、抓取 UTC 和定位符保存在追加证据 `D:\Asset Manage\Personal-Asset-Management-wu-013\.venv\source-acceptance-20261013\source02-field-evidence-v5.json`（SHA256 `5bf1397a9650281e7c3a0259c617441d0b199849eeae447220f71ff82fe8ff8f`），其余旧事实沿用未改的 v4 JSON。归一化表的 `status` 针对确切份额；一个主代码的临时排除不代表所有兄弟份额都已排除。

## 网络与完整性边界

本轮 17 个此前 `198.18.0.0/15` 阻断的精确经理人域名均新鲜解析到公网：`www.99fund.com`、`www.dcfund.com.cn`、`www.huaan.com.cn`、`www.fund001.com`、`www.bosera.com`、`www.gffunds.com.cn`、`fund.chinaamc.com`、`m.chinaamc.com`、`win.wjasset.com`、`www.jsfund.cn`、`www.cmfchina.com`、`st.gtfund.com`、`www.gtfund.com`、`www.thfund.com.cn`、`www.htscamc.com`、`www.byfunds.com`、`www.ccbfund.cn`。只读 DNS 快照 `D:\Asset Manage\Personal-Asset-Management-wu-013\.venv\source-acceptance-20261013\source02-restored-17-dns-20261013.json`，SHA256 `52a88cd17826fdd19b0a05734107fbd18f8b88746ef9c7df95ee59f46a728248`。另两个新目标 `wap.huaan.com.cn`、`m.ccbfund.cn` 仍是本机 Fake-IP，不发送 HTTP、不改 DNS。

27 个确切目标按现有 `PublicHTTP`、每目标至多一次 GET 评估：20 次 HTTPS 成功、2 次嘉实产品页重定向被拒、2 次宝盈 PDF 在 TLS 握手阶段提前断开、3 次 DNS 阻断未发请求。成功数不等于业务事实或 SOURCE PASS。四批请求记录 `source02-primary-20261013-requests.json`、`source02-primary-20261013-batch2-requests.json`、`source02-primary-20261013-batch3-requests.json`、`source02-primary-20261013-batch4-requests.json` 位于上述忽略证据目录，SHA256 依次为 `110cbc2d29a4d3918170f2c5e0e25fe089fb51ae393d43fa6a471507bf89dc01`、`fd8c5d596ce07e6a7e4ebe638abb1a568b0be2e12f2eb22c70480db4f21c6a42`、`46471313bef4bde4494d34a5ecb3c8a50178895f51d7fafbb29eef55846e72da`、`da172f0d32fdab5bdb841c5b7257e2273c00541768c764ecb373c0fc61d54600`。未跟随 HTTPS→HTTP 或任何未经审查重定向，未改变 TLS、SSRF 或指纹策略。

## 完整两池与其他 SOURCE

目录日期固定为 2026-06-30。本轮官方经理人页面已经揭示多只基金的额外 C/E/I/美元份额，包括汇添富五份额、嘉实五份额和博时多个份额；因此 40 个名称行不能直接等同于现行实际份额池。别名“美国500/标普500”、“纳指/纳斯达克100”、ETF 联接的目标名称、设立于目录日期之后的新基金及更名／合并仍可能遗漏。未取得更晚的完整权威目录及跨经理人当前场外销售状态总表，明确记录 `CURRENT_COMPLETENESS_UNRESOLVED`。SOURCE-02 仍 `NOT_VALIDATED`；单只 019547 正面判断不构成 SOURCE-02 PASS。

SOURCE-01 保持 44 `ACCEPTED`、6 `CORROBORATED`、30 `PARTIAL`、4 `UNKNOWN`，业务 NAV 接受数 0。六只指定基金本轮没有由独立官方证据证实的**新正常披露业务日**，因此未重复 GET，也未制造第二周期。SOURCE-03 T2 `NOT_EVALUATED / UNAVAILABLE_AS_ALLOWED`、FX 适用性 `UNKNOWN`；SOURCE-05 周期自动读取与长期派生报价留存许可仍 `UNRESOLVED`；SOURCE-06 六券同券合同关键字段尚缺，未按惯例推断。三者均 `NOT_VALIDATED`。

无 SOURCE PASS 候选，故本轮不触发 PASS 前独立 Reviewer；此前两笔未审的文档评估提交不能在未来未经复审就支撑 PASS。运行代码和测试 Blob 未修改，不为文档补充重复全量运行测试；历史后端回归仍 `INTERRUPTED / NOT PASS`。下一可执行工作是 WU-014 对剩余 24 个未确证实际份额候选和现行场外状态逐项追证，及 WU-013 在确有新的六基金正常披露业务日后再采集。生产适配器和后继 SOURCE 依赖 WU 继续受冻结前置约束。
