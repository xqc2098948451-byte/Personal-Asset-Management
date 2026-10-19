# SOURCE02 current-use independent review — 2026-10-18

修正候选的 `ARTIFACT_CORRECTNESS_REVIEW = PASS`，`MATERIAL_FINDINGS = 0`。该结论仅说明当前证据、合同、角色范围和阻断报告准确。`CURRENT_SOURCE_USE_ADMITTED_FOR_V1 = NOT_PASS`，`SOURCE02_EXACT_CURRENT_SCOPE = NOT_PASS`，`SOURCE_REVIEW = FAIL`；不授予 WU-014 runtime 准入。

候选提交：`3aa6df6b6895156e62f25ea9423478d586f3b82c`；base：`feba59c7b3eb467db8b73e1f36db9e005baff22e`。Candidate manifest SHA256：`3eb5d36d28f039882b4ec59107824f3ca0e60cc2884cfec598efa689d57df082`，191 文件自排除 manifest；192 个变更路径中仅 manifest 本身未列入。独立离线复核未联网、未改候选。

## 审查轮次

| 轮次 | 候选 | Artifact verdict | Material | 结论 |
| --- | --- | --- | --- | --- |
| 0 | `56c858a6c3ac8563918b597aa8f34b8283eb5754` | FAIL | 1 | 国泰 Owner-only 直销资格被其他角色的 locator 与 host 成功路径错误提升为 ADMITTED。 |
| 1 | `4081f27f4a36d52b61888409fb469e88dfb1c233` | FAIL | 1 | 原问题已修正；身份角色父160213仍错误继承host份额017028/017030/160213。 |
| 2 | `3aa6df6b6895156e62f25ea9423478d586f3b82c` | PASS | 0 | 两项均已修正：国泰直销资格保持PARTIAL/NOT_ADMITTED_CAPABILITY，身份范围严格160213/160213。 |

逐角色 required scope 与 automated recipe scope 分别从已接受证据导出；parent-only 证据只展开同父的已接受份额。每个 autoYES 角色均要求本角色 recipe 完整覆盖；reference 角色仅绑定同源具体业务字段。89 个角色记录及6条跨host替代边经独立范围核对，未以 Owner 分组替代精确角色准入。

## 仍未闭合的准入

90 个程序派生host包含28个current-role及62个archival-only。当前15个host全部角色准入、13个未全部准入；其中4个host有已验证逐角色替代，实际仍有8组、32个uncovered role rows。精确父/份额、请求URL、错误、raw/hash/时点和角色合同见候选JSON的各 `BLOCKERS` 行。

