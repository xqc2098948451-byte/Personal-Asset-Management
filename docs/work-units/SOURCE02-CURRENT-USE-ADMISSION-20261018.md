# SOURCE02 current-use admission — 2026-10-18

RESULT = WU014_BLOCKED_BY_SOURCE02_CURRENT_USE_ADMISSION。本次为WU-014的source admission，不新增正式WU。Fresh independent review尚待精确候选复核；本记录不授予production runtime。

程序从accepted freeze/evidence提取90个host，其中28个current-role候选、62个仅历史fixed-universe出处。原23父/79份额、29/48/2/0和NAV23CNY/6USD/0gap按已接受artifact验证，未重新分类。历史来源不被伪装成新的自动采集准入，也不要求其每个旧locator现存。

当前用途：Owner个人私有、非商业、不转售、不公开分发source feed、不提供公开API、仅所需当前目标份额、可配置低频、保留provenance并可停止/替换。没有explicit licence不是自动FAIL，未发现明确禁止不是explicit permission；明确禁止不可用Owner风险接受覆盖。

当前正常浏览器证明广发/天弘的公开产品/字段locator可以匿名渲染，HTTP客户端405/WAF不被自动当全source失败。宝盈/华泰柏瑞的正常浏览器仍失败；EID正常TLS和浏览器均失败。未改变TLS、DNS、证书信任、路由、认证或账户状态。浏览器不暴露HTTP状态/全部子请求数，记录不伪装为原HTTP raw或2xx。

所有required role的精确source/path/terms/capability结果见CSV与assessment-records JSON。Owner名称去重仅用于展示，不能自动证明跨host许可适用或逐role覆盖；SOURCE02整体PASS仍需要每个required role的具体可用官方路径及独立review。

网络：101个显式HTTP尝试、6次浏览器顶层导航（子请求总数未知），复用616个hash验证receipt。robots404单独记ROBOTS_NOT_AVAILABLE。保留2条初始摩根30秒规则间隔偏差，已修正collector，后续遵更严格delay；不能宣称本轮全部历史请求限速合规。没有生产transport准入或后台job。

