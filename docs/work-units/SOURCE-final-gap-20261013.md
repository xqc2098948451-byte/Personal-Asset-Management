# 来源准入最终缺口续查（2026-10-13）

本记录承接 `d4f8cc8d646517a5e668724c2d66ac90ff211878`，仅记录候选及缺口。SOURCE-01/02/03/05/06 均为 `NOT_VALIDATED`；没有登记业务 observation、接受价格或合同版本，也没有开启生产 adapter、cleanup、发布或部署 Gate。原有全后端回归仍是 `INTERRUPTED / NOT PASS`。

## 冻结合同与代码的独立审查

用户将债券选择器确认为 `2604103 / 26农发贴现03`。原 `2604106` 的失败请求和矩阵继续作为历史证据保留，不迁移为新代码的事实。ACR-004 只更正该选择器并在安全投影中加入严格校验的 `curTimeStr`，保持 ACR-003 不留完整响应体、完整响应 SHA256、JSON 路径和原 PublicHTTP 边界。治理候选 `e08e93bb2804865279de9ca7938a3fa90176e982` 经全新独立 Reviewer PASS；审查记录 `D:\Asset Manage\continuation-evidence\independent-acr004-e08e93b-review-20261013.json`。冻结发布提交 `0be5d6f8fe3c04d1b1a6e10aa8953d88986a1fac`，V5 manifest 的 27 个正文 Blob 逐一核对通过。

独立代码候选先后在 `8279d004a5c609123af9b7c18fd52c42cbbb439f` 和 `952d887637d0e156f634451cde3bfd539d505791` 收到实际审查 Finding（测试误匹配 SHA、非法时区偏移被宽松解析）；修复后精确代码提交 `8148f195a1a1f3bf273abd58d6a9fbbac114d8eb` 经全新独立 Reviewer PASS，记录 `D:\Asset Manage\continuation-evidence\independent-acr004-code-8148f19-review-20261013.json`。该版本运行了 234 个相关测试；没有把旧 SHA 的 PASS 充作新 SHA 的审查，也没有重复完整后端回归。

## ChinaBond 两次受限 POST 与六券矩阵

代码合入后，唯一受限评估阶段仅向两个已审过的 HTTPS POST 地址各请求一次：

| Exact target | 实际结果 | 响应 SHA256 | 安全投影 SHA256 |
| --- | --- | --- | --- |
| `https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation` | 200，schema valid，六只正确代码均有 ABC_MATCH；2026-10-13T09:46:11.630367Z 完成 | `b3b4c1f44eba6415a29203dcc8e0f0e517f5414b66a0790923f1cfbf2608df49` | `9900714e105a971adc92df50d45688e9e0558436eed2d7015abd399ea9631b1c` |
| `https://www.chinabond.com.cn/cbiw/GetBase/queryBondByCode`，只查询 `2604103` | 200，schema valid，准确返回 2604103；2026-10-13T09:46:17.068582Z 完成 | `03b9d16443bcce54b7d5f2bd1056f54fee3748035f32c41e98be56f36bd79940` | `d42f5991f90b364acae22437d08579e8c8d5d890cfed56b2e3b67bf46f65487d` |

