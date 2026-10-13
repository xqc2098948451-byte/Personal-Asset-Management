# SOURCE-01 官方法律文件续查（2026-10-13）

本续查发生在 [字段验收转换](SOURCE-acceptance-conversion-20261013.md) 初版提交之后，沿保全的官方产品页中与具体基金代码相连的链接，只做八次单次受限 `PublicHTTP` GET。全部为匿名 HTTPS，原 DNS/SSRF、TLS、路径、MIME、大小和重定向边界未变；无 EID、ChinaBond 或生产采集请求。法律文件请求 metadata `D:\Asset Manage\Personal-Asset-Management-wu-013\.venv\source-acceptance-20261013\source01-current-legal-requests.json` SHA256 `7390275c8378922d4da4dc0e25fa7eea717f0cd82488df8fe33267fb3b9ed94a`，富国 PDF 后续请求 `fullgoal-legal-pdf-requests.json` SHA256 `abea27622dcf3b7b042beb7fad90f6b1176f22e86f9cfb8d575c184c00d901b6`；摩根官网产品页请求 `morgan-candidate-pages.json` SHA256 `0d4ac1a7f98fa66b3d2592fb0ae971cf53d3fd299b005f500dea15d4782bbb58`。两份易方达 PDF 的传输目标，是官网 percent-encoded anchor 解码一次后注册为不可参数化的完整 Unicode 路径；`PublicHTTP` 未改变或绕过，发送时由 HTTPX 正常 URI 编码。原始 anchor 和实际目标均在请求记录中。

| 基金/文件 | 本次精确 HTTPS 目标 | 结果 | 正文 SHA256 |
| --- | --- | --- | --- |
| 000307 A 资料概要 | `https://cdn.efunds.com.cn/owch/data/bulletin/20260918/易方达黄金交易型开放式证券投资基金联接基金（易方达黄金ETF联接A）基金产品资料概要更新.pdf` | 200 类成功；与此前原文 Blob 相同 | `bc5c9f6ee293cd4ddc0b16aed65cf2fe4121485c2a841c3be1e328dc1466fc9c` |
| 020602 A 资料概要 | `https://cdn.efunds.com.cn/owch/data/bulletin/20260811/易方达中证红利低波动交易型开放式指数证券投资基金发起式联接基金（易方达中证红利低波动ETF联接发起式A）基金产品资料概要更新.pdf` | 200 类成功；与此前原文 Blob 相同 | `c7cff21e0ca6b4eedef3208da14de2f3d52f42604cc6c568d6c9f540595b7553` |
| 021707 A 资料概要公告页 | `https://www.fullgoal.com.cn/noticedetails/107187/index.html` | 200 类成功 | `61a793ac620d025d0796b0e383fd94fac8b9be87a96310ac83565978888f5511` |
| 021707 招募说明书公告页 | `https://www.fullgoal.com.cn/noticedetails/107196/index.html` | 200 类成功 | `2d8dc32165a5c6ecedfbd0285a0841cb741df7daf3849e09accc83aa294f2df2` |
| 021707 A [资料概要 PDF](https://www.fullgoal.com.cn/wbs-file/fund_report/20260812/CN_50100000_021707_FA010080_20260036_021707_20260812_090000_01.pdf) | 官网公告页直接链接的完整 PDF | 200 类成功 | `ac89baa951774e6c9b1977165daed978a70800866d9c6794bc713d1a16e05ff6` |
| 021707 [招募说明书 PDF](https://www.fullgoal.com.cn/wbs-file/fund_report/20260812/CN_50100000_021707_FA010030_20260001.pdf) | 官网公告页直接链接的完整 PDF | 200 类成功 | `c1e2e673db9bf84b454aa8486cde397c26013c267393e538f22c9132b4244350` |
| 019172 摩根官网产品页 | `https://www.cifm.com/fund/019172/` | 200 类成功；原 HTML 为动态产品壳，未返回当前交易状态 | `9e2a42021349922447598abbe8682f8c3634ff5b112350e502df986afc658fc3` |
| 017641 摩根官网产品页 | `https://www.cifm.com/fund/017641/` | 200 类成功；原 HTML 为动态产品壳，未返回当前交易状态 | `e1dc35dcac5115c12b34ee061dcdc635d861a5a2d900b025090750baf2d2a7f3` |

两个易方达 PDF 分别在物理第 1 页绑定代码/A 份额及编制/送出日期：000307 为 2026-09-16 / 2026-09-18，020602 为 2026-08-10 / 2026-08-11。它们和此前保全的同哈希原件完全相同，故本次不增加独立事实，也不把重复取得相同文件算作新修订。

富国公告页分别列 2026-08-12 的 A 份额资料概要和 2026 年第 1 号更新招募说明书；PDF 物理第 1 页将 A 份额与 `021707` 绑定，资料概要明确“信息截至 2026-08-11”。招募说明书物理第 61 页规定各类份额 T 日收市后计算四位小数净值，并于 T+1 日内公告，特殊情况可延迟。这是**有日期的合同披露规则**，不是当前业务日的实际发布时间或完整假日日历。资料概要物理第 5 页还明确提醒：文件内容可能滞后，应同时关注临时/定期公告。因此“当前全局最新有效法律版本”仍不能只凭该页面与 PDF 封口。

摩根两个官网 HTML 只包含由 JS 填充的交易状态表头和费率模板，没有可绑定到 019172/017641 的当前申购状态；因此不据此把两只产品列为 `VERIFIED_CURRENT_ELIGIBLE`。官网另见 `ecmob.cifm.com` 直销产品目标，但该精确主机只读 DNS 返回 `198.18.0.28`，记录 `morgan-direct-host-dns.json` SHA256 `c7d7c690d01b7d834ca2475a814cc35fa8baebf4b32b856932a06fa3cbb6f855`；未尝试被原 `PublicHTTP` 拒绝的请求，也未改动 DNS/SSRF。其现行大陆场外资格仍未闭合。

六基金 14 维矩阵仍保持 42 `ACCEPTED`、6 `CORROBORATED`、32 `PARTIAL`、4 `UNKNOWN`；000307/020602 的重复 PDF 和 021707 的有日期资料并未解决当前法律修订链、实际 NAV 发布时间、完整日历、持续自动采集许可或不同正常披露周期。业务 NAV 接受数仍为 0，SOURCE-01 继续 `NOT_VALIDATED`。未覆盖或改写原验收 JSON；本续查是追加证据。
