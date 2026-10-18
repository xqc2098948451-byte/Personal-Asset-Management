# SOURCE02 EID Phase A — fresh governance review input

Status: `CANDIDATE / NOT PUBLISHED / ALL THREE REVIEWS PENDING`。本文是审查输入，不是审查结论。未 commit、未发布、未 push/merge。所属节点仍是 WU-014；不新建正式 WU。

Repository `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`；分支 `source02-eid-unified-source-20261018`。Source Work `5f208c4e0b0378fa6bf72f52b783c8dab241803b`；Owner 指定 main `f8755c497314995171a86ea1c009ebcef819b83c`。父执行者已检查该 main 无漂移；本 Phase A 子任务没有发起 Git 网络、EID 或 manager 请求。Owner 完整指令原字节 SHA256 `4438395bccb3148061a16a346528b3fe8cf476fecbc590dcdcdc47e70dadfc8a`。

## 真实冲突与决定

起点 Product V4 / Architecture V15 / Plan V12 的精确历史引用：

- `5f208c4e0b0378fa6bf72f52b783c8dab241803b:docs/BUSINESS_BASELINE.md` §3.2 原第90行：EID 限法律/身份候选，管理人自身官方来源继续证明当前直销/状态/限制。
- 同起点 `docs/changes/BCR-003-current-use-refresh-maintenance.md`“当前来源、基金范围与正常运行”：EID 不替代管理人当前自身直销事实。
- 同起点 `docs/architecture/05-market-data-architecture.md` MD-02 原第48行：监管只能辅助身份/标的，不能替代当前直销资格；MD-09 原第163行：管理人官网仍承担当前直销/申购/限制证据。
- 同起点 `docs/architecture/changes/ACR-014-linux-unified-source-infrastructure.md` §7 / `docs/implementation/changes/IPCR-011-linux-unified-source-infrastructure.md` task5 / machine YAML 的 `source_infrastructure.sources.fund.adapters`：规划强制 ManagerDirectStatusAdapter。
- 同起点 `docs/implementation/LOCAL_ACCEPTANCE_PLAN.md` 原第75行：EID 仍仅身份/法律候选，当前 manager-direct 由独立路径承担。

Owner 新决策只改变 SOURCE02 来源承载平台：`PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID` / `MANAGER_PRODUCTION_DEPENDENCY=NO`。基金管理人依法披露在 EID 中的 exact-share 法律文件、公告、状态/限制，在字段语义、时点与 exact scope 可验证时可作正式源。管理人仍是披露主体，EID 是平台；业务仍为管理人自身直销，不扩大到第三方代销。

该政策不是 EID 能力声明或 source PASS。manager 历史证据保留为 historical/corroboration/manual reference，不填 EID-only 缺格、不恢复生产 fallback。找不到/无法访问/语义与日期不清等明确缺格，不借 parent、旧 manager 或已知业务值补全。fundId+exact share为稳定 identity；rnd 不进 canonical key。

## 精确候选正文与版本

Product V5：两 changed、一 new、六 inherited，共9正文；Frontend V3 原 blob继承：

- changed `docs/BUSINESS_BASELINE.md`：新增本轮权威说明；§3.2 来源角色；§15.3 SOURCE02 自动路径。现有 WU013 dated NAV 合同独立保留。
- changed `docs/REQUIREMENTS_TRACEABILITY.md`：目标 Product V5、EQ-003 来源角色及 BCR004链接；79个需求ID不增删，其余需求行不改。
- new `docs/changes/BCR-004-source02-eid-unified-formal-source.md`。

Architecture V16：四 changed、一 new、35 inherited，共40正文：

- changed `docs/architecture/README.md`：新增当前来源角色覆盖说明。
- changed `docs/architecture/05-market-data-architecture.md`：MD02 fund-universe来源行、MD09角色和本轮711格gate；其他NAV行和其他来源不改。
- changed `docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md`：V3覆盖说明；以下V2/V1正文保留原阶段盘点。
- changed `docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml`：V3/目标版本/生成基准metadata、SOURCE02 role、未来fund adapters移除强制ManagerDirectStatusAdapter并增加Owner source policy；实际代码map/其他来源/安全预算/transport合同及状态不变。
- new `docs/architecture/changes/ACR-015-source02-eid-unified-formal-source.md`。

Implementation Plan V13：三 changed、一 new、16 inherited，共20正文：

- changed `docs/implementation/README.md`：新增本轮source-only权威与停止边界。
- changed `docs/implementation/WORK_UNITS.md`：新增当前权威，只改WU014对齐/当前来源重验证状态及本轮711格验收增量；其他43段WU正文不变。
- changed `docs/implementation/LOCAL_ACCEPTANCE_PLAN.md`：当前权威及SOURCE02来源/gate；其他checkpoint不改。
- new `docs/implementation/changes/IPCR-012-source02-eid-unified-formal-source.md`。

