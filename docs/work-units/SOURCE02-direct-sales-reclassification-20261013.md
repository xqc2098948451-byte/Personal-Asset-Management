# SOURCE-02 官方直销口径重分类（2026-10-13）

本记录只重新解释已保留的逐字段证据，不改写旧评估，也不宣称 SOURCE-02 通过。生效治理链：BCR-001 / Product V2 / Frontend V2 publication `0194b36d91b24b0e70b9e1a3d9638b469b930df4` → ACR-005 / Architecture V6 publication `fe4cf67f6f3307982ed66e707e5c10a482d546f3` → IPCR-002 / Implementation Plan V3 publication `90f3472440b7f2a590645e679e47955eb4471250`；各阶段均经全新独立 Reviewer 对精确 Work SHA 复审，回执路径在各 manifest。重分类只在最后一步生效后制作。

输入保持不变：[v7 40 个主代码](SOURCE02-index-name-candidates-20261013-v7.csv) 的 Git 原文字节 SHA-256 为 `590cf697915707e86c76b21f9d6140bac2a89435b3fa5cca67360a3f15c7cf2b`；[v4 61 个份额/ETF 行](SOURCE02-share-class-pool-20261013-v4.csv) 的 Git 原文字节 SHA-256 为 `1dce41b769ac8b4494afa9f99f8d1c8e38b7c7c4abbfa3b3a16a1968bf6bab25`。新版 [候选 v8](SOURCE02-direct-sales-candidates-20261013-v8.csv) 和 [逐份额 v5](SOURCE02-direct-sales-share-class-pool-20261013-v5.csv) 逐行保留原列、source URL/hash、日期与旧状态，追加新分类、理由及输入哈希。只把符合新规则的**精确份额**标为 eligible；主代码的状态是其已识别份额的汇总，不是额外一只份额。

重分类脚本保存于本地证据 `D:/Asset Manage/continuation-evidence/generate-source02-direct-sales-20261013.py`，SHA-256 `7f90e945979e892cad7db6da15fb206bf9271a051d4283775d9f2dd493143086`；执行时从 Git 原始对象读取旧两表，断言 40/61 行、唯一键、原始哈希、状态计数、11 行暂停，并逐行回读新 CSV 验证所有旧字段值完全保留。该脚本只是本次证据转换，不是生产适配器。

| 新分类 | 40 主代码 | 61 份额/ETF 行 | 解释 |
| --- | ---: | ---: | --- |
| `VERIFIED_CURRENT_ELIGIBLE` | 1 | 2 | `019547` A、`019548` C，均为人民币份额；管理人直销当前仍可在每日 10 元限额内申购 |
| `TEMPORARY_CURRENT_EXCLUSION` | 0 | 0 | 无一条同时证明其他资格和面向大陆个人的管理人官方直销身份，再证明当前完全暂停 |
| `NO_MANAGER_DIRECT_SALES_EVIDENCE` | 15 | 38 | 缺确切份额面向大陆个人的管理人当前直销证据；部分另缺 benchmark/当前状态 |
| `EXCLUDED_ETF_EXCHANGE_ONLY` | 15 | 15 | 该行是 ETF 场内单位，不是本规则下的场外直销份额；其联接份额另行判断 |
| `EXCLUDED_BENCHMARK_MISMATCH` | 1 | 1 | `096001` 官方标的是 S&P 500 Equal Weight，非所需 S&P 500 |
| `HISTORICAL_ONLY` | 0 | 0 | 保留证据未足以正面认定其他候选仅属历史 |
| `SHARE_CLASS_UNRESOLVED` | 8 | 5 | 五个主代码没有可用精确份额行；另有份额类别或币种未闭合 |
| **合计** | **40** | **61** | S&P 500 主代码 11、Nasdaq-100 主代码 29 |

