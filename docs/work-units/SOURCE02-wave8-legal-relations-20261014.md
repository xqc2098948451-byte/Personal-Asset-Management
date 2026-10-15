# SOURCE-02 Wave8 法律关系补充证据

本包在 `68715a9383d6befeed34ab0f3a966dafad88067e`、分支 `source02-wave8-exact-20261014` 上只新增本 MD 与[机器包](SOURCE02-wave8-legal-relations-20261014.json)。作者根据一份完整官方 PDF 闭合既有 `017028→159612` 法律目标关系，13 条既有关系候选的作者计数从 **10/13 增至 11/13**；fresh exact-SHA 独立事实审查待根代理安排。**SOURCE-02 仍 NOT_PASS，WU-014/016 未实施。**

82 份额分类保持：22 `OFFICIAL_CURRENT_POSITIVE`、0 `NO_CURRENT_RESTRICTION_PUBLISHED`、22 临时排除、18 不适格、20 未决；五个独立 missing vector `007721/018043/513110/019524/019736` 保持。逐产品管理人仍 **39/40**，`159501` 仍 UNKNOWN。本包没有新增已分类份额，个人自身直销及当前可申购均未由本报告证明。

固定范围仍是中国证监会《公募基金产品索引（截至2026-06-30）》原件 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`。307 个发现候选与40个明确名称主码没有被提升为完整 target universe；完整目标基金数、完整所需份额数、两指数完整池成员继续 UNKNOWN。不重开快照后的开放世界。

## 完整官方原件与实际事实

原件为[国泰官方2025年中期报告](https://st.gtfund.com/report_root/2025/08/%E5%9B%BD%E6%B3%B0%E6%A0%87%E6%99%AE500%E4%BA%A4%E6%98%93%E5%9E%8B%E5%BC%80%E6%94%BE%E5%BC%8F%E6%8C%87%E6%95%B0%E8%AF%81%E5%88%B8%E6%8A%95%E8%B5%84%E5%9F%BA%E9%87%91%E5%8F%91%E8%B5%B7%E5%BC%8F%E8%81%94%E6%8E%A5%E5%9F%BA%E9%87%91%EF%BC%88QDII%EF%BC%892025%E5%B9%B4%E4%B8%AD%E6%9C%9F%E6%8A%A5%E5%91%8A.pdf)，完整 SHA256 **`58aa6392ac16baa9225ddcaf0cef5b5da7d60188afd37095020965a73f6674d0`**，1,345,869 bytes、48页，HTTP200、`application/pdf`、identity，捕获时间 `2026-10-14T17:36:32.091450+00:00`。原件仅存于外部私有目录 `D:/Asset Manage/continuation-evidence/source02-wave8-legal-capture-20261014-v3/raw/<上述SHA>.pdf`；未进入 BodyStore、数据库或正式来源角色。

第1页明确报告日2025-06-30、报告送出日2025-08-30；第2页1.1明确报告期2025-01-01至2025-06-30。因此以下为该报告的法律定义与历史份额向量证据，不能当作2026-10-14申购状态。

| 事实 | 精确定位及证明范围 |
| --- | --- |
| 017028 法定产品与管理人 | 物理/印刷第5页2.1表，离线提取 L5–16：国泰标普500交易型开放式指数证券投资基金发起式联接基金（QDII），基金主代码/交易代码017028，国泰基金管理有限公司。 |
| 明确目标159612 | 同页2.1.1“目标基金基本情况”，L24–32：国泰标普500交易型开放式指数证券投资基金（QDII），基金主代码159612、交易型开放式、深圳证券交易所、基金管理人名称国泰基金管理有限公司。属于该017028报告的明确目标表，不从名称、同公司或相邻份额推断。 |
| 联接与基准 | 第5页2.2 L33–39明确主要投资目标ETF；第6页2.2延续 L3–12明确ETF联接基金及“标普500指数收益率（经估值汇率调整）×95%+银行活期存款利率（税后）×5%”；2.2.1 L13–25明确目标基金基准为“标普500指数收益率（经估值汇率调整）”、股票型/指数型及完全复制策略。 |
| 2025-06-30报告向量 | 第5页2.1下属分级表 L17–23明确两列：017028 A人民币、017030 C人民币。页面渲染已核对名称列与代码列的对应。只记录这两列的历史法律向量，不推其他币种/份额不存在，也不宣称当前完整所需向量或新增82行成员。 |

机器包保存9段精确页片段、页文本 SHA256、派生 UTF-8 offset/length/fragment hash及完整提取文本的外部定位。片段 hash 的基准明确是 **pypdf派生页文本，非原PDF字节片段**；完整原件 hash 与页/表上下文是来源身份依据。Poppler对Symbol/ArialUnicode给出缺失display-font提示，第5–6页PNG已人工视觉核对，中文表格、代码、基准及列映射可读。完整原件最终以锁定句柄重新验证 SHA/size/identity/nlink/mtime，既有同hash原件没有替换或修复。

## 有界执行及保留的失败

执行链全部留存于外部包，机器包逐一绑定路径、hash与时间：

1. v1 独立安全审查 FAIL1/P1（收据 `5c77c4aeb50925e50a02ac9763b40d5759e6ea86a1414c25fbc34d4277ddf64e`），未 live。旧文件与失败收据保留。
2. v2 独立安全 PASS0、根代理安装精确 gate 后，两次 API 都在本地 ACL 检查失败。Python Windows `mkdir(mode=0700)` 生成的账本 DACL 含Owner Rights/SYSTEM/Administrators三条ACE，不满足sole-current-SID合同；空账本、无spent、DNS/TCP/HTTP均0。失败 metadata 收据 `742ec4ddd3d6648d5798cfcc086b2bc3d49fc90656f3e3b45ed90a49b87ff3b6` 明示结果由实际stdout重建，个别完整record/时间未在失败runner中保全。未在旧目录修ACL、refund或复制spent。
3. 全新v3以最终owner-only protected DACL原子创建根目录和两个固定运行子目录，真实默认 `_production_prepare()` 无owner/prepare注入的创建后与写入后核验通过。126离线测试PASS；fresh独立安全PASS0收据 `8a7cf0d043489182ec255e67288521a80bbc1982ea0da6c7a6b315ea3d583a9d`，根代理精确gate `f30b3ce57e3c7272ce4be381515ba02074bd3ca5f1ae7fdc9749eba7aa749b83` 核验后才执行原两个ID。

| 固定ID | 实际结果 | 网络与保全 |
| --- | --- | --- |
| source02-016532-legal-target | 嘉实原始固定URL返回HTTP403，`HTTP_BLOCK` | DNS1、TCP1、HTTP响应1；无完整body、raw locator或完整原件hash。没有新法律关系/159501管理人事实，403不能作absence。 |
| source02-017028-legal-target | 国泰原始固定URL返回HTTP200，完整PDF保全 | DNS1、TCP1、HTTP响应1；上述完整原件1份。法律关系闭合不证明个人管理人自身直销或当前可申购。 |

合计两次API、两个DNS机会、两个TCP尝试、两个HTTP请求/响应、一个完整PDF、0重试/redirect/第三URL/新search。执行收据 `two-original-opportunity-execution-receipt.json` SHA256 `239a93f15838286691fc682a4aff3d1fafd67da1f6996b67396313fdda533db6` 保留每项原始metadata与开始/结束时间。两个spent/DNS-spent及host状态保留，机会不再使用。执行前、执行后及原件核验时真实ACL通过；v3代码/scope/helper/bootstrap/seal/gate与已审hash一致。

本次独立合同为匿名、固定官方披露PDF literal GET，原百分号request-target字节没有decode或重新编码；所有DNS答案公网、数字sockaddr单连接、实际peer及TLS/SNI验证、无环境代理/auth/cookie/CA覆盖、无redirect/retry/fallback，DNS5/connect5/read10/write10/upstream wall30。16MiB仅为该新固定PDF合同；production SourceSpec/PublicHTTP百分号guard、既有批次2MiB metadata不改。来源使用条款与recurring-use仍 `NOT_ADMITTED_NOT_IMPLEMENTED`。

## 剩余与变更边界

关系剩余 `016532→候选159501`、`019524→候选513110`；前者本次403无新事实，后者不在两个固定机会内。159501管理人仍UNKNOWN。017028仍缺精确大陆个人管理人自身直销资格，以及充分的当前官方限制/状态检查；未决分类不变。其他19个未决份额及五missing的既有证据/gap全部继承，没有发起新search或网络刷新，没有absence rule。

旧 `68715a` 的MD/JSON/CSV、v1/v2/v3工具和seals、独立收据、gate、失败现场及raw全部保留。55冻结正文、Product/Frontend V3、Architecture V11、Plan V8、归档`.gpt-codex`、accepted manifest/history与backend runtime tree `ccccfc77c8c7a7dc78e59707830e12bdd15d677d`不改；不调用framework runtime，不访问SOURCE05私有候选、helper、机会或BodyStore。Docs-only不跑full backend，不把既有1946 PASS当作本轮fresh回归。普通supplement commit后等待新精确SHA独立事实审查；不push/merge，不Source PASS，不实现WU。Scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/Gate9 UNCLAIMED。