所有旧 BCR/ACR/IPCR 正文、原 manifests 均未修改；历史只通过新记录前瞻覆盖，旧冻结 chain 留在 Git。九份 changed、三份 new、57份 exact inherited，总69正文。`SOURCE02-EID-GOVERNANCE-20261018-candidate-manifest.json` 与三个 scope `*-candidate.md` 固定完整 path / Git blob map；状态明确待审，不代替正式 manifest。

## 机械验证证据与实际限制

执行：`python docs/work-units/SOURCE02-EID-GOVERNANCE-20261018-verify.py`。

该工具只做离线检查并输出 review metadata，不执行应用、不调用网络、不改变 Git 或正式 manifest。`*-verification.json` 记录：

- 起点66份 published frozen bodies 与三个旧 manifests 的 Git blob mismatch=0；候选69正文，57 inherited精确保留。
- 79个稳定需求ID顺序不变；79唯一primary；REQUIREMENT_MAPPING blob不变。
- 44 WU；100 table边=100 Mermaid边且集合相同、无环；DEPENDENCY_GRAPH blob不变；43个其他WU段落精确保留。
- 最终业务 CSV 与 business freeze `50a77fb7d42ba7a32cf25a04785de28b6cdc26d8` Git内容一致：23 parents、79 exact shares、29可购/48暂排/2不合/0未决。不重分类、不研究业务。
- Machine JSON/YAML1.2 subset合法，原schema和实际代码map不变，现有Python公开symbol/路径有效；其他sources、security/budgets不变。Git checkout CRLF/LF按现有filters比较Git blob，不将换行filter差异误报为正文变更。
- 已跟踪旧work-unit artifacts/provenance/hash未修改；backend/frontend/ops/.gpt-codex未改；无新增内部坏链接，`git diff --check` PASS。

实际runtime tree仍 backend `ccccfc77c8c7a7dc78e59707830e12bdd15d677d`、frontend `e847ae2331797cda47ae039ae92bc2d36e0947c8`、ops `15900aa9ffabaea9c6c09b1eab5a5162bd459e40`。本docs-only治理未跑backend full，不把历史1946称fresh。

这些机械PASS不证明来源字段存在、条款允许、API/transport生产准入或自动刷新runtime已实现。EID-only711格验证与fresh source accuracy review仍是另一受审成果。本轮即使齐全也不得实现WU014 runtime或开始WU016/WU020；scheduler/cleanup保持disabled，HTTP production安全授权边界不变。

## 三类独立审查与 metadata-only publication

父执行者先将上述12份正文及本输入/机械证据固定为普通 Work commit；fresh reviewer 对该 exact Work及本inventory读取原始diff，不沿用旧review结论：

1. Product：最小source-role变更、业务范围/分类/evidence_basis/需求/UI/策略/风险不变、Owner权限精确、缺格不被历史值填充。
2. Architecture/security/maintainability：EID平台/manager主体分离、identity/date/scope/provenance、无隐含EID能力声明、移除manager强制adapter与保留历史一致、安全/HTTP production/profile/transport/BodyStore不放宽、machine actual/planned诚实。
3. Implementation/DAG：只属于WU014，44/100/79及其他WU不变、治理先发布再做来源核验、本轮停止边界覆盖旧自动继续runtime授权、711/79 gate/NAV独立/缺格输出准确。

每类须独立 `PASS / 0 material findings`，分别提供 durable receipt（reviewer身份、exact Work SHA、candidate inventory hash、scope、结论/发现）；任何正文修订使受影响scope review重新绑定最终候选。不得发布占位review或把机器PASS代替人工独立review。

通过后 publication 最小路径仅：`docs/BASELINE_MANIFEST.md`、`docs/architecture/ARCHITECTURE_MANIFEST.md`、`docs/implementation/IMPLEMENTATION_MANIFEST.md`（需要时 `docs/DEVELOPMENT_STATUS.md` 只更新该治理版本/发布状态）。每份manifest按 candidate inventory 写9/40/20正文blob：CHANGED / NEW 取 exact reviewed Work的`git rev-parse <Work>:<path>`，INHERITED须与旧manifest同blob；附 exact Work/parent、三个fresh receipt定位及SHA256、旧manifest的immutable `5f208c4e...:<manifest path>` 引用与authority。先重新验证 candidate inventory未变，再生成meta；不改12份受审正文，不引用publication自身或未来SHA，不标SOURCE02 PASS。

三个scope逻辑独立，须在全PASS后同一metadata-only普通publication commit原子发布，总69正文（9changed/3new/57inherited）。publication之后逐blob核验，保持push/merge未执行。来源证据后续工作不混入治理publication。本输入不执行上述publication动作。