`VERIFIED_CURRENT_ELIGIBLE` 的两只精确份额为招商纳斯达克100ETF发起式联接（QDII）`019547` A/CNY 与 `019548` C/CNY。首次独立复审指出旧 v4 对 C 类复用 A 类产品页、且缺适用于大陆个人的原文定位；首版重分类候选 `d995451008e79e8dc534c95c00385cdadc5a1441` 因此**未集成**。针对该 finding，2026-10-13 使用**未修改的 PublicHTTP**分别读取 [A 类当前官方页](https://www.cmfchina.com/web/fundDetail/019547/)（响应 SHA-256 `d9f3c70a094549500c46f7da877441931779c9bf010e14a6b5e4b60e583edb21`）与 [C 类当前官方页](https://www.cmfchina.com/web/fundDetail/019548/)（`d3b33f8227a2e1ed28573635f51c8675af72346aadd9cdacb4b300ccdcff9c05`）：两页各自明确代码、A/C 份额、“限额”而非完全暂停、最低申购 1 元，并各自给出**未禁用的**精确代码申购入口 `https://direct.cmfchina.com/ecwebh5/trade/fundBuyIndex?fundId=019547` / `...019548`。该入口属于管理人自有直销域名；因下述 DNS 限制未访问该域名，也未观察后续跳转。本次没有访问账户或发起交易。

同时，[管理人 2026-09-01 公告](https://www.cmfchina.com/web/fundnoticedetail/226000/index.html)（原文 SHA-256 `03ce5963a3a1a6fc0171bb64b07a546cbae05810bd98e08e34292327455ff63e`）在同一份表中逐类列出 `019547` A 与 `019548` C，并说明自 2026-09-02 起**本公司直销机构**单日单账户单笔或累计超过人民币 10 元可拒绝；这是上限，不是新申购全停。[本基金招募说明书 2025 年第一号](https://www.cmfchina.com/fundarticle/20251128/20019508567691.pdf)（原文 SHA-256 `fae4736fe1208a76f2c773a14916895b451f84d0ef1fb74cf975367979825d8c`）的定义页明确“个人投资者”为依法可投资证券基金的自然人，A/C 均可申购；“相关服务机构”章节将招商基金及其官网交易平台明确列在**直销机构**，与非直销机构分列。由基金自身的个人投资者法律范围、管理人在中国大陆的官方直销入口、两份额当前页面和同代码直销限额公告共同建立大陆个人的正面资格；不能把单独的“购买”按钮或旧限额公告作为资格证明。招募说明书的最新有效版本仍需在 SOURCE-01 独立核实，不把该文件当作 SOURCE-01 admission。

四个精确 GET 均经原 PublicHTTP 的公网 DNS、TLS、MIME、体积与拒绝重定向边界返回 HTTPS 200，记录见本地 `D:/Asset Manage/continuation-evidence/source02-cmf-direct-sales-20261013/requests.json`（SHA-256 `b361495a9a722dc9a796a2b092e06224700e17a76a424a623cfd546ba4240f39`）；同目录保留各响应原文及 SHA-256。`direct.cmfchina.com` 本地仍解析到 Fake-IP `198.18.0.5`，因此**没有**对直销交易页做 HTTP 请求、登录或交易；该本机 DNS 限制不否定管理人公开页与公告的字段事实，也不证明真实账户受理。该逐份额结论仍不能证明两个基金池完整或匿名自动采集/长期保留许可。

原 v4 有 **11 个份额行观察到暂停申购**：Nasdaq-100 `015299`、`016055`、`018966`、`018967`、`018968`、`018969`、`021773`、`161130`；S&P 500 `018064`、`013425`、`161125`。其旧 `subscription_status=SUSPENDED` 与 source URL/hash 均在 v5 保留。现有证据未同时证明这些精确份额原本面向中国大陆个人通过管理人官方直销申购，因此新分类均为 `NO_MANAGER_DIRECT_SALES_EVIDENCE`，**不能**把经理人一般产品页的暂停状态直接升级为 `TEMPORARY_CURRENT_EXCLUSION`。后续如取得合格直销资格及当前完整暂停证据，可另作有版本的新评估。

`NO_MANAGER_DIRECT_SALES_EVIDENCE` 的其余逐份额代码详见 v5；S&P 500：`017028, 006075, 013499, 018738, 050025, 003718, 012860, 012861, 017641`，并包含上段暂停的 `018064, 013425, 161125`；Nasdaq-100：`000834, 008971, 016056, 016057, 016058, 016532, 016533, 016534, 016535, 021838, 003722, 012870, 012871, 270042, 016452, 019172, 539001, 012752`，并包含上段暂停的 8 行。五个无精确份额行的主代码为 `007721`、`018043`（天弘文件候选主机此前 Fake-IP 阻断），`513110`、`019524`（华泰柏瑞经理人主机此前 Fake-IP 阻断），`019736`（宝盈官方 PDF 此前 TLS 提前断开）。本次不重试、不修改 DNS 或 PublicHTTP，也不把未读取的文件当作否定销售事实。

按主代码汇总的 15 个直销证据未闭合候选为：S&P 500 `017028, 050025, 161125, 017641, 018064`；Nasdaq-100 `000834, 015299, 016055, 016452, 016532, 161130, 270042, 539001, 018966, 019172`。`SHARE_CLASS_UNRESOLVED` 的 5 个已有行是 `024237, 019441, 014978, 040046, 160213`（份额类别或币种未闭合）；另外 5 个主代码无行，故候选层该类共 8 个主代码。

**完整性风险仍未闭合。** 2026-06-30 CSRC 目录只是候选骨架；目录后新基金/份额、改名、名称不含目标指数的 ETF 联接及跨管理人的现行直销产品可能遗漏。38 个份额行无合格直销证据，5 个份额行身份未闭合，11 条暂停记录缺完整直销前提；不能用第三方渠道列表填空，也不能从**孤立的**页面“购买”按钮或历史限额推定当前直销。逐管理人匿名 HTTPS 可访问性、当前产品/法律文件版本、适用于大陆个人的渠道资格及持续使用许可仍待核实。新范围无需第三方代销覆盖证明，但仍需正面证明**所有**当前合格直销份额；因此 SOURCE-02 继续 `NOT_VALIDATED / CURRENT_COMPLETENESS_UNRESOLVED`，WU-014 生产 adapter、source/release/deployment Gates 均未获准。SOURCE-01 的 NAV 单位/语义、法律文件版本、披露周期、许可及多个真实正常发布周期要求完全独立；production cleanup 保持 DISABLED。