| Blocking source | Uncovered role / reason | Exact evidence | Owner action / official alternative |
| --- | --- | --- | --- |
| e.gtfund.com | MANAGER_OWN_DIRECT_ELIGIBILITY / NOT_ADMITTED_CAPABILITY | CU0083：销售机构仍为空容器及ds/etrade模板；GT-017028/017030/160213-OWNER-DIRECT无自动locator，其他角色不能替代。 | 无需业务重裁或风险豁免；待正常官方路径恢复/逐角色自动recipe验证。当前未证明完整admitted替代。 |
| eid.csrc.gov.cn | CURRENT_PURCHASE_LIMIT; CURRENT_PURCHASE_STATUS; EXACT_SHARE_IDENTITY_CLASS_CURRENCY; LEGAL_TARGET_INDEX_ETF_FEEDER_RELATION; MANAGER_OWN_DIRECT_ELIGIBILITY / NOT_ADMITTED_ACCESS | CU0016: [SSL: TLSV1_ALERT_INTERNAL_ERROR] tlsv1 alert internal error (_ssl.c:1032) | 无需业务重裁或风险豁免；待正常官方路径恢复/逐角色自动recipe验证。当前未证明完整admitted替代。 |
| huatai-pb.com; www.huatai-pb.com | CURRENT_PURCHASE_LIMIT; CURRENT_PURCHASE_STATUS; MANAGER_DIRECT_STATUS_LIMIT_REFERENCE; MANAGER_OWN_DIRECT_ELIGIBILITY / NOT_ADMITTED_ACCESS; NOT_ADMITTED_ACCESS | CU0021: Server disconnected without sending a response.; CU0066: Server disconnected without sending a response.; CU0090: Server disconnected without sending a response.; CU0091: Server disconnected without sending a response. | 无需业务重裁或风险豁免；待正常官方路径恢复/逐角色自动recipe验证。当前未证明完整admitted替代。 |
| www.99fund.com | CURRENT_PURCHASE_LIMIT; CURRENT_PURCHASE_STATUS; EXACT_SHARE_IDENTITY_CLASS_CURRENCY; LEGAL_TARGET_INDEX_ETF_FEEDER_RELATION; MANAGER_DIRECT_STATUS_LIMIT_REFERENCE; MANAGER_OWN_DIRECT_ELIGIBILITY / UNRESOLVED_TERMS | CU0097: 未经汇添富基金管理股份有限公司事前书面同意，不可对此等材料的任何部分有下列违约和/或侵权行为，该行为包括但不限于修改、翻版、储存于检索系统、传送、复制、分发或以任何其它方式作商业或公共用途。 | 需要：以权威官方澄清或另行准入的官方路径解决私有raw复制/检索存储条款适用。当前未证明完整admitted替代。 |
| www.byfunds.com | CURRENT_PURCHASE_LIMIT; CURRENT_PURCHASE_STATUS; MANAGER_DIRECT_STATUS_LIMIT_REFERENCE; MANAGER_OWN_DIRECT_ELIGIBILITY / NOT_ADMITTED_ACCESS | CU0035: [SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1032); CU0084: [SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1032); CU0085: [SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1032) | 无需业务重裁或风险豁免；待正常官方路径恢复/逐角色自动recipe验证。当前未证明完整admitted替代。 |
| www.cifm.com | CURRENT_PURCHASE_LIMIT; CURRENT_PURCHASE_STATUS; MANAGER_DIRECT_STATUS_LIMIT_REFERENCE; MANAGER_OWN_DIRECT_ELIGIBILITY / UNRESOLVED_TERMS | CU0044: 未经本公司事前以书面同意，不可将此等材料的任何部分修改、翻版、储存于检索系统、传送、复制、分发或以任何其它方式作商业或公共用途。; CU0079: 未经本公司事先书面同意，任何前述资料的任何部分均不得修改、储存于检索系统、传送、复制、分发或以任何其它方式用作商业或公开用途。 | 需要：以权威官方澄清或另行准入的官方路径解决私有raw复制/检索存储条款适用。当前未证明完整admitted替代。 |
| www.dcfund.com.cn | CURRENT_PURCHASE_LIMIT; CURRENT_PURCHASE_STATUS; MANAGER_DIRECT_STATUS_LIMIT_REFERENCE / UNRESOLVED_TERMS | CU0080: 未经大成基金管理有限公司事前以书面同意，不可将此等材料的任何部分修改、翻版、储存于检索系统、传送、复制、分发或以任何其它方式作商业或公共用途。 | 需要：以权威官方澄清或另行准入的官方路径解决私有raw复制/检索存储条款适用。当前未证明完整admitted替代。 |
| www.wjasset.com | CURRENT_PURCHASE_LIMIT; CURRENT_PURCHASE_STATUS; MANAGER_DIRECT_STATUS_LIMIT_REFERENCE; MANAGER_OWN_DIRECT_ELIGIBILITY / UNRESOLVED_TERMS | CU0082: 未经万家基金管理有限公司事前书面同意，不可对此等材料的任何部分有下列违约和/或侵权行为，该行为包括但不限于修改、翻版、储存于检索系统、传送、复制、分发或以任何其它方式作商业或公共用途。; CU0082: 未经万家基金管理有限公司事前书面同意，不可对此等材料的任何部分有下列违约和/或侵权行为，该行为包括但不限于修改、翻版、储存于检索系统、传送、复制、分发或以任何其它方式作商业或公共用途。 | 需要：以权威官方澄清或另行准入的官方路径解决私有raw复制/检索存储条款适用。当前未证明完整admitted替代。 |

本次只形成admission-level normalized adapter、10类变化检测、refresh-policy兼容与fail-safe合同。失败不替换last accepted complete、不改历史/日期、不把UNKNOWN变AVAILABLE或source failure变INELIGIBLE、不释放validation/pins，未来明示禁止停受影响用途、保留旧snapshot。未实现model/migration/import/runtime、未运行code review/full backend、未启动WU016/020/scheduler/cleanup。

本任务没有新增正式Work Unit。SOURCE02准入按照BCR-003的CURRENT_SOURCE_USE_ADMITTED_FOR_V1有界当前用途定义执行：不要求永久API或explicit licence，但要求当前安全路径、无明确禁止、可验证provenance、可替换adapter、低频自动刷新能力及fail-safe snapshot。只有该门禁经Fresh Review通过后才继续正式WU-014 runtime实现。
