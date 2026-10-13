# SOURCE-02 余项精确代码补查（2026-10-13）

承接 [ETF 候选补查](SOURCE02-etf-candidate-addendum-20261013.md)的 v6 分类及 v2 逐份额表，保留两版及其原证据不变。新增 [v7 40 项分类](SOURCE02-index-name-candidates-20261013-v7.csv)（Git 原文字节 SHA256 `590cf697915707e86c76b21f9d6140bac2a89435b3fa5cca67360a3f15c7cf2b`）与 [v3 逐份额/ETF 单位表](SOURCE02-share-class-pool-20261013-v3.csv)（SHA256 `9d701cc14fecdf3f14e4e839a6e20d859a5b4324f50bea27df0e65408c4099cf`）。40 项的代码、次序、家族均未变；仅 `096001`、`160213`、`159632`、`539001` 四项主分类有变化。

| 家族 | 候选 | VERIFIED_CURRENT_ELIGIBLE | EXCLUDED_WITH_EVIDENCE | HISTORICAL_ONLY | SHARE_CLASS_UNRESOLVED | OTC_ELIGIBILITY_UNRESOLVED | BENCHMARK_UNRESOLVED |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| S&P 500 | 11 | 0 | 3 | 0 | 3 | 5 | 0 |
| Nasdaq-100 | 29 | 1 | 4 | 0 | 14 | 10 | 0 |
| 合计 | 40 | 1 | 7 | 0 | 17 | 15 | 0 |