请求 metadata 与安全投影位于 `D:\Asset Manage\Personal-Asset-Management\.venv\chinabond-assessment-acr004-20261013\real-post-acr004-phase01\`；完整响应仅计算 SHA256，`body_path=null`、`body_retention=NOT_RETAINED`。该次报价响应 SHA256 与先前两次实际报价读取完全相同，不是新的不同发布周期。旧矩阵 SHA256 `223403efbcedf332859cde48e733f58a8d834ff6de518e6190924b5ee823f695` 保持不变；追加派生矩阵 `D:\Asset Manage\Personal-Asset-Management\.venv\chinabond-assessment-acr004-20261013\six-bond-field-coverage-post-acr004.json` 的 SHA256 为 `83a7a1b16049e814f3b67b689d434d4b38c8ca0f327efbaf885acef67403e32f`。228 行覆盖六券各 16 个报价字段与 22 个合同／惯例字段，计 63 个 `AVAILABLE_NOT_YET_VALIDATED`、165 个 `MISSING`、0 个接受事实。派生脚本在同目录 `derive_matrix_v2.py`；旧 2604106 负证据没有被继承到 2604103 行。

| 债券 | ABC 报价候选投资者买入／卖出全价（原值） | `curTimeStr` | 合同覆盖状态 |
| --- | --- | --- | --- |
| 250420 | 101.49 / 101.23 | 15:20:35 | 仍缺完整可接受条款 |
| 230407 | 102.93 / 102.87 | 15:20:35 | 仍缺完整可接受条款 |
| 250220 | 101.52 / 101.26 | 15:20:35 | 仍缺完整可接受条款 |
| 269953 | 99.59 / 99.53 | 15:20:35 | 仍缺完整可接受条款 |
| 2604103 | 99.43 / 99.37 | 15:20:35 | 详情券号匹配；合同事实仍未接受 |
| 260016 | 100.42 / 100.14 | 15:20:35 | 仍缺完整可接受条款 |

买卖方向依据官方页面标题和列标签作候选映射；价格的面值分母、币种、基准及业务可用性尚未验证，表中数字不能进入估值。`curTimeStr` 六行均为仅时分秒、无日期和时区的 `TIME_ONLY_UNZONED`；页面的 `quotationDate` 查询条件不能证明它可与行字段结合成报价时间戳。故 `source_quote_timestamp` 不成立，`fetched_at - source_quote_timestamp` 延迟为 `NOT_EVALUATED`，绝不使用 HTTP Date 或读取完成时间代替。2604103 详情另有 `couponIntrstRate=0.0`、`firstIssuePrice=99.34`、`prcpl=99.34` 等严格投影值，但单位与合同语义未验证；自由文本日期、币种及发行人字段未投影，不能从字段名推断。

ChinaMoney [2604103 发行上市公告](https://www.chinamoney.com.cn/chinese/ltss1/20260924/3424390.html) 的保全响应 SHA256 为 `3873202c91b40cfc7d5dcf063f993768369e02f13b100ce5afe2e0d59054f920`。券号、面值、发行价、贴现、日期及实际／实际字样可作候选，但该页面的允许来源角色、精确日计数变体及版本绑定未获准入，未计入 228 行已验证合同事实。六券仍缺完整现金流、结算／日历、复利、除息、不规则期及修订链。农发 503、国开 412、财政部路径降级重定向／404 的既有负证据维持原样，不重试或绕过。

[ChinaBond 网站声明](https://www.chinabond.com.cn/xxwsy/wzsm/202306/t20230613_852964577.html) 的既有保全响应 SHA256 `4c22de60967043f5597641667c6417ac8fe65d65988e3aa0856b6634bd7bb7df` 未明确授权本项目的周期性自动抓取及本地衍生报价长期保存。匿名非商业访问有条件条款，第三方复用仍有约束；官方公开文件的进一步受限查找也没有得到肯定许可。许可边界 `UNRESOLVED`，SOURCE-05 `NOT_VALIDATED`，ChinaBond 正式主报价来源替换 ACR 尚不成立，生产轮询 adapter 不实施。

## 六只基金与两类指数候选

SOURCE-01 的追加六基金 ×13 字段矩阵为 `D:\Asset Manage\Personal-Asset-Management-wu-013\ops\local\.artifacts\wu-013\SOURCE01-admission-matrix-20261013-v6.json`，SHA256 `cb2d17775e24f196e99803ff47e3c327c1c265159ccb2e84e39123061ec2feb3`；计 44 `CORROBORATED`、32 `PARTIAL`、2 `UNKNOWN`、0 接受来源事实。此前 v5 SHA256 `12de98e786d250fdeae92580bfce74408bcddaf7419d57d45a0f3fdcc5d10233` 保留不变。南方 016452 官方 [资料概要 PDF](https://www.nffund.com/main/files/2025/10/21/372412993470.pdf) 实际通过原 PublicHTTP GET，响应 SHA256 `5cdb224e3b3bab4279ee75654abdf9dfea10447122e3bcfce0753dd5341f1038`，物理第 1 页确认 A 类、代码和人民币，第 2 页给出经汇率调整的 Nasdaq-100 指数 95% 加税后活期 5% 的基准。该文件有明确编制／送出日期，但当前最新有效版本、场外资格及多个真实采集周期仍未封口；908 行历史 XLS 是一次响应，不是 908 个周期。

六只的有日期基准均已按各自官方资料定位。摩根页面实际引用的同域 [fundsearch.js](https://www.cifm.com/images/fundsearch.js) 经原 PublicHTTP 一次 GET，响应 SHA256 `99fd4b9aac1825129c94d29e4e59f6f5f2dcaaea03d38e49fe955cb824db8a4b`，2026-10-13T09:56:47.837860Z，原件在 `D:\Asset Manage\Personal-Asset-Management-wu-013\.venv\source-final-gap-20261013\`。脚本物理第 179-180、217-219 行明确把 XML `NetValue`、`TotalNetValue` 分别映射到“单位净值”、“累计净值”；第 187-190 行的货币基金特殊分支不适用于 XML `FundType=QDII` 的 019172、017641。两只的字段语义已有直接官方脚本佐证，但 XML/脚本没有显式每单位币种或逐行发布时间，当前有效版本、许可、日历和多个真实披露周期仍待核；业务日期是 XML `FundDate`，不能替代发布时刻。人民币份额不证明 FX 不适用，不能设 FX=1。可用的官方正文与采集许可、日历、当前版本和多个真实时点尚不足以使 SOURCE-01 PASS。

CSRC 2026-06-30 产品目录响应 SHA256 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0` 是候选骨架。追加 40 行清单 [SOURCE02-index-name-candidates-20261013-v2.csv](SOURCE02-index-name-candidates-20261013-v2.csv) 保留原 11 个标普 500、29 个纳斯达克 100 候选；更新的 016452 行有有日期 A 类、人民币和基准证据，但大陆场外资格及当前性未证明。当前主状态为 37 `SHARE_CLASS_UNRESOLVED`（标普 10、纳指 27）、3 `OTC_ELIGIBILITY_UNRESOLVED`（标普 1、纳指 2），0 `VERIFIED_CURRENT_ELIGIBLE`、0 `EXCLUDED_WITH_EVIDENCE`、0 `HISTORICAL_ONLY`。不得以名称、A 类或开放式推断可购买性或完整两池。EID 维持 `TLS_COMPATIBILITY_BLOCKED`，没有重试同一 TLS 失败。

SOURCE-03 的 T2 可维持 `NOT_EVALUATED / UNAVAILABLE_AS_ALLOWED`；条件 FX 为 `UNKNOWN`。SOURCE-06 仍受同券权威合同与批准来源角色约束；WU-018 的对应部分未完成。下一步可独立核实各基金当前官方文件、净值语义与不同真实发布周期，并逐个完成 40 候选的份额及场外资格证明；取得 ChinaBond 明确周期抓取／本地保存许可或正式替代来源证据前，不晋升 SOURCE-05。
