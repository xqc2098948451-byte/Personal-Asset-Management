# SOURCE02 current-use admission — 2026-10-18

RESULT = WU014_BLOCKED_BY_SOURCE02_CURRENT_USE_ADMISSION。本次为WU-014的source admission，不新增正式WU。Fresh independent review尚待精确候选复核；本记录不授予production runtime。

程序从accepted freeze/evidence提取90个host，其中28个current-role候选、62个仅历史fixed-universe出处。原23父/79份额、29/48/2/0和NAV23CNY/6USD/0gap按已接受artifact验证，未重新分类。历史来源不被伪装成新的自动采集准入，也不要求其每个旧locator现存。

当前用途：Owner个人私有、非商业、不转售、不公开分发source feed、不提供公开API、仅所需当前目标份额、可配置低频、保留provenance并可停止/替换。没有explicit licence不是自动FAIL，未发现明确禁止不是explicit permission；明确禁止不可用Owner风险接受覆盖。

当前正常浏览器证明广发/天弘的公开产品/字段locator可以匿名渲染，HTTP客户端405/WAF不被自动当全source失败。宝盈/华泰柏瑞的正常浏览器仍失败；EID正常TLS和浏览器均失败。未改变TLS、DNS、证书信任、路由、认证或账户状态。浏览器不暴露HTTP状态/全部子请求数，记录不伪装为原HTTP raw或2xx。

所有required role的精确source/path/terms/capability结果见CSV与assessment-records JSON。Owner名称去重仅用于展示，不能自动证明跨host许可适用或逐role覆盖；SOURCE02整体PASS仍需要每个required role的具体可用官方路径及独立review。

网络：101个显式HTTP尝试、6次浏览器顶层导航（子请求总数未知），复用616个hash验证receipt。robots404单独记ROBOTS_NOT_AVAILABLE。保留2条初始摩根30秒规则间隔偏差，已修正collector，后续遵更严格delay；不能宣称本轮全部历史请求限速合规。没有生产transport准入或后台job。

| Blocking source | Role / reason | Exact evidence / alternative |
| --- | --- | --- |
| eid.csrc.gov.cn | NOT_ADMITTED_ACCESS | 同名JSON BLOCKERS精确请求/URL/错误、当前条款原文/hash/时点；正常官方替代候选已列，未证明完整admitted role替代。 |
| huatai-pb.com; www.huatai-pb.com | NOT_ADMITTED_ACCESS; NOT_ADMITTED_ACCESS | 同名JSON BLOCKERS精确请求/URL/错误、当前条款原文/hash/时点；正常官方替代候选已列，未证明完整admitted role替代。 |
| www.99fund.com | UNRESOLVED_TERMS | 同名JSON BLOCKERS精确请求/URL/错误、当前条款原文/hash/时点；正常官方替代候选已列，未证明完整admitted role替代。 |
| www.byfunds.com | NOT_ADMITTED_ACCESS | 同名JSON BLOCKERS精确请求/URL/错误、当前条款原文/hash/时点；正常官方替代候选已列，未证明完整admitted role替代。 |
| www.cifm.com | UNRESOLVED_TERMS | 同名JSON BLOCKERS精确请求/URL/错误、当前条款原文/hash/时点；正常官方替代候选已列，未证明完整admitted role替代。 |
| www.dcfund.com.cn | UNRESOLVED_TERMS | 同名JSON BLOCKERS精确请求/URL/错误、当前条款原文/hash/时点；正常官方替代候选已列，未证明完整admitted role替代。 |
| www.wjasset.com | UNRESOLVED_TERMS | 同名JSON BLOCKERS精确请求/URL/错误、当前条款原文/hash/时点；正常官方替代候选已列，未证明完整admitted role替代。 |

本次只形成admission-level normalized adapter、10类变化检测、refresh-policy兼容与fail-safe合同。失败不替换last accepted complete、不改历史/日期、不把UNKNOWN变AVAILABLE或source failure变INELIGIBLE、不释放validation/pins，未来明示禁止停受影响用途、保留旧snapshot。未实现model/migration/import/runtime、未运行code review/full backend、未启动WU016/020/scheduler/cleanup。

本任务没有新增正式Work Unit。SOURCE02准入按照BCR-003的CURRENT_SOURCE_USE_ADMITTED_FOR_V1有界当前用途定义执行：不要求永久API或explicit licence，但要求当前安全路径、无明确禁止、可验证provenance、可替换adapter、低频自动刷新能力及fail-safe snapshot。只有该门禁经Fresh Review通过后才继续正式WU-014 runtime实现。