[大成 096001 产品概要](https://www.dcfund.com.cn/home/working/download/202506/271650487hxk.pdf)原文 SHA256 `d5178a6ce24abfd99d7fdf0c199acc9cb3f7ebc0d7e3079d51c86624f77c636b`，物理第 1 页确证 A 人民币份额及代码，第 2 页确证基准是**标普 500 等权重指数（全收益）**，而非本池要判定的普通 S&P 500 指数。2026-06-30 CSRC 目录名称也明确保留“等权重”。因此主项列 `EXCLUDED_WITH_EVIDENCE / STRUCTURAL_BENCHMARK_MISMATCH`；这不是暂停申购式临时排除，也没有断言该基金已终止。若将来基准变更，须凭新版法律文件重评。

[国泰 160213 概要](https://st.gtfund.com/pis/www/CN_50010000_160213_FA010080_20250001_160213_20250127_090000_01.pdf)原文 SHA256 `29612bb265a00de1d83626eca55228903c58145db5ff5a265cc27a4ff2be6ee1`：2025-01-27 送出，物理第 1 页绑定代码、人民币交易币种、股票型普通开放式，第 2 页给 Nasdaq-100 总收益基准。原件未标 A/C 字母；表中忠实记为 `UNLABELLED_IN_DATED_SUMMARY`，不推断此后没有增设份额。当前大陆场外申购状态仍未证实，主项为 `OTC_ELIGIBILITY_UNRESOLVED`。

[华安 159632 当前产品页](https://www.huaan.com.cn/funds/159632/index.shtml)原文 SHA256 `6254e2106ade8beb075e91a2f53cb7130030360d78d780bb5f318f1cc786b94f`，确切代码栏绑定 ETF、CNY 及 2026-10-12 净值日；页面将交易状态指向申赎清单，不能从 ETF 身份或场内申赎推断大陆场外销售。[2025-Q4 官方报告](https://www.huaan.com.cn/upload2010/2026/01/22/002052407_1f2c8ca5-108d-371f-8a79-0ec1f06a9d2a.pdf)原文 SHA256 `b02f4fd96486ec74d1bb210df7a6ab76f25adfbc8c162f475ee5cb1ebfbc4146`，物理第 2 页有 Nasdaq-100 基准。因此仅升至 `OTC_ELIGIBILITY_UNRESOLVED`。

[建信 539001 A 概要](https://www.ccbfund.cn/u/cms/jx/brief/539001.pdf)原文 SHA256 `0b70bd1aaac4773822a2047cdd0f4b244afe573cdae141d6eb5ab1e7b520d9e7`、[012752 C 概要](https://www.ccbfund.cn/u/cms/jx/brief/012752.pdf)原文 SHA256 `2d8e663f6d310c463ee84b8ff9966ef013c99667ac6060388614f659ed9373cc`，均为 2024-06-28 送出的有日期版本；第 1 页逐份额绑定代码及人民币币种，第 2 页给经汇率调整的 Nasdaq-100 95% 加活期存款 5% 基准。A/C 进入表，主项升至 `OTC_ELIGIBILITY_UNRESOLVED`，没有用旧版概要判定今日可买。

v3 表为 **60 行、34 个主候选代码**。新增的六行是 096001 A、160213 原件未标字母的代码、159632 ETF、539001 A/012752 C，以及从此前已留存的[嘉实官方份额列表](https://www.jsfund.cn/Services/cn/jsp/product/DetailList.jsp)补入的 159501 ETF。嘉实原文锚点 `fundcode=159501` 与基金名直接相连，但没有精确交易币种或法律基准，所以该行 `currency=UNKNOWN`、`benchmark=UNRESOLVED`，主分类仍 `SHARE_CLASS_UNRESOLVED`；未重复 HTTP。剩余没有确切份额/ETF 单位行的六个主代码：`007721`、`513110`、`018043`、`019524`、`159513`、`019736`。其中 019736 官方宝盈 PDF 仍为原 TLS 提前断开，未重试同一故障；`m.ccbfund.cn`、`wap.huaan.com.cn` 旧 Fake-IP 阻断也未绕过。60 行不代表完整现行可买池。

本批 6 个精确官方 HTTPS 目标按原 `PublicHTTP` 全部成功；四个精确主机 `st.gtfund.com`、`www.ccbfund.cn`、`www.dcfund.com.cn`、`www.huaan.com.cn` 请求前均解析到公网。DNS 记录 `D:\Asset Manage\Personal-Asset-Management-wu-013\.venv\source-acceptance-20261013\source02-tail-batch-20261013-dns.json`，SHA256 `2dd15341fb2b2cab6fa64c6b7e4b092fb42cb004c6e9ff436a32c9fb92ec1361`；请求记录 `source02-tail-batch-20261013-requests.json`，SHA256 `56b2fa69ec42d401daeaa21b926c510f7098e218df46ed28e53749eb35fa9d2f`。与前两批合计 **42 个确切目标：35 HTTPS 成功、2 重定向拒绝、2 TLS 提前断开、3 本地 Fake-IP 阻断**。字段出处、原文哈希、抓取 UTC 与定位符见 `D:\Asset Manage\Personal-Asset-Management-wu-013\.venv\source-acceptance-20261013\source02-field-evidence-v7.json`，SHA256 `50b22635a2bc9c7a0d651c6cc68c203e6248dffae6a3a19d0d4d587a8e6115a6`。原文保留在同一忽略证据目录；无 DNS/Clash、安全边界、运行代码或测试修改。

**SOURCE-02 仍 `NOT_VALIDATED`，`CURRENT_COMPLETENESS_UNRESOLVED`。** 40 项仅是 2026-06-30 CSRC 名称候选，不是当前两池全量；别名、目录后新基金、增设份额、改名/合并及现行场外渠道继续待核。单只 019547 的经理人直销限额证据不支持整个池 PASS。SOURCE-01 仍 44 `ACCEPTED` / 6 `CORROBORATED` / 30 `PARTIAL` / 4 `UNKNOWN`，业务 NAV 接受数 0；六只指定基金本轮没有证实新的正常披露业务日期，未重复 GET。SOURCE-03 T2 `NOT_EVALUATED / UNAVAILABLE_AS_ALLOWED`、FX 适用性 `UNKNOWN`；SOURCE-05 权限未解仍暂停；SOURCE-06 同券合同字段仍缺。无 SOURCE PASS 候选，PASS 前独立 Reviewer 尚未触发。后端全量回归的历史状态仍 `INTERRUPTED / NOT PASS`。下一可执行工作是 WU-014 对余下六代码及其他候选的现行份额/场外状态继续精确追证；WU-013 等真正新披露周期；WU-018 只评估能补具体同券合同字段的官方文件。
