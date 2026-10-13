# SOURCE-02 未解决份额定向续查（2026-10-13）

起点为已独立审查的官方直销重分类 Work Commit `cdc64ac1d720b7e97e8fac09a89f42f64ad8ec26`。本批采用 `MANUAL_GIT_GOVERNANCE`，只追加 source assessment；BCR-001、Product V2、Frontend V2、ACR-005、Architecture V6、IPCR-002、Plan V3 均不重开。`019547` A/CNY、`019548` C/CNY 继续 eligible，本批未重新请求其页面，未重分类。SOURCE-02 仍 `NOT_VALIDATED / CURRENT_COMPLETENESS_UNRESOLVED`，不宣称 SOURCE、WU 或任何 Gate 通过。

## 结果与版本

本批针对博时两个尚缺个人直销前提的主候选，补齐 **10 个精确份额**的管理人直销、个人投资者、币种、基准和本次暂停证据，将其本批分类收窄为 `TEMPORARY_CURRENT_EXCLUSION`。当前 eligible 数仍是 Nasdaq-100 的两只招商人民币份额，S&P 500 为零。

新增[逐份额 v6](SOURCE02-direct-sales-share-class-pool-20261013-v6.csv)和[候选 v9](SOURCE02-direct-sales-candidates-20261013-v9.csv)。v6/v9 保留 v5/v8 **全部旧列的全部原值与行序**，追加 `followup_*` 和输入 Git 原文字节哈希列；本批结论读取 `followup_classification`，旧 `direct_sales_classification` 只保留历史判断。`followup_share_class/currency/subscription_status/benchmark` 是本批评估字段，不覆盖旧字段。除下述 10 行和两个候选汇总外，其余行的本批分类均继承旧版，继承并不表示本次重新验证。

输入 v5 Git 原文字节 SHA-256 为 `7f31f45512dc6b51fb7a4d047284e15c13044a8a4a7b3410d5f680ef9b0f9dbc`；v8 为 `2120633b6a81ed047f6ad2d262d00823d9367f20251653aa6ad338722bac7ca1`。两表仍为 61 个唯一份额/ETF 单位行、40 个唯一主候选代码；不把主代码汇总计为额外份额。

新版 v6 Git 原文字节 SHA-256 为 `d07a62c066661995499e49f59995fe622e6927fdcff0a9ee3ea0ccfe3d3dc35f`；v9 为 `be727b7e95724b5eea88f40b0bde9b6a220b7807544e1c3a5de2171944544431`。

| 本批分类 | S&P 500 份额/ETF 行 | Nasdaq-100 份额/ETF 行 | 合计 |
| --- | ---: | ---: | ---: |
| VERIFIED_CURRENT_ELIGIBLE | 0 | 2 | 2 |
| TEMPORARY_CURRENT_EXCLUSION | 5 | 5 | 10 |
| NO_MANAGER_DIRECT_SALES_EVIDENCE | 7 | 22 | 29 |
| SHARE_CLASS_UNRESOLVED | 0 | 4 | 4 |
| EXCLUDED_ETF_EXCHANGE_ONLY | 4 | 11 | 15 |
| EXCLUDED_BENCHMARK_MISMATCH | 1 | 0 | 1 |
| HISTORICAL_ONLY | 0 | 0 | 0 |
| **合计** | **17** | **44** | **61** |

| 本批分类 | S&P 500 主候选 | Nasdaq-100 主候选 | 合计 |
| --- | ---: | ---: | ---: |
| VERIFIED_CURRENT_ELIGIBLE | 0 | 1 | 1 |
| TEMPORARY_CURRENT_EXCLUSION | 1 | 1 | 2 |
| NO_MANAGER_DIRECT_SALES_EVIDENCE | 4 | 9 | 13 |
| SHARE_CLASS_UNRESOLVED | 1 | 7 | 8 |
| EXCLUDED_ETF_EXCHANGE_ONLY | 4 | 11 | 15 |
| EXCLUDED_BENCHMARK_MISMATCH | 1 | 0 | 1 |
| HISTORICAL_ONLY | 0 | 0 | 0 |
| **合计** | **11** | **29** | **40** |

## 逐份额证据

每个份额使用自己代码绑定的当前产品页与销售机构页；`016055` 和 `013425` 沿用此前同日成功抓取原件，本批没有重复 GET。其余八个产品页为本批新原件。每页标题绑定确切份额和币种，产品头部显示“暂停申购”，购买操作为 disabled；产品“销售对象”列明确个人投资者。不是把主代码的暂停状态移给兄弟份额，也不把 disabled 按钮自身当作个人资格证据。

