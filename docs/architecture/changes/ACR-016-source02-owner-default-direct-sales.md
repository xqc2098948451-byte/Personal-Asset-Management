# ACR-016 — SOURCE02 direct-sales 官方与Owner政策分层

Type: `ARCHITECTURE CHANGE / DOCS ONLY`。Candidate `ARCHITECTURE_BASELINE_V17 / NOT PUBLISHED`；prior local published V16。起点 `2604d623a891ff062008b7572c6c2a6f05c8cca3`。Owner 2026-10-19完整指令SHA256 `4f2163dc868485cef87e081a334e1cec2cdecd9ece5c0edfa80a9daaf2e19d22`。对齐 [BCR-005](../../changes/BCR-005-source02-owner-default-direct-sales.md)/ProductV6及[IPCR-013](../../implementation/changes/IPCR-013-source02-owner-default-direct-sales.md)/PlanV14；FrontendV3不变。三类fresh独立review及publication前未生效。

## 精确覆盖与新合同

只覆盖ACR015/MD02/MD09中DIRECT_SALES_ELIGIBILITY必须official、711全EID及本轮source后STOP的要求。其他八组632格OFFICIAL_SOURCE_REQUIRED，direct-sales为SOURCE_PREFERRED/OWNER_DEFAULT_ALLOWED；九业务字段仍711。起点accepted EID coverage为690（含58 direct-sales），本轮仅BCR005列出的21个exact code允许policy_id=OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1 / version V1 / effective2026-10-19的YES默认；政策不扩展至其他份额/字段。PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID / MANAGER_PRODUCTION_DEPENDENCY=NO不变，不恢复manager adapter，也不再搜manager/第三方。

direct-sales决策优先级为explicit current official negative > explicit current official positive > Owner default；只有scope/date/字段语义匹配的当前证据可覆盖。NO_CURRENT_RESTRICTION_PUBLISHED等既有availability basis独立保留；policy default只改变该字段依据，不重分类29/48/2/0，不把暂停售卖误解为直销渠道反证，INELIGIBLE不变。

规范化输入须区分official EID provenance与Owner policy provenance。Owner格保存YES、OWNER_POLICY_DEFAULT、policy id/version/effective date、owner_policy_provenance=true、official_source_claim=false、source_id=null/NOT_APPLICABLE、source=NOT_APPLICABLE_OWNER_POLICY_DEFAULT；不得有伪造official URL/document/raw-body locator。58个official direct-sales格原证据保留。EID fundId+exact share身份另存，canonical排除rnd；policy格不能借身份URL宣称该字段被EID支持。领域只消费normalized contracts，不依赖EID HTML/URL/selector/XHR结构。

source closure以79/79 exact mapping、632/632 official-required、direct-sales79/79（58official+21Owner）、business711/711（690EID+21Owner）、23parents/79shares及29/48/2/0守恒、当前用途条件与fresh source closure review PASS为门槛。禁止称711官方source覆盖；治理PASS不等于source PASS、transport/BodyStore/runtime准入。

## WU014候选与失败语义

SOURCE02 closure审查PASS后本轮直接继续WU014候选，无需再次确认或先merge main；以accepted artifacts程序读取/验证，不在业务代码手填79行。snapshot/member合同包含snapshot_version、manifest_hash、assessment_cutoff、publication/version date、created_at、coverage state、source/policy provenance及business state。支持OFFICIAL_POSITIVE、OWNER_POLICY_DEFAULT_POSITIVE和必要的explicit-negative/未知状态；policy id/version/date及official_source_claim不能在normalization/storage丢失。

完整性同时校验23parent、79exact shares、identity/class/currency/target、required business fields、state counts、source/policy依据及manifest hash，不以row count单独判complete。事务原子发布完整版本/current pointer；incoming78拒绝替换现有79，source读取失败不清空last-valid、不删除share、不把unknown变available。已发布snapshot/history不可原地修改，未来official negative等变化用新revision表达；原current/fallback/validation/history/pins/BodyStore/retention合同继承。

本治理只修contract，机器V4基图保持作者时点实际代码inventory未变、future路径PLANNED_NOT_IMPLEMENTED。为本轮WU014实现定义当前有效机器图为“冻结V4基图 + exact-runtime版本化actual overlay”；overlay固定路径为 `docs/work-units/WU014-IMPLEMENTATION-20261019-machine-reconciliation.json` 及同名 `.md`。它们不回写已发布V4或旧manifest，不改变72受审正文blob；当前读图必须同时解析基图及适用overlay，不能单独拿旧PLANNED标签冒充当前状态。

overlay仅覆盖WU014真实新增/改变的module/path/public interface、model/table/migration、snapshot/source-policy provenance、tests及实际依赖，绑定基图Git blob/Architecture manifest、已经存在的runtime code commit与backend tree、相关逐文件blob/hash、review及test evidence refs；不填自身/未来SHA，不带secret或私有运行路径。code完成普通commit后生成overlay，fresh独立code/security/maintainability review同时绑定exact code与overlay（可在同一后续review Work固定，backend tree必须相同）；最终fresh full同tree。其他source/adapter/job/topology不因overlay获准，scheduler/cleanup仍disabled，SOURCE02状态只引用独立closure证据。

缺overlay、基图/代码tree或文件hash不匹配时标MACHINE_MAP_STALE，不宣称current map已reconciled或WU014完整候选；overlay内容修订须受影响scope fresh code/security/maintainability review，不能事后无审查换overlay。该受本ACR治理审查的WU014专属协议允许不再改冻结基图/不另升Architecture版本地追加当前拓扑证据；超出WU014、变更基图冻结合同或部署仍走相应新ACR/版本/独立review/metadata publication。最终部署前exact-main/Linux-topology reconcile+独立review/freeze仍独立。

## 安全、范围与审查

不改变Linux transport、HTTP production授权、SSRF/TLS/profile/budget、BodyStore/retention、其他来源或金融账户/交易边界；离线accepted artifact导入不暗授live HTTP/production source collector。本轮无scheduler/cleanup或refresh activation。WU013/SOURCE01/NAV范围不变，其他WU/策略/风险/UI不变。

ArchitectureV17共41正文：README、05-market-data-architecture、machine MD/YAML四changed，本ACR一new，其余36 inherited；Product10+Architecture41+Plan21=72正文。44WU/100边/79需求primary不变，旧记录/evidence/hash/provenance字节保留。fresh Product、Architecture/security/maintainability、Implementation/DAG三独立review全PASS/0 material后仅metadata发布；后续closure/code/full各自独立。本轮只推进到WU014完整候选后STOP，不开始016/020/其他，不push/merge。
