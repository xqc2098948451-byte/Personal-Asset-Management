# SOURCE-05 wave6：农行官方辅助证据与适用边界

Authoring base: `9556d92453e330ed4cf5832e73fbf70f4bd8b587`。本文件仅记录有界官方网页发现与实际读取结果，不是 SOURCE-05 PASS、接口合同、完整原件保全或生产准入。调查日期为2026-10-14；来源时间字段不以抓取日期替换。

本组只查询农行公开产品/规则说明，未发出 ChinaBond quote/detail 请求，未读取或导出私有报价标量，未改变 schema/K02/BodyStore/运行代码。此前封闭的本地农行 DNS/TLS 路径未重新尝试。Web 工具访问和本地受控运输结果分开记录；其内部 HTTP 请求次数、peer、TLS、代理和重试无法由本次调用观察，不称为已通过生产 transport。

| 官方来源 | 本次实际结果 | 支持的有限事实 | 尚不能支持的事实 |
| --- | --- | --- | --- |
| [2026-02-02业务规则更新公告](https://www.abchina.com/cn/PersonalServices/SvcBulletin/202602/t20260202_2550366.htm) | 官方域限定检索返回公告正文；未保全完整 HTML 原件 | 2026-1规则变更自2026-02-05生效，公告直接列出规则附件 | 不证明某个 ChinaBond JSON 字段的单位、币种、日期或更新时间 |
| [2026-1规则 PDF](https://www.abchina.com/cn/PersonalServices/SvcBulletin/202602/W020260202599391741745.pdf) | 首次 Web open 返回17页/609行的文档元数据；后续一次批量精确 find/open 返回 timeout，未取得可复核完整内容，停止该路径 | 精确附件定位可用于后续经准入的原件获取；不能称本轮完整读取成功 | 不宣称已闭合价格分母/币种；元数据不代替正文/hash |
| [2025年底及2026年休市公告](https://www.abchina.com.cn/cn/PersonalServices/SvcBulletin/202512/t20251225_2525089.htm) | 官方域检索返回休市/调休安排及2025-12-25落款；未保全完整 HTML 原件 | 银行业务存在独立的2026年休市安排及周末调休开市日，不能简单按周末判断 | 不证明 dbiw 在休市日返回空数组、旧报价或其他状态，也不构成 accepted source calendar |
| [农行220013X1公开产品页](https://ewealth.abchina.com/bond/220013X1.htm) | Web open 成功，文本 lines41–47、64–73；未取得原始 HTML 字节/hash | 精确券码、人民币币种/面值标签、独立报价日期、两侧价格展示和参考性声明可见；报价日期为2026-10-13 | 该网页币种/面值不能移植给 ChinaBond `buyDirtyPrice`/`sellDirtyPrice`；页面一侧显示零不证明无报价或暂停，也不证明同一来源数据绑定 |

证据等级：`OFFICIAL_WEB_REFERENCE_TEXT_ONLY / NO_LOCAL_RAW / NOT_ADMITTED`。本地新 Markdown 的 Git blob/hash仅绑定本记录，不绑定官方 HTML/PDF 原始字节。检索摘要中出现的第三方结果不作为证据。

农行规则、日历和产品页属于银行业务说明或其他公开展示来源；需要另有正式证据将其与固定 ChinaBond `getCashAndNewIssueBondQuotation`、`traderCode=0002`、精确字段/版本对应，才能关闭相应 SOURCE-05 requirement。暂不作这种推断。本轮未新增合格正常发布周期、空 cash 列表或非交易日 endpoint 观察。

SOURCE-05 保持 `NOT_PASS`。价格分母/per100、接口报价币种、每行业务日期/request-date binding、时间事件/时区、no-quote/单侧/暂停/旧报价、真实正常周期及休市响应行为，仍须按独立业务矩阵逐项核验。`curTimeStr` 保持 `TIME_ONLY_UNZONED`。严格 schema 与 BodyStore 仍未准入。
