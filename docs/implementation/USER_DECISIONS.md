# 2026-10-29 WU042 分阶段试运行 V2（治理候选，待独审发布）

[UDR-013](../decisions/UDR-013-wu042-staged-trial-admission.md) 前瞻替代旧WU042全验收先于起月的冲突条款；目标Product12/Architecture26/Plan23，Frontend4不变。个人备份/最新市场替换按UDR012；正式Gate5/8/9不变。当前40/44、WU042未完成、S/E=null。

UDR012与UDR013由当前Owner明确授权：个人备份保留，采集备份按key最新有效业务日替换；先修订冻结WU042再执行分阶段方案。授权无需重复询问；准确记录未实现、未验收、未部署状态。

本段不证明已发布或已部署；下方旧正文完整保留其原时点。

---

## 2026-10-28 一个日历月非生产试运行准入候选 — 未发布

[UDR-011](../decisions/UDR-011-one-month-nonproduction-trial.md) / [BCR-011](../changes/BCR-011-one-month-nonproduction-trial.md) / [ACR-024](../architecture/changes/ACR-024-one-month-nonproduction-trial.md) / [IPCR-021](changes/IPCR-021-one-month-nonproduction-trial.md)根据Owner明确选择，为WU041/WU042建立独立trial验收序列及 `INTEGRATED_COMPLETE_TRIAL_PROFILE`，与正式Gate1–9严格区分。两WU分别实际验收/审查/集成后才可按profile记40/44、41/44；当前仍39/44。TRIAL_G5_LOCAL仅同机真实加密/新目录恢复，formalGate5仍BLOCKED_INDEPENDENT_COPY，WU039整体和WU043/044未完成。

Owner预先授权在两trial验收后真实记录S并开始一个日历月，期末逐项落实独立备份、用户验收和生产授权；替换原两个月复审等待及七日profile对本轮明确月profile的限制，不改旧七日profile或正式生产门槛。月末无问题不自动完成其余WU。仅有界合成资料/既有准入来源/操作清单、现IP/ACL/资源/费用范围，实际能力/日期/多周期/故障和所有停止保护必须验证，不能靠新名称绕过缺工程。

下方正文保留其原时点；新目标ProductV11/ArchV25/PlanV22仅在精确独立审查和普通集成、manifest发布后生效。79需求/primary、44WU、100边不变，FrontendV4及业务规则不变。

---

## 2026-10-28 WU040 Phase1完成准入候选 — 未发布

[UDR-010](../decisions/UDR-010-wu040-phase1-completion.md) / [BCR-010](../changes/BCR-010-wu040-phase1-completion.md) / [ACR-023](../architecture/changes/ACR-023-wu040-phase1-completion.md) / [IPCR-020](changes/IPCR-020-wu040-phase1-completion.md)仅前瞻修订WU039→WU040边：WU039 Phase1代码已受审并集成main，可以满足WU040前置；WU040自身完整验收、审查和普通集成仍必须完成。治理发布不计完成，正式完成后集合只能为WU001–038加WU040，39/44；WU039整体仍未完成。

WU041完整RC/完整冻结功能与前置、79需求/A–T及原Gate条件不变，不自动开始或通过WU041。Gate5仍阻断、独立副本和真实取回未交付，Gate8/9及生产/MMA-PREDEPLOY原门槛不变；无来源、scheduler、业务清理、真实备份恢复、额外费用或期限扩展授权。79需求、primary归属、44WU、100直接边保持。以下旧正文均保留原出版时点，只有新manifest发布后本候选生效。

# User Decision Points

2026-10-26 **UDR-002 阶段决策候选**：Owner 已选择 Phase 1 在 `tencent-pam` 使用 PAM 专用同机本地备份、不连接独立云；该选择只解决过渡介质方向，不解决正式密钥保管、长期独立介质/保留/费用/RPO/RTO。Phase 2 从后来真实确认的 `ACTUAL_OPERATIONAL_START` 满两个日历月后另议，期满不自动采购、删除、迁移。见 [UDR-002 决策记录](../decisions/UDR-002-phased-local-backup.md)。下方旧 UDR-002 `USER_DECISION_REQUIRED` 行保留已发布 V19 时点合同；本候选未发布，不自动授 WU039 runtime、服务器、恢复或 Gate 权限。

2026-10-26 prospective IPCR-018 / BCR-008: UDR-001 改用于隔离 Linux 测试 HTTPS 信任/受控入口；UDR-003 仍是未来正式生产 host/入口/费用决定。测试部署需要独立限定 RC/host/provider/入口/资源费用/期限/数据/回退的 Owner 授权，不能推导真实来源请求、scheduler、GC/retention cleanup、backup/restore、破坏性故障演练；各项另行授权。测试部署及 Gate8 均不是 Gate9。本候选不请求任何实际授权。

