# IPCR-010 — 当前用途、自动刷新与机器维护WUs

Type: IMPLEMENTATION PLAN CHANGE / DOCS ONLY。用户freeze instruction SHA256 `e3799acb695ca01d90aff24a6e48eb10a9e474eb3e5ba5a0d5e99666fd52fb3c`，authoring startmain `508e325425c84b046af25fc1543e0a10cd9e658f`。对齐ProductV4/BCR003、ArchitectureV14/ACR013、FrontendV3，PlanV10/17→V11/18；本波没有runtime实现授权。

## 实查 / 最小变更

旧source checkpoints recurring-use未限定当前时点，JOB02已经cadenceconfigurable；不伪称发现明确无限未来proof/manual必需流程。修改README、WORK_UNITS、DEPENDENCY_GRAPH、REQUIREMENT_MAPPING、TEST_GATES、LOCAL_ACCEPTANCE_PLAN、USER_DECISIONS七份；GIT_WORKFLOW和旧IPCR原blob继承，新增本IPCR，共18。旧73 IDs/primary保持，增加SYS011/OPS008/009/010/EQ010/OPSDEPLOY002→79。44nodes与100directedges不改、无新045或循环。

## SOURCE与WU合同

CURRENT_SOURCE_USE_ADMITTED_FOR_V1绑定source/有界用途/当前条件/时点/adapter/version，当前安全路径/所需数据校验/provenance/无明示禁止/自动配置capability/替换及快照安全仍需要，不需无限未来或永久API证明。现有recurring-use/terms历史不改，未来明示禁止停use、保lastvalid/date、stale/unavailable，合法替换或另获授权。

SOURCE02遵固定CSRC20260630→officialQDIIexactintersection→legaltarget/ETF/feeder→completeOTCshares及精确count/class/currency/manager/currentdirect状态。EID只合法身份披露候选，manager主证当前个人自身直销；NAV/date/持仓披露口径保持。SOURCE02 PASS后才014、014集成后016；014 source-independent/versionedFundUniverseSnapshot原子发布/失败保留；016更新execution feasibility，不变StrategyVersion/ranges/DCA目标，不自动替代。

SOURCE05不要求永久可用，但transport/schema/security/必要BodyStore和10业务阻断全保留，OptionA及所有hard budget不变。admitted基础及精确安全机会可先观察业务，不能要求businessPASS先成立；未准入仍不观察。017五类production scope规范化BondQuoteSnapshot，不six-codewhitelist/源字段泄到domain。三个STOP含59d11fa永久封存，本波不修复/设计/实现新根。

020仍要013..019全部技术前置与适用source/adapter/transport/storage准入，仅冻结normalconfiguredauto刷新/observability/cadencepolicy，不启scheduler/cleanup。安全上限内cadence调优是运维config，不改Product/Strategy；hard ceiling变更仍受治理，sourcecaps与freshness/strategy分离。当前014/016/017未集成，因此020 NOT_ELIGIBLE。

## Maintenance / deployment

既有040提供实际code/topology图与核对材料，041 schema/path/publicsymbol/source/job/config与79需求检查，044新增MMA-PREDEPLOY强制执行前置，保留043与Gate1→9，不新建节点/边。必须在最终integratedmain核对机器md/yaml、source registry/cadence/safety/config/storage/backup/health/真实topology，fresh独立architecture/security/maintainability review0→FROZEN/PUBLISHED。当前TBD允许文档冻结，关键TBD/materialstale使未来deploygateFAIL；只metadata等价变化可tree/blob/ancestorseal绑定finalmain，不能掩盖代码变化。机器图不是业务权威/运行完成证据，不自动授server部署授权。

## 验证 / publication / next

docs-only schema/link/anchor/79uniqueprimary/44nodes100edges/无环/manifest/runtime/tree checks→fresh独立Product、Architecture/security/maintainability、Plan/DAG各scope零实质→仅manifest/status metadata publication→普通main集成/remote/clean/frozen核对。各记录的精确Work/receipt由manifest固定；不使用future/self SHA。无runtime变化不跑不宣称freshbackendfull；旧1946仅ccccfc77历史tree。

SOURCE02/05 NOTPASS，transport/BodyStoreNOTADMITTED，014/016/017/020未实现，031..038formalFigmaHOLD，scheduler/cleanupDISABLED，Release/DeploymentNOTPASSED，Gate8/9UNCLAIMED，serverNOTAUTHORIZED。冻结完成返回A–M并STOP；用户之后继续才按新治理启动SOURCE02及SOURCE05下一波，不自动推进runtime。
