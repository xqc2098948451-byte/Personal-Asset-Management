# ACR-013 — 当前用途、可替换来源与机器维护架构

Type: ARCHITECTURE CHANGE / DOCS ONLY。Authority：用户2026-10-15 GOVERNANCE / WU FREEZE WAVE指令SHA256 `e3799acb695ca01d90aff24a6e48eb10a9e474eb3e5ba5a0d5e99666fd52fb3c`及[BCR003](../../changes/BCR-003-current-use-refresh-maintenance.md)。起点main `508e325425c84b046af25fc1543e0a10cd9e658f`，ArchitectureV13/35→V14/38，ProductV4/FrontendV3/PlanV11对应对齐；以exact review与manifest publication为准。

## 实查与最小范围

旧MD05/LOCAL_ACCEPTANCE terms/recurring-use未明确当前用途时限；现有JOB02/MD03已支持运维cadence可配置。没有发现明确要求无限未来证明或manual refresh作为客户正常必需流程的原文。本变更澄清当前准入、补统一replaceability/normalized snapshot及机器维护硬门槛，不伪造旧失败原因，不抹掉旧recurring-use证据。

七份现有正文README、01-system、05-market、08-jobs、10-testing、12-deployment、13-mapping最小增补；新增本ACR及机器md/yaml二件，共38。其他domain/DB/API/risk/frontend/security/backup/ADR及旧ACR原blob继承。源码/依赖/配置/DB/migrations/历史证据/旧STOP均不变；无新transport设计/实现。

## 基金 / 共同来源合同

以[MD09](../05-market-data-architecture.md#md-09)为精确合同。V1 CURRENT_SOURCE_USE_ADMITTED_FOR_V1逐source/有界用途/当前条件/审查时点，不需无限未来availability；当前可用、安全校验、无当前明示禁止、provenance、自动刷新能力、adapter可替换与失败保留snapshot仍须实证。明示未来禁止停adapter、retain lastvalid/source dates、stale/unavailable，重新授权或替换；没有explicit prohibition不等于获得explicit licence。

CSRC固定20260630→官方QDII代码集与精确交集→法律target/index/ETF/feeder→SP500/Nasdaq→完整OTC shares/class/currency；QDII不是target、短名/统计/第三方不能代替分类。EID高优先级官方adapter候选，功能取实际支持；manager来源证明个人自身直销当前状态。NAV非实时，日期向量分开；披露holdings带report date，不能当实时。SOURCE02仍NOTPASS/82分类22/0/27/18/15，未知完整数量不得写0。校验自动刷新capability不先启用WU020，生产激活仍等全部前置，防止循环门禁。

## 债券 / 安全与频率

以[MD10](../05-market-data-architecture.md#md-10)为精确合同。ChinaBond有界非商业用户风险接受/terms uncertainty不变；不需永久API/schema承诺；OptionA当前用户故意篡改排除保持，正常bugs/并发/restart/crash/clock/persistence等仍保护。08:00:00–19:00:00、hour1/day12、quote3600/host5及更严格RetryAfter是安全边界，实际cadence配置可低于上限。schema/K02/exactissuerAcct/no-business-use、BodyStore prewrite/pins及10业务项不放宽。

三个STOP包括最新59d11fa永久封存，不授权新root。SOURCE05 NOTPASS、transport/BodyStore NOTADMITTED，10REQUIRED_BLOCKING/cycles0/TIME_ONLY_UNZONED保持。WU017规范化五类债，不six-codewhitelist；必要安全观察沿原admitted transport/schema/storage+精确独立机会门槛，不能业务PASS前置造成循环。

## 维护 / 权限 / 部署

机器md/yaml以起点实际main与runtime map为基础，分implemented/planned/TBD，不发明模型、路径或admission。JSON语法是YAML1.2子集，schema/topkeys及路径/symbol/registry/config/测试依赖须确定性验证。md说明与yaml事实一致；维护地图不能覆盖产品或平台安全权威。三authorityclasses与user exactscope override见ProductV4；新规则不改历史/FAIL/Git、不授权自动scheduler/cleanup/deploy。

[DEPLOY07](../12-deployment-design.md#deploy-07)要求部署前对最终integrated main和实际拓扑reconcile，核验code/source/scheduler/config/storage/backup/health，fresh独立architecture/security/maintainability零实质后再freeze/publish。materially stale或关键TBD拒deploy。本轮freeze不完成未来maintenance gate，Gate1..9及独立userGate9仍必须。

## Review / publication / rollback

最终exact Work分别fresh Product、Architecture/security/maintainability与Plan/DAG审查；零实质后metadata-only原子发布全部受影响manifest/状态，普通main integration与remote/frozen/runtime核对。只docs校验，不新backend full；历史1946只绑定未变ccccfc77 tree。失败保留，修正普通commit，严禁amend/rebase/force。

回退为普通docs/metadata新commit，不改旧已发布版本、机器图、失败或历史原件；一旦实现未来使用新合同，回退须评估兼容而非删历史。发布完成STOP并返回A–M，不自动进入下波runtime。