V12 governing candidate: [IPCR-011](changes/IPCR-011-linux-unified-source-infrastructure.md) / [ACR-014](../architecture/changes/ACR-014-linux-unified-source-infrastructure.md) prospectively define Linux production, shared generic source transport, and one refresh-policy schema with equal initial defaults and independent fund/bond state. After exact governance review/publication/integration, the current user authorizes automatic continuation through eligible predecessors; older NO_RUNTIME_AUTHORIZATION_THIS_WAVE / return-and-STOP notes below retain their original phase only. SOURCE02 PASS ->014 integrated ->016; SOURCE05 PASS ->017; all013..019 integrated ->020. No source/WU/admission is earned by this plan. Scheduler/cleanup stay DISABLED, server/deployment/Gate8/9 not authorized. 79 requirements /44 WUs /100 edges unchanged; ProductV4/FrontendV3 unchanged. Windows-only failures cannot independently reject Linux admission; platform-neutral defects remain production relevant.

V11 governing candidate：[IPCR-010](changes/IPCR-010-current-use-refresh-maintenance.md)对齐ProductV4/BCR003、ArchitectureV14/ACR013，FrontendV3不改。79需求/primary（旧73+6新ID）、44WU/100直接边；维护部署前门槛纳入既有WU044，不加节点/边、不跳Gate1..9。当前SOURCE02/05 NOT_PASS，transport/BodyStoreNOT_ADMITTED、014/016/017/020 NOT_IMPLEMENTED、020 NOT_ELIGIBLE；013/015/018/019/030既有集成保留。三个STOP根永久封存，本波不设计新根、不实现runtime/前端、不探源、不启scheduler/cleanup、不部署、不重跑backend full。新合同只在fresh exact独立review零实质+metadata publication+普通main集成后生效；旧版本/阶段/73映射/未开始文字保留历史时点，不替代当前manifest与DEVELOPMENT_STATUS。发布后返回A–M并STOP，下一波需用户继续开发。

Plan: `IMPLEMENTATION_PLAN_V2`

Status: `FROZEN / READY FOR PUBLICATION`