| 池 | 代码 / 份额 / 币种 | 精确产品页 | 产品原文 SHA-256 |
| --- | --- | --- | --- |
| Nasdaq-100 | 016055 / A / CNY | [016055](https://www.bosera.com/fund/016055.html) | `8fb0c1871ff437b277582ba80bd6704308b1e7e1962225336ff5991d1595dfe0` |
| Nasdaq-100 | 016056 / A / USD_SPOT | [016056](https://www.bosera.com/fund/016056.html) | `dfb1f82cfb9baf535fe334a44527d40a133c57c72790d370ff44a99b5414c549` |
| Nasdaq-100 | 016057 / C / CNY | [016057](https://www.bosera.com/fund/016057.html) | `f7c707de4be52f0e4191b99cd664e642262be827f8fe50ccaefaded48149eed7` |
| Nasdaq-100 | 016058 / C / USD_SPOT | [016058](https://www.bosera.com/fund/016058.html) | `aa64af6ab10794a3640b98ce1de3dc4e1f3564f07936095b637bc8059272ac62` |
| Nasdaq-100 | 024237 / I / CNY | [024237](https://www.bosera.com/fund/024237.html) | `4a77608b0d4975f6c6d992dc25b844b09b288e98b5871b83fd4ba75016edfe6f` |
| S&P 500 | 050025 / A / CNY | [050025](https://www.bosera.com/fund/050025.html) | `4268013a875343de0ee0ff449ce536a28217b0b14521f112eae21802284c1cf3` |
| S&P 500 | 006075 / C / CNY | [006075](https://www.bosera.com/fund/006075.html) | `6e6d396f28a23c533d82cb74a53018a19202bca250933c28376ea59ebafb2db3` |
| S&P 500 | 013425 / A / USD_SPOT | [013425](https://www.bosera.com/fund/013425.html) | `d14d6d0c5045ec7dbd78cb855b614dd67651b327c578f5a1ce128cdd16489c9b` |
| S&P 500 | 013499 / C / USD_SPOT | [013499](https://www.bosera.com/fund/013499.html) | `9d8336889a56441a0c0df8cdabda2981cdfbaa42e194c937280fcda910e4816a` |
| S&P 500 | 018738 / E / CNY | [018738](https://www.bosera.com/fund/018738.html) | `538ead98574ecbb8eaf38d81a22b81e59ba1bea25e0ba9f65e77ff943d075b42` |

每份额的销售页为确切 literal URL `https://www.bosera.com/service/fundSalesOrg.do?fundCode=<上表代码>`，均已逐一通过原 PublicHTTP 读取，未由字符串模板自动注册生产来源。销售页标题及代销区标题绑定代码和份额，另在“直销机构”表列博时自有网上直销与北京直销中心，并与代销机构分列。十份额的销售页响应哈希、精确请求、抓取 UTC、原件路径与定位符均在 `field-evidence.json`，不依赖第三方代销覆盖。

管理人[纳指法律目录](https://www.bosera.com/column/index.do?classid=0002000200030004&fundCode=016055)的最新招募说明书为 2026-09-30；[现行官方原件](https://www.bosera.com/common/downloadFile.do?fileId=690DFC8BAF0AF1BB673D2021AE10E034) SHA-256 `f514d7c36fc73c22536715b22943edf296460cfeebbfd66620ff0457401a3edf`。其定义个人投资者，A/C 人民币及美元份额、I 仅人民币；投资章节明确 Nasdaq-100 价格指数，申购章节给 A/C/I 人民币和 A/C 美元份额的普通申购规则；服务机构章节列北京直销中心及中国大陆地址，投资者服务章节列管理人 App 直销。OOXML 定位为 `word/document.xml` 的 `/w:document/w:body/w:p[114]`、`[151]`、`[459]`、`[698]`、`[699]`、`[1289]`–`[1291]`、`[2089]`。

管理人[标普法律目录](https://www.bosera.com/column/index.do?classid=0002000200030004&fundCode=050025)的最新招募说明书也为 2026-09-30；[现行官方原件](https://www.bosera.com/common/downloadFile.do?fileId=6071FD6BD68DEF4E3BF696289DADEB15) SHA-256 `cb2d523e3cdf3e6f67af6dbd1437b2d688fd1f9247f5ea108a619b418b5621d4`。其定义个人投资者及管理人直销机构，A/C 分人民币及美元现汇、E 仅人民币；标的是 S&P 500 Net TR，基准为经汇率调整的指数 95% 加人民币存款 5%；申购章节分别明确人民币和美元现汇均可通过直销机构购买，服务机构章节列北京直销中心及中国大陆地址。定位为同一 OOXML 结构的 `[99]`、`[105]`、`[132]`、`[311]`、`[315]`、`[560]`、`[561]`、`[1114]`–`[1116]`、`[1853]`。

这里的大陆个人直销前提由本基金现行个人投资者法律范围、份额申购规则、大陆管理人及直销地址、每个代码的当前个人销售对象与直销机构页共同支持。美元份额不因人民币借记卡入口就被假定支持网上美元支付；管理人直销也包含上述北京直销中心。本批没有读取交易账户页、登录、开户或发起交易，也不声称真实账户受理已验证。

这些法律文件只支持本批 SOURCE-02 字段评估，不构成 SOURCE-01 的法律版本或 NAV admission；SOURCE-01 的独立准入与正常披露周期要求不变。

因此两组目前已识别的五份额均暂时排除；主候选 `016055` 和 `050025` 只是已识别份额的汇总。`024237` 的币种从原 UNKNOWN 获得新 CNY 证据，但原币种值仍保留。原 v5 的 11 条暂停记录中只为博时 `016055`、`013425` 补齐个人直销前提，其余九条暂停仍无完整直销前提，不升级为临时排除；本批另外八条新增精确页面的暂停状态也有独立代码绑定。

## 完整性与访问边界

本批重新读取 CSRC [候选骨架页](https://www.csrc.gov.cn/csrc/c101900/c1029655/content.shtml)，SHA-256 `b8aabe0a1545f229851f23e6ebe230db3ae8b588d9e0fe75a6eab5133824f590`；页面仍指向截至 2026-06-30 的产品索引，不是更晚的现行直销全份额目录。旧 XLSX 原件不重复请求。针对目录后成立/增设、改名和联接漏项做了定向发现检索，但未取得足以新增份额的官方原件；搜索摘要、第三方基金页及目录未读取文件都不作为本批事实证据。

管理人[当前产品目录](https://www.bosera.com/fund/index.html)原文 SHA-256 `79046143584f6e6767fa6769a738f43a8ecf501cd6a60cdbf6166707e09cdce9`，内嵌 `window.fundListJson` 有 769 行。本批按纳斯达克100/纳指100/标普500/美国500及英文别名查得 12 个目标相关代码，即上述 10 份额和 `513390`、`513500` 两个 ETF，均已在旧 v5。ETF 联接当前简称不含“指数”，也被本批识别；纳指法律文件及页面保留从原指数基金转为联接的历史关系。本目录只支持博时的定向核查，不能把名称检索无新增行解释为跨管理人完整性，亦不能排除名称完全没有目标指数的其他联接漏项。

剩余 **33 个已有份额行**仍未解决（S&P 500 7 个缺直销证据；Nasdaq-100 22 个缺直销证据加 4 个身份未闭合）。候选层仍有 13 个缺直销证据、8 个份额未闭合；没有精确份额行的 `007721`、`018043`、`513110`、`019524`、`019736` 继续保留。目录后新基金/份额、跨管理人的更名、名称不含指数的联接以及当前所有合格直销份额的完整覆盖仍未闭合。AMAC 只可辅助管理人映射，不作全基金 manifest；EID 保留候选身份，本批未重试其已封闭 TLS 失败，也不采用 HTTP/TLS 例外。

本批仅 26 个新 literal GET：14 个首批 HTML、10 个补充 HTML、2 个官方 DOCX 原件，全部 HTTPS 200；无新 HTTP 失败、重定向跟随或重试。请求前 `www.bosera.com`、`www.csrc.gov.cn` 均公网 DNS，原 PublicHTTP 在每个 GET 再检查 DNS，TLS 校验保持启用，环境代理/认证关闭，fresh cookie jar、拒绝重定向、每目标 `max_attempts=1`、体积上限 16 MiB、同主机间隔 5 秒。DOCX 响应 MIME 为 `application/octet-stream`，在该两个已审查 literal 下载目标明确允许，并以 ZIP/OOXML 解包验证内容；没有宽化 PublicHTTP MIME 或生产 registry。

此前已封闭的嘉实详情重定向、宝盈 PDF TLS 提前断开、天弘文件主机/华泰柏瑞等 Fake-IP 及 EID TLS 兼容失败不反复重试。没有修改 DNS、Clash、TLS、SSRF、HTTP 客户端、依赖、冻结正文或 `.gpt-codex`。没有 production adapter、source registry admission、scheduler、持仓或业务 observation；持续匿名采集、长期留存许可仍待独立核实。

## 原件、provenance 与验证

本批证据根为 `D:/Asset Manage/continuation-evidence/source02-unresolved-followup-20261013/`；新 HTML 原件在该目录或 `batch2/`，文件名为响应 SHA-256 加 `.body`；法律原件在 `legal/<上文SHA-256>.docx`。沿用的两件旧产品原文位于 `D:/Asset Manage/Personal-Asset-Management-wu-013/.venv/source-acceptance-20261013/<产品SHA-256>.body`，旧请求记录及 UTC 在字段证据逐行保留。

| 根目录下记录 | SHA-256 |
| --- | --- |
| `batch1-requests.json` | `b4dbf62ea79fda6c2f6308d4634a44122fe41a1c21bc410f08bf9c6d69549a13` |
| `batch1-dns.json` | `812b777eb0047119b468da75d7eddbd21c09e12a1014d781ebe26f43586c6418` |
| `batch2/batch1-requests.json` | `3f4070d93007422588f3399dafa4a34b7188854589f7fb768b994f89461d1e75` |
| `batch2/batch1-dns.json` | `450f576786e008b4e0d2b2c610390572dec08d39e36284479b26c75faaed708c` |
| `legal/requests.json` | `16cdb77fae75f8c63eda91835e942a78b3899aad2f7a241a6c8555f0c57ba636` |
| `legal/dns.json` | `8376b325acf95df54967621883fe5d55e68b64f899b55209c25507ce3b2fc2fb` |
| `field-evidence.json` | `011160cceb0037648d8dbc908d8e98715b472eb67debadc2cc849a701e6afeed` |
| `conversion-verification.json` | `cf53642cdd7366ed28440c554c0a5ac77bf9f29ebcfdad125b63bb579d7ebaac` |
| `independent-readback-verification.json` | `30ab332dbb35860de3ef2598537719667f4d0c17d78960caa5d2356664170fed` |

本地只读收集 helper 均在 `D:/Asset Manage/continuation-evidence/`：`source02-unresolved-followup-fetch-20261013.py` SHA-256 `346cc143c1a069eaf0c63a5f62fcab10ebc3a57442cee7b913470d3af0c9797d`；`source02-unresolved-followup-batch2-fetch-20261013.py` `8380a2adb895f65550e8e4253e0231f633efc1cf2cfe923594a4b4df0cd6fffc`；`source02-unresolved-followup-legal-fetch-20261013.py` `a64cae69b44c1fca77a520883786b694fc91f31ba559b2458d2b3c4f27a8cbec`。首批使用已存在的 `C:/Python313/python.exe`，后两批使用项目现有锁定 runtime `D:/Asset Manage/Personal-Asset-Management/backend/.venv-current/Scripts/python.exe`；均只导入当前工作树未修改的 HTTP 与 literal registry 类，无业务数据库导入。

转换 helper `D:/Asset Manage/continuation-evidence/build-source02-unresolved-followup-20261013.py`，SHA-256 `d999ef61184a61a0c9782b844181075344078c31c506314872f3f574e8f8da85`，以 bundled Python 实际运行成功。它从起点 Git 原对象读取 v5/v8，断言 61/40 行、唯一代码、26 个互异成功 GET、所有响应原件哈希、十份额自己的代码/暂停/disabled/个人销售对象/直销页，校验两份现行法律文件日期，回读新版 CSV 逐字段验证全部旧值不变，并断言两只招商 eligible 不变。产品目录 769/12 行及新分类分池计数亦由脚本实际断言，结果保存于上表转换验证记录。文档与 CSV 改动范围以 `git diff --cached --check`、`git diff --cached --name-only` 和提交后 parent/工作树核对为准；本批没有源码或测试变更，不以历史测试结果支持本次 SOURCE 结论。

另实际运行 `D:/Asset Manage/continuation-evidence/verify-source02-unresolved-followup-20261013.py`（SHA-256 `52809814d7e4dc2ff3e94991caedac966b0a96b526b624c66aed0448bb7d4fbd`），从暂存 Git 原对象独立回读比对旧列、精确变更代码、分池计数、33 个未解决行、26 个请求原件与 10 行 provenance，并检查仅上述三个新增文档/CSV、工作区无额外未暂存修改及 `git diff --cached --check` 成功。HTTP/registry Git blob 分别保持 `8b06223771bb2e9448c12bcae4fac2a753f70a62` / `922c7aa5297831550ab0c73c69a0fce79e8e4c67`。这是本批脚本回读验证，不是独立 Reviewer 结论；精确提交仍需主 agent 独立复核。