| Blocking source | Blocking role / reason | Owner action |
| --- | --- | --- |
| e.gtfund.com | MANAGER_OWN_DIRECT_ELIGIBILITY / NOT_ADMITTED_CAPABILITY | 无需业务重裁或风险豁免；待正常官方路径恢复或对应自动recipe验证。 |
| eid.csrc.gov.cn | CURRENT_PURCHASE_LIMIT, CURRENT_PURCHASE_STATUS, EXACT_SHARE_IDENTITY_CLASS_CURRENCY, LEGAL_TARGET_INDEX_ETF_FEEDER_RELATION, MANAGER_OWN_DIRECT_ELIGIBILITY / NOT_ADMITTED_ACCESS | 无需业务重裁或风险豁免；待正常官方路径恢复或对应自动recipe验证。 |
| huatai-pb.com; www.huatai-pb.com | CURRENT_PURCHASE_LIMIT, CURRENT_PURCHASE_STATUS, MANAGER_DIRECT_STATUS_LIMIT_REFERENCE, MANAGER_OWN_DIRECT_ELIGIBILITY / NOT_ADMITTED_ACCESS | 无需业务重裁或风险豁免；待正常官方路径恢复或对应自动recipe验证。 |
| www.99fund.com | CURRENT_PURCHASE_LIMIT, CURRENT_PURCHASE_STATUS, EXACT_SHARE_IDENTITY_CLASS_CURRENCY, LEGAL_TARGET_INDEX_ETF_FEEDER_RELATION, MANAGER_DIRECT_STATUS_LIMIT_REFERENCE, MANAGER_OWN_DIRECT_ELIGIBILITY / UNRESOLVED_TERMS | 需要权威官方条款澄清或另行准入的官方替代。 |
| www.byfunds.com | CURRENT_PURCHASE_LIMIT, CURRENT_PURCHASE_STATUS, MANAGER_DIRECT_STATUS_LIMIT_REFERENCE, MANAGER_OWN_DIRECT_ELIGIBILITY / NOT_ADMITTED_ACCESS | 无需业务重裁或风险豁免；待正常官方路径恢复或对应自动recipe验证。 |
| www.cifm.com | CURRENT_PURCHASE_LIMIT, CURRENT_PURCHASE_STATUS, MANAGER_DIRECT_STATUS_LIMIT_REFERENCE, MANAGER_OWN_DIRECT_ELIGIBILITY / UNRESOLVED_TERMS | 需要权威官方条款澄清或另行准入的官方替代。 |
| www.dcfund.com.cn | CURRENT_PURCHASE_LIMIT, CURRENT_PURCHASE_STATUS, MANAGER_DIRECT_STATUS_LIMIT_REFERENCE / UNRESOLVED_TERMS | 需要权威官方条款澄清或另行准入的官方替代。 |
| www.wjasset.com | CURRENT_PURCHASE_LIMIT, CURRENT_PURCHASE_STATUS, MANAGER_DIRECT_STATUS_LIMIT_REFERENCE, MANAGER_OWN_DIRECT_ELIGIBILITY / UNRESOLVED_TERMS | 需要权威官方条款澄清或另行准入的官方替代。 |

每组均未证明覆盖其全部缺口的当前已准入官方替代；候选URL并非永久不可用结论。国泰缺口精确为 `MANAGER_OWN_DIRECT_ELIGIBILITY` 的017028/017030/160213，Owner截图仍为业务provenance，不能独自证明自动刷新。

## 四家当前条款裁决

摩根（CU0044、CU0079）、大成（CU0080）、万家（CU0082）、汇添富（CU0097）均保留 `UNRESOLVED_CURRENT_TERMS`。已读取保存的当前全文：条款列举复制及储存于检索系统，而本限定私有raw验证/provenance保留实际包含这些动作；“商业/公共用途”修饰范围未被当前证据消解。因此本精确动作仍未决。此结论不来自缺少explicit licence，不认定一般私人使用禁令，也未将无明确禁止包装为明示许可；Owner风险接受不得覆盖明确适用的禁止。独立JSON保存每家exact clause、官方URL、raw/hash与2026-10-18检查时点。

BCR-003/MD-09/IPCR-010/WU-014的有界当前用途含义适用：不要求永久来源、无限未来可用或explicit licence。当前未解决的条款动作、访问和能力缺口仍须闭合。未来明确禁止须停止受影响source/use，保留last-valid与真实日期及必要证据保护。

## 验证与边界

191/191 manifest 文件bytes/hash、107条新请求/浏览器记录的raw绑定、616/616 reuse raw hash均一致；6个accepted输入未改变。业务23父/79份额、29/48/2/0及NAV23CNY/6USD/0gap守恒，protected/runtime tree与base差异为空，`git diff --check`通过。作者离线verifier以拦截最终写入并比较现有bytes的只读方式重跑，1283 assertions / 0 failed；它只验证artifact integrity。

正常浏览器已保留广发/天弘/万家路径观察；宝盈、华泰柏瑞和EID仍记录实际失败。6次仅是浏览器顶层导航，子请求总量、状态及retry/redirect未知。摩根CU0044/CU0045两次低于当时已发现30秒规则的历史偏差继续保留；后续collector修正不使早期请求合规，也不构成production transport准入。

normalized/source-independent、可替换及fail-safe/last-valid/history/pins合同准确，属于合同层审查。未实现或测试runtime，未运行fresh code review/full backend，未继承旧backend结果，未启动WU016/WU020/scheduler/refresh job/cleanup；未push/merge。只在SOURCE02精确准入与Fresh Source Review均通过后才能继续正式WU-014 runtime。
