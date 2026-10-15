# SOURCE02 嘉实021838 I类个人自身直销适用性候选（2026-10-15）

作者候选，待 fresh exact-SHA 独立法律适用及证据审查。仅复核已评估的 `021838` I类人民币份额。起点 `2343c5a0bebf83828805e3bca0208d73a9e55971`，分支 `source02-exact-share-next-20261015`。不重新调查其他15条未决、不改变官方QDII全集未知状态、不扩大最终目标基金集合。

作者建议：将021838从 `UNRESOLVED` 调整为 `TEMPORARY_CURRENT_EXCLUSION`。理由是现有发行人法律披露可组合证明该精确I类的个人投资者及管理人自身直销适用性，而原已审精确I类当前暂停事实仍在。该调整尚未被接受，未修改旧受审文件、accepted manifest、DEVELOPMENT_STATUS或main计数。

## 法律适用链

| 环节 | 既有证据与精确定位 | 本次适用解释 |
| --- | --- | --- |
| 原基金个人投资者范围 | [嘉实2022-09-20开放公告](https://www.jsfund.cn/plat_files/upload/product_ann/20220919/202209191663570601383/%E5%85%B3%E4%BA%8E%E5%98%89%E5%AE%9E%E7%BA%B3%E6%96%AF%E8%BE%BE%E5%85%8B100%E6%8C%87%E6%95%B0%E5%9E%8B%E5%8F%91%E8%B5%B7%E5%BC%8F%E8%AF%81%E5%88%B8%E6%8A%95%E8%B5%84%E5%9F%BA%E9%87%91%EF%BC%88QDII%EF%BC%89%E5%BC%80%E6%94%BE%E6%97%A5%E5%B8%B8%E7%94%B3%E8%B4%AD%E3%80%81%E8%B5%8E%E5%9B%9E%E5%8F%8A%E5%AE%9A%E6%8A%95%E4%B8%9A%E5%8A%A1%E7%9A%84%E5%85%AC%E5%91%8A.pdf) L40@P0–L41@P0-1，主代码L6@P0 | 投资者范围明确包括符合法律法规的个人投资者，涵盖合资格大陆自然人。这里使用的是明确的基金整体投资者范围，不冒称新检查了基金合同逐字术语定义，也不把该公告的A/C销售grant转给I。 |
| 原基金到联接基金连续性 | 既有 `js-2023q4-target`，2023年第4季度报告 L16@P1–L17@P1明确现联接基金由原指数型基金变更而来；L25@P1主代码仍016532、L27@P1合同生效日仍2022-09-15 | 适用同一基金的投资者范围，不依据相似简称连接两只基金。报告明确连续性；本次不推断精确变更生效日期。已闭合016532→159501→NASDAQ100关系照旧，不重证。 |
| 精确I自身申购grant | [发行人2024-07-17增加I公告](https://paper.cnstock.com/html/2024-07/17/content_1944256.htm) L152–153、L159、L188、L190 | 对该法律全名基金增加I人民币，类别依据费用收取方式；投资者可选择I代码；公告明确自2024-07-18办理I申购、赎回及定投，并对本基金I单独规定人民币1万元上限。个人适用来自基金整体个人scope与本次向投资者作出的I自身grant的组合。 |
| 精确I管理人自身直销 | 同一I公告 L205–218 | “I类基金份额适用的销售机构”明确嘉实基金管理有限公司直销中心及网上直销。没有将银行、代销机构或A/C直销渠道当作本I渠道证据。 |
| 精确代码/类别/币种与暂停 | 已审v10逐码身份、wave6/wave8精确官方原件；当前表同一行明确016532/016533/021838、A/C/I人民币及暂停申购/定投 | 021838 I/CNY身份沿用；I创建在固定snapshot截止前。既有当前暂停观察捕获于2026-10-14，精确暂停起始2026-02-03，本次未新抓取、未改写为2026-10-15 fresh current check。 |

上述论证是对适用法律披露组合的作者解释。要求新类别在已有适用基金整体个人范围之外再逐字重复“个人I”会引入用户未要求的额外正面门槛。本次也不因类别名“I”推定仅机构。

## 反证及证据边界

在保留的同一I公告正文L138–293和相关既有精确行中，没有观察到I仅限机构或排除个人直销的矛盾条款。实际限制保留：I只有人民币；开通时单日单账户人民币1万元上限；L201明确I暂不开通转换业务；现有2026精确I申购/定投暂停。转换业务未开通不否定已明确的申购grant，历史1万元也不是当前可申购额度。

这不是全市场或全时段“无任何限制”的absence证明。保留web文本中的图片表格未转换为文字，本次未重新检查图片形式的合同前后文对照表；精确代码/类别/币种采用已审原件身份，不从未读图片猜测。独立审查需裁定该整体个人scope、明确基金变更连续性及I自身积极grant是否足以成立otherwise-eligibility；若存在适用的I-only反证，应拒绝或收窄候选。本次没有假称已取得全部后续法律文件或新current扫描。

旧closure包 `js-2024-add-I.tool_transcript_keys` 对早期I条款的定位不完整。本次append-only补明：全文前段L138–196在 `web-tool-results-v2.json#items.w_efund_direct_limits_and_identity`；后段L180–293在 `#items.w_jias_direct_legal_open`。旧列出的 `w_jias_official_legal_notice` 实为另一2022公告，`w_gap15`不能支撑所需2024前段。新JSON逐文档先匹配exactURL分段，再匹配完整line/page locator；重复窗口同locator须逐字一致，否则脚本失败。旧受审JSON及commit均未更改。

同名JSON保留36条关键原文及UTF-8 hash、原转录文件hash、section ordinal/hash、v10精确身份及原当前表876字节fragment核验。web文本、section或转录文件hash均是派生工具文本hash，不是官方PDF/HTML原始响应hash。当前暂停原件另有真实原字节SHA256 `782b239e72e7744a23633daa804b4a2bfcc367797091fbf795a2424ad3e28cc3`，其身份与时点分别保存。

## 计数与验证

| 82条既有评估行分类 | 当前接受计数不变 | 仅此021838候选通过后 |
| --- | ---: | ---: |
| OFFICIAL_CURRENT_POSITIVE | 22 | 22 |
| NO_CURRENT_RESTRICTION_PUBLISHED | 0 | 0 |
| TEMPORARY_CURRENT_EXCLUSION | 26 | 27 |
| INELIGIBLE | 18 | 18 |
| UNRESOLVED | 16 | 15 |

总数仍82，只有一条delta；表中候选计数不代表main已生效。剩余既有评估行不一定全属于最终完整目标集合。官方QDII全集、完整S&P500/Nasdaq100目标集合及必需OTC份额数仍UNKNOWN；recurring-use仍NOT_ADMITTED_NOT_IMPLEMENTED，SOURCE02仍NOT_PASS。

本lane网络操作0，未重复EID/既有manager失败路径，未访问SOURCE05/private quote。只新增本md/json。已核验引用转录hash、原当前表及精确fragment hash、关键原文跨窗口一致性、57 frozen/0 mismatch、backend tree仍 `ccccfc77c8c7a7dc78e59707830e12bdd15d677d`。外部生成器及hash在JSON，证据目录 `D:\Asset Manage\next-wave-evidence-20261015\source02-exact-share`。提交前做JSON重读、计数和Git范围/diff-check；docs-only不跑full backend。WU-014/WU-016、scheduler、cleanup、Gate8/Gate9、Release/Deployment均不由本候选授权。
