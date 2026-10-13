# SOURCE-01 / SOURCE-02 续查（2026-10-13）

基于主线 `4b997da5b14a7b849c5eddf1b41e7843e646f506` 继续逐字段来源评估。本记录只接受能由确切原件证明的字段与抓取时点状态；SOURCE-01/02/03/05/06 均未晋升 `PASS`，业务 NAV observation 接受数仍为 0。未改动 `PublicHTTP`、SSRF、TLS、重定向或生产适配器；未修改本机 DNS/Clash，也未开启生产 cleanup 或发布/部署 Gate。

## SOURCE-01

保留 [v1 逐字段矩阵](SOURCE-acceptance-conversion-20261013.md#source-01六只基金)不变，追加 `D:\Asset Manage\Personal-Asset-Management-wu-013\.venv\source-acceptance-20261013\SOURCE01-field-acceptance-v2.json`（SHA256 `6af8b152673a0449029d6cc211d310a3f41bb6648707815f09094bdf0963b128`）。唯二状态提升是 019172、017641 的 `nav_display_unit`：经理人[019172 官网页面](https://www.cifm.com/fund/019172/)和[017641 官网页面](https://www.cifm.com/fund/017641/)分别在 HTML 物理第 109–110 行绑定确切代码／人民币 A 份额，并在第 4221–4231 行和第 4211–4221 行对“单位净值”表说明美元份额用美元、其他份额用人民币；各页末尾分别在第 4815–4825 行和第 4805–4815 行调用同域 [fundsearch.js](https://www.cifm.com/images/fundsearch.js)，该脚本物理第 179–180、217–219 行把 `NetValue` 映射为“单位净值”。两页原文 SHA256 分别为 `9e2a42021349922447598abbe8682f8c3634ff5b112350e502df986afc658fc3`、`e1dc35dcac5115c12b34ee061dcdc635d861a5a2d900b025090750baf2d2a7f3`；脚本 SHA256 `99fd4b9aac1825129c94d29e4e59f6f5f2dcaaea03d38e49fe955cb824db8a4b`。这只接受确切代码的展示单位 `CNY/fund_share`，不接受某条 NAV 数值、业务日期、发布时间或 FX 不适用判断。

| 代码 | ACCEPTED | CORROBORATED | PARTIAL | UNKNOWN |
| --- | ---: | ---: | ---: | ---: |
| 016452 | 7 | 1 | 4 | 2 |
| 000307 | 8 | 1 | 5 | 0 |
| 020602 | 8 | 1 | 5 | 0 |
| 021707 | 7 | 1 | 6 | 0 |
| 019172 | 7 | 1 | 5 | 1 |
| 017641 | 7 | 1 | 5 | 1 |
| **合计** | **44** | **6** | **30** | **4** |

仍缺六只基金当前**完整且有效**的法律文件修订链、基金专属的国内／境外开放和披露日历、实际发布时间以及不同正常披露业务日的独立采集；021707 的 NAV 展示单位仍为 `PARTIAL`，016452 的相关日历为 `UNKNOWN`。现有有日期概要、招募说明书和公告只能证明各自版本及规则，不能证明此刻最新版或完整日历。各官网匿名人工访问和 robots 证据不构成周期性自动读取／本地长期保留的肯定许可，该字段六只均为 `PARTIAL`。此前受限 GET 与本轮离线核对没有产生新的正常发布周期；历史多行和同窗口重复响应均不计数。因此 SOURCE-01 仍 `NOT_VALIDATED`，**PASS 条件不满足**。

## SOURCE-02

CSRC 2026-06-30 目录仍仅为 40 个**候选代码**骨架，原件 SHA256 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`。保留 [v3 清单](SOURCE02-index-name-candidates-20261013-v3.csv)不变，追加 [v4 清单](SOURCE02-index-name-candidates-20261013-v4.csv)（SHA256 `17c2a1490fdbb820fe94e73d7929349c1821f158087c1ea7ccd037faff702cc0`）与 `D:\Asset Manage\Personal-Asset-Management-wu-013\.venv\source-acceptance-20261013\source02-field-evidence-v4.json`（SHA256 `ae1c50b0b6c3a9fa7fefc99afc7d25f61bfdeb390c6ea28dba5aa7bfbc7f8c77`）。逐字段记录保留精确 URL、抓取 UTC、正文哈希、定位符与未解字段；未将候选名或 ETF 上市自动解释为场外资格。

上述 v4 CSV 哈希按 Git Blob 的 LF 原文字节计算；本机 `core.autocrlf=true` 的其他 Windows 工作树可将该文件签出为 CRLF，直接对签出文件求 SHA256 会得到 `bf015c31d81d8e4a2111feba72b07115509a585be5cb0630b0bc6750b2f87bc6`。核对候选时以 Git Blob、字段集合和行内容为准。

| 家族 | 候选 | VERIFIED_CURRENT_ELIGIBLE | EXCLUDED_WITH_EVIDENCE | HISTORICAL_ONLY | SHARE_CLASS_UNRESOLVED | OTC_ELIGIBILITY_UNRESOLVED | BENCHMARK_UNRESOLVED |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| S&P 500 | 11 | 0 | 2 | 0 | 8 | 1 | 0 |
| Nasdaq-100 | 29 | 0 | 2 | 0 | 23 | 4 | 0 |
| **合计** | **40** | **0** | **4** | **0** | **31** | **5** | **0** |

新增状态依据：

- [华夏 015299 产品页](https://www.chinaamc.com/fund/015299/index.shtml)（原文 SHA256 `b807be28773709b2f36eac51cd65f108491ac18298e30bba466f592c0d7ac25b`）与[018064 产品页](https://www.chinaamc.com/fund/018064/index.shtml)（`01a9e70bc4d0edcf124a774c4eb630d435309d627972c196fa02f476fd52d54c`）在确切代码页标题和“基金全称／基金代码／交易币种”处分别证明人民币 A、ETF 联接；两页在本次抓取时同一代码页均显示“交易状态 暂停申购”，故分别列 `EXCLUDED_WITH_EVIDENCE`，只代表当时不能新增申购。2025 年[015299 限额公告](https://www.chinaamc.com/upload/resources/file/2025/11/14/440929.pdf)及[2026 年节假日公告](https://www.chinaamc.com/upload/resources/file/2026/01/14/e348e56c01644153a9322e7ae210951f.pdf)分别证明有日期的份额／渠道、节假日安排，不覆盖当前暂停提示。两只的正式 benchmark 和唯一目标 ETF 身份仍待同版本法律文件精确绑定；`EXCLUDED` 是当下申购资格判定，不表示所有字段已验完。
- [富国 513870 产品页](https://www.fullgoal.com.cn/fundDetail/513870/index.html)（`ccca57806fa0eda8138b52b59838da1b147a4581a0229cb068de439bcce461d4`）证明确切 ETF 代码、人民币、纳斯达克 100 标的、一级销售商／二级交易商；其“购买／定投”按钮为 disabled。[2026-08-19 招募说明书](https://www.fullgoal.com.cn/wbs-file/fund_report/20260819/CN_50100000_513870_FA010030_20260001.pdf)（`fc220b5832feedd282ec631fa47d662e26c211c1c4e49708b8a1073022c62eb5`）物理第 45 页只允许日后依程序开通场外申赎，第 78 页给出指数／基准条款。现有证据既未证明当前普通大陆场外渠道，也未证明一切场外渠道均不存在，因此仅从 `SHARE_CLASS_UNRESOLVED` 移至 `OTC_ELIGIBILITY_UNRESOLVED`。
- [万家 019441 产品页](https://www.wjasset.com/products/qdii/019441/)（`3f3204019219247e1f6e589bebdf9749acc28caa7818d086788957849babeec1`）证明确切 A 类代码，但静态页面未绑定交易币种或可靠当前申购状态；通用“立即申购”模板不足以判定可买，主分类仍为 `SHARE_CLASS_UNRESOLVED`。发现的官方概要链接含百分号编码，`SourceSpec` 在请求前拒绝该字面路径；未修改规则或绕过取件。

只读 DNS 快照 `D:\Asset Manage\Personal-Asset-Management-wu-013\.venv\source-acceptance-20261013\source02-dns-snapshot-v2.json`，SHA256 `8303beea8166b38b5530c403a85e4a45048206dac40ee50bb281fc4aa94eb34a`：原阻塞的 `www.wjasset.com`、`f.chinaamc.com`、`www.chinaamc.com` 已恢复公网解析，原四个精确目标经原 `PublicHTTP` 重试为三次 HTTPS 成功和一次 `f.chinaamc.com` 证书主机名不符；该主机的 TLS 失败不视为可绕过，其余资料通过 `www.chinaamc.com` 自身的精确官方页面取得。新发现的 `www.99fund.com`、`www.dcfund.com.cn`、`www.huaan.com.cn`、`www.fund001.com`、`www.bosera.com`、`www.gffunds.com.cn`、`fund.chinaamc.com`、`m.chinaamc.com`、`win.wjasset.com` 仍解析到 `198.18.0.0/15`，记录为 `LOCAL_DNS_BLOCKED`，未通过这些主机发出 HTTP。EID 原有 `TLS_COMPATIBILITY_BLOCKED` 未重试。

进一步只读核对另外八个候选管理人域名：`www.jsfund.cn`、`www.cmfchina.com`、`st.gtfund.com`、`www.gtfund.com`、`www.thfund.com.cn`、`www.htscamc.com`、`www.byfunds.com`、`www.ccbfund.cn` 也均落入 Fake-IP 范围；不向这些主机发 HTTP。完整追加快照 `source02-dns-snapshot-v3.json`（同目录，SHA256 `e9f169456f66322b786c68eac4df9044b9aa64604660339d641c20f7c09a4c9f`）保留前一快照不变。

四个原目标的续查记录 `source02-targeted-after-dns-requests.json`、其后两个华夏页面记录 `source02-restored-followup-requests.json`、富国两件原文记录 `source02-fullgoal-513870-requests.json` 均位于上述忽略的 `.venv\source-acceptance-20261013\` 目录。40 行仍未达到现行完整两池的代码、份额去重和大陆场外资格证明；SOURCE-02 继续 `NOT_VALIDATED`。

## 其他来源与下一步

SOURCE-03 `NOT_VALIDATED`：T2 保持 `NOT_EVALUATED / UNAVAILABLE_AS_ALLOWED`，条件 FX `UNKNOWN`。SOURCE-05 `NOT_VALIDATED`：ChinaBond 周期性自动获取和长期本地保留的许可仍 `UNRESOLVED`，不扩大工程工作或提出生产替换 ACR。SOURCE-06 `NOT_VALIDATED`：六券同券合同证据缺口未由本轮新资料补齐；只在已批准的官方／合法托管来源上继续精确查证，不按市场惯例推算计息、交收、日历或除息。

后续可执行的是 WU-013 的下一次**确有新正常业务日**的六基金官方 NAV 采集与法律版本／许可证据核查，以及 WU-014 对剩余候选逐项补齐份额、币种、基准、目标 ETF 与当前大陆场外状态；不实施生产 adapter。没有任何 SOURCE PASS 候选，故未触发“PASS 前独立复审”；既有两笔仅文档评估提交也不能在未来未经独立复审就被消费为 PASS 依据。运行代码／测试 Blob 未变，既有全后端回归 `INTERRUPTED / NOT PASS` 状态未改写。
