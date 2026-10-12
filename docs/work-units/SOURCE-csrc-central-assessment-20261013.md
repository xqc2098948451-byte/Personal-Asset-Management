# CSRC 集中披露发现与基金字段补漏

日期：2026-10-13（Asia/Shanghai）。这是与 ChinaBond 独立的 WU-013/014/015 source assessment，
不代表任一 WU/来源/Gate 完成。执行树 WU-014 HEAD 为
`483c94e08e8ff62373705c72708c62e3dea20bdc`；本轮只写新 ignored 证据。
[字段组合决议](../decisions/SOURCE-field-composition-20261013.md) 不改变完整两池覆盖、周期或许可要求。

## 集中入口发现与实际请求

旧 CSRC terms/directory/guide 原文没有 EID 链接。官方搜索只作 discovery lead；
原 PublicHTTP 实际读取2020-09-18启动公告，正文给出 schemeless `eid.csrc.gov.cn`，
说明投资者可免费查询依法公开信息，包括公募基金管理公司。
这不是本项目自动采集/本地归档许可，也不证明当前 platform 字段或 API。
只审核 canonical HTTPS `/`，没有跟随 HTTP downgrade 或猜 fund/JS/隐藏接口。

| Exact target | Actual result | UTC | Raw body |
| --- | --- | --- | --- |
| `https://www.csrc.gov.cn/csrc/c100028/c1000699/content.shtml` | observed HTTP200，text/html，13669B；原 transport 无 auth/cookie | fetched 2026-10-12T19:49:54.949387+00:00 | SHA `38ac1fe11debdebfa7b1ca7b4e50650e8a58c3edc7e5fc26fd947b069c84f5a6` |
| `https://eid.csrc.gov.cn/` | DNS `198.18.0.11` 非公网，原 guard 在HTTP前拒绝；transport0、status=null | request内DNS 2026-10-12T19:50:58.867326+00:00 | 无 response/body，不伪造 hash/fetched_at |

两 guarded GET attempts，仅一个实际 HTTP。EID未重试，未请求 robots/JS/fund paths，
无代理、DNS配置、SSL/SSRF修改。恢复需用户明确完成 exact host DNS调整后，仍经原 PublicHTTP。
0 EID body不能判匿名使用失败/成功、permission、API或 metadata 不存在。

## Central primary → gap-specific fallback

既有 CSRC XLSX（SHA `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`）
dated2026-06-30，Sheet1含14170 product rows，四列为序号/基金代码/基金简称/设立日期。
本轮只读原发布缓存，不重算外部 VLOOKUP、不执行宏或外链。
下表 central 身份单元格来自该目录，metadata补漏来自已保全的管理人原件，
不能归为新取得的 EID 数据，亦不能代表当前完整 universe。

| Code | CSRC locator | Existing official share class / trade currency | Dated legal type | Dated benchmark / named target ETF | Current mainland OTC |
| --- | --- | --- | --- | --- | --- |
| 016452 | Sheet1!B7126:D7126 | A仅搜索证据；currency UNKNOWN | UNKNOWN | precise benchmark / unique target UNKNOWN | UNKNOWN |
| 000307 | Sheet1!B147:D147 | 易方达黄金ETF联接A / 人民币 | 基金中基金 | SGE Au99.99现货实盘收盘价收益率95%+税后活期5%；易方达黄金ETF | UNKNOWN |
| 020602 | Sheet1!B10923:D10923 | 易方达中证红利低波动ETF联接发起式A / 人民币 | 基金中基金 | 中证红利低波动指数收益率95%+税后活期5%；易方达中证红利低波动ETF | UNKNOWN |
| 021707 | Sheet1!B11569:D11569 | 富国中证红利低波动ETF发起式联接A / 人民币 | 基金中基金 | 中证红利低波动指数收益率95%+税后活期5%；具名富国低波ETF | UNKNOWN |
| 019172 | Sheet1!B10359:D10359 | 摩根纳斯达克100指数(QDII)人民币A / 人民币 | 股票型 | NASDAQ100经汇率调整收益率95%+税后活期5%；unique target UNKNOWN | UNKNOWN |
| 017641 | Sheet1!B9926:D9926 | 摩根标普500指数(QDII)人民币A / 人民币 | 股票型 | S&P500经汇率调整收益率95%+税后活期5%；unique target UNKNOWN | UNKNOWN |

六只×12字段有原 hash/page/HTML/JSON locator、文档版本、真实 request target/fetched UTC 及缺项；
五只的交易币种/基准/法定类型可按 dated fact 补证，三只具名目标ETF；目标代码本轮未全核。
开放式/A类/CNY不自动证明大陆场外资格或当前可申赎；六只当前OTC资格均 UNKNOWN。
南方 legacy XLS NAV/date/unit 仍 UNPARSED，未安装 parser/dependencies，也未扩展 N 家scraper。
EID的新 share/currency/benchmark/fundtype/targetETF/OTC字段均 UNAVAILABLE_GUARD_BLOCKED。
六代码字段整理不代替完整 S&P500/Nasdaq100大陆场外池的 eligible/excluded、share去重及漏收核对。

## SOURCE-03 独立字段 map

五份已有原件提供 stated benchmark，不等于实时/历史 T2参考值通过。
黄金基准组件是 SGE Au99.99 closing-price return；富国原件明示H30269，
不移植给易方达低波，也不凭名称改写930955。摩根两只为经汇率调整的指数收益率，
原件尚未证明具体 PR/TR/NTR序列或 provider code。unit NAV、cumulative NAV、benchmark return、
target ETF 分属不同事实，不互相替代。CNY交易币种不证明底层资产/风险无FX；
实际 conditional FX适用性仍 UNKNOWN，不能设rate1或NOT_APPLICABLE。
T2无法可靠取得时继续允许 NE；不新增T2-success Gate，不登记空 unavailable adapter 假完成。
来源单位/币种/日历/许可和多个正常周期仍需各自验证。

## 封口证据与下一步

最终仅引用 WU-014 ignored `.venv/source02-central-disclosure-20261013/`：
`field-coverage-v2.json` SHA
`40c6b92c6ebba98220eda046cc87b6a44aabcc2fc50474bb16819686d2dacb9f`；
`ASSESSMENT-v2.md` SHA
`8473330d2d36d23b5fee351ef9689a403a8ba5eb90b7dc8a039d6ce835cf4989`。
own Python3.13.16 fresh offline验证 exit0，82个保全文件SHA未变，6×12字段与6条SOURCE-03 map绑定。
两个 metadata/schema helper失败原日志和首报告保留；v2第三修复验证成功，无第三次失败/第四修复。
旧SOURCE01矩阵 JSON `0f02b4bda06a5164d9e91b35b16d701333a8ba60481dd12beb2e4708e7744512`
与MD `6b6f55a501097b1984ff2f567f795e3b771a1b6af07125b5639cbe9f9ae1908d` 未改。
所有中央新请求/body/失败、旧CSRC302拒与目录原件独立保留；offline exit0不能当source准入PASS。

EID恢复后优先在取得的官方页面/JS中发现公开集中 metadata/document endpoint，
逐完整literal GET审核，不猜API或用登录/验证码/金融账户补缺。
只有集中实际无法补的字段才按具体缺口使用已审核官方资料，保留每字段provider/role/date/hash/revision。
当前 SOURCE-01/02/03仍 NOT_VALIDATED；不注册source、创建obs/业务DB/pins/window或实施adapter。
许可、全量两池、versioned calendar与真实周期缺口不因ChinaBond或EID访问失败变成其他WU的新依赖。