Publication: `PENDING / NOT PUBLISHED`

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1` / `ARCHITECTURE_BASELINE_V2`

本文件属于 IMPLEMENTATION_PLAN_V2 / FROZEN / READY FOR PUBLICATION；Publication: PENDING / NOT PUBLISHED。WU-001..009 为 INTEGRATED / COMPLETED；WU-010..044 为 PLANNED / NOT AUTHORIZED / NOT STARTED；Current authorized Work Unit: NONE。仅修改规划文档，不实现 retention/GC，不执行 WU-010，不发布 plan manifest，不修改 DEVELOPMENT_STATUS，不合并 main。完整 release/source/deployment Gates 仍 NOT RUN，服务器 NOT AUTHORIZED；已集成 WU 的既有测试/兼容证据按其历史记录保留。

已确认PREF-001原生Python/Node与未来Linux、PREF-002单owner本地密码，无需重复询问。当前仅标记相关决策，不要求用户现在全部作答；普通框架/版本/文件组织由技术验证承担。

| ID | 当前状态 | 需要的决定 / 用户影响 | 询问时机 | 未满足时 |
| --- | --- | --- | --- | --- |
| UDR-001 | USER_DECISION_REQUIRED | 隔离 Linux 测试 HTTPS：受控入口、当前用户/独立测试 profile 的可信 TLS 方案；不自动导入系统全局 CA | WU-040 任何实际测试部署/TLS 场景前；开发 loopback 烟雾无需先问 trust | 仅开发 debug，不宣称 HTTPS/Gate2 安全场景 PASS；拒绝 trust 时需 review 可验证替代 |
| UDR-002 | USER_DECISION_REQUIRED | 独立备份介质/容量、密钥保管人与恢复操作、候选daily7/weekly4/monthly12、RPO≤24h/RTO≤4h；真实演练后才承诺 | WU-039即将实施介质/加密/restore前，不能等Gate5才发现无key | 可继续规划；不得采购/连接介质/云或承诺目标，不把同盘备份当独立抗磁盘故障 |
| UDR-003 | USER_DECISION_REQUIRED | 未来正式生产 Linux 主机/provider、public/private 入口、域名/网络/证书/费用和范围；不由测试主机决定代替 | WU-044 执行授权准备前，且 Gate1–8 已有效；不得因此提前访问生产 server | 无生产 server access/购买/DNS/服务部署；正式生产 NOT AUTHORIZED |
| UDR-004 | USER_DECISION_REQUIRED / UNRESOLVED | 公开市场普通 observation horizon、raw evidence body horizon、旧 universe version policy、哪些类别需 explicit long-term replay pins；如有实质影响，确认高层 cleanup cadence 偏好。不预设任意天数 | WU-012 执行前必须解决；见下方定义 | 未决不授权 WU-012 启用 destructive retention；无效/未配置 policy 禁删 |
| COND-001 | CONDITIONAL / NOT TRIGGERED | 仅关键公开数据确需付费时的费用、许可、外部依赖和范围 | 相关SOURCE checkpoint证实可靠匿名官方方案不足且提出可review方案后 | 不默默订阅、不绕认证/反爬；先GPT评估，产品能力BCR、技术源ACR/review |

策略目标/tolerance/freshness/goals、实际基金/债券/现金资料是未来系统中的用户配置/人工事实；在相关WU即将执行或真实验收需要时提供，不现在收集，不将缺失值补成业务常量。没有额外账户权限或金融登录决策选项。

## 两个独立用户结论

- Gate8 USER_ACCEPTANCE_PASS：WU-043 只准备同 RC、受控 Linux HTTPS 测试入口与 checklist，用户本人实际使用后明确作出结论；未回复不是 PASS，Codex/GPT/E2E 不能代签。
- Gate9 EXPLICIT_SERVER_DEPLOYMENT_AUTHORIZATION：Gate1–8 有效之后用户独立批准具体正式生产 release、host、入口、费用、deploy 范围；它与测试部署授权、UDR-003 基础选择、Gate8 使用验收均不同。没有 Gate9 不得创建 WU-044 执行授权。

所有决策记录最小必要内容、时间与适用release/config；不能将旧决策自动扩大到新费用/主机/信任范围。本轮只做冻结工作，Next action为Return Plan V2 freeze work to GPT for verification；不发布manifest、不合并main、不开始WU-010。

<a id="udr-004"></a>
## UDR-004 — Public-market retention defaults

Status: USER_DECISION_REQUIRED / UNRESOLVED。Authority: ARCHITECTURE_BASELINE_V2 / ACR-001 ACR-08。本 amendment 只登记决策，不要求用户现在回答，也不代签默认值。必须在 WU-012 execution 前记录明确决议，仍需独立 WU 执行授权。

用户决定普通 B 类 market observations 的保留 horizon、raw evidence body 独立 horizon、旧 universe versions 保留策略、是否有类别需要 EXPLICIT_HISTORICAL_EVIDENCE 长期 replay pins（覆盖完整依赖），以及 materially relevant 时的高层 cleanup cadence。保护优先于期限；latest STALE fallback、current/in-flight/window/source-validation/conflict/必要 reference/backup lease 不因 horizon 超期而释放，不能承诺固定磁盘上限。C 类低频合同/identity 不盲套 quote TTL，A 类个人业务历史不属于市场 GC。

exact batch size、SQLite lock/time budget、compaction threshold 等技术调优由实施按真实规模测量选择；只有实质改变用户保留承诺时才回到此决策。期限是 operational config/version，不是 StrategyVersion 或 freshness；本计划不填任意 day counts，不授权自动 VACUUM。

未解决：WU-012 不得启用 destructive retention；未知/未配置/非法 policy 一律 deletion disabled 并显示维护原因，不能自造默认值。后续 scope 若需先做非破坏性基础合同，也须单独明确授权，不能由本候选推导。扩大 horizon/window 不会恢复已 GC 数据，启用前必须验证实际输入覆盖。

## 2026-10-15已确认治理冻结范围

用户instruction SHA256 `e3799acb695ca01d90aff24a6e48eb10a9e474eb3e5ba5a0d5e99666fd52fb3c`明确授权本轮必要protected Product/Architecture/Plan/WU/traceability/sourcecriteria/maintenance/authority规则分析、change records、review、freeze/publication及普通集成；无需再索取同scope许可。该授权不免review/testing/versioning，不改历史immutable/平台法律，不扩大为runtime/scheduler/cleanup/Gate8/9/server授权。

确认当前用途不需无限未来证明、正常自动低频且cadence可配置、adapter可替换和snapshotfail-safe、机器维护架构版本化及部署前最终mainfresh核对，详BCR003/ACR013/IPCR010。source明确未来禁止仍failclosed；ChinaBond有界非商业/残余terms风险和OptionA不放宽。本轮相当于选B保持运输停止，不设计新root；完成freeze并返回后才等待用户继续下一开发波。原UDR、旧baseline/STOP/FAIL/回执原样保留，未决主机/成本/Gate9不在此自动批准。
