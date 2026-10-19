# PRODUCT_BASELINE_V6 冻结清单

## 2026-10-19 当前权威状态 — BCR-006 / FRONTEND_BASELINE_V4 正式发布

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Frontend baseline: `FRONTEND_BASELINE_V4 = FROZEN / PUBLISHED / REMOTE_PUBLISHED`

Change record: [BCR-006 — Frontend Design Finalization](changes/BCR-006-frontend-design-finalization.md)。Product dependency: `PRODUCT_BASELINE_V6`；既有 Product V6 发布状态不变。

Exact reviewed Work: `021e110f2dc0fe0260d671b918de6f9e493592b4`。普通 Work merge commit: `ddb4bb968974caa4f411f4672eb396bdb80f8f5a`；merge parents 为原 main `8decd251a431db2eb5e15d7a940a9a7624473c55` 和该 exact Work，完整 merge tree 与 reviewed Work 相同。PR #1 使用普通 merge commit 集成，不 squash / rebase；历史 branch 名称与 commit 审计链保留。

Fresh independent review: **PASS / 0 material findings**；review exact HEAD = `021e110f2dc0fe0260d671b918de6f9e493592b4`。Durable reference: [GitHub PR #1 review 5569622599](https://github.com/xqc2098948451-byte/Personal-Asset-Management/pull/1#pullrequestreview-5569622599)，2026-10-19；该既有 review 绑定 exact Work，不以旧 metadata review 代替。

以下为 Frontend V4 当前正式发布的精确正文；三份正文均与 exact reviewed Work 原 Git blob 一致，其中 `CANDIDATE / NOT PUBLISHED` 是 Work 创作时点，当前发布状态以本节及 DEVELOPMENT_STATUS 顶部元数据为准。本次独立 Publication Commit 仅修改这两个 metadata 文件；其 commit SHA 由普通 Git 历史及最终 remote publication 核验绑定，不引用自身未来 SHA。

| Path | Git blob SHA | Source / Work commit |
| --- | --- | --- |
| [docs/FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) | `34ef481327be5f6e58d4e8cc22668ed768b67e99` | `021e110f2dc0fe0260d671b918de6f9e493592b4` |
| [docs/REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md) | `a399e9c229bb151e9795d23b7668ad0378f24e8a` | `021e110f2dc0fe0260d671b918de6f9e493592b4` |
| [docs/changes/BCR-006-frontend-design-finalization.md](changes/BCR-006-frontend-design-finalization.md) | `6a0537fa0d0d8ee89c5f903dbbd985703946b4b5` | `021e110f2dc0fe0260d671b918de6f9e493592b4` |

`BCR-006 = REVIEWED / PASS / 0 MATERIAL FINDINGS / PUBLISHED`；`FORMAL_FRONTEND_DESIGN_HOLD = SATISFIED`。`WU-031..038 = DESIGN_APPROVED / WAITING_FOR_TECHNICAL_PREDECESSORS / NOT_AUTHORIZED`；本次 publication 不是新增 WU，不改变 79 个 Requirement ID、44 个 WU 或 100 条 direct DAG edges；已完成 WU 仍为 `20/44`，不因设计发布增加。

`ARCHITECTURE_FE01_ALIGNMENT_REQUIRED=YES`。冻结 [Architecture FE-01](architecture/07-frontend-architecture.md#fe-01-shell路由与视觉) 的深色 / 深蓝 sidebar 原字节保留；Frontend V4 为浅色 sidebar。下一治理动作是 **SEPARATE ACR REQUIRED BEFORE WU-031..038 RUNTIME**，本任务不创建该 ACR，也不授权 runtime。

`WU-014 = INTEGRATED / COMPLETED / REMOTE_PUBLISHED`；`SOURCE02 = CLOSED_FOR_APPROVED_WU014_OWNER_POLICY_V1_SCOPE`。业务保持 `23 parents / 79 shares / 29 可购 / 48 暂排 / 2 不合格 / 0 未决`；`632/632 official source-required`、`711/711 business fields = 690 EID + 21 Owner policy`；直销资格 `58 official + 21 OWNER_POLICY_DEFAULT`。Owner policy 显示“V1规则默认”，不是监管机构、EID 或基金管理人官网当前官方确认，explicit official negative 始终优先；711/711 不能称为 711 official。

本次 runtime tree 与原 main 完全相同。`1975 passed / exit 0` 是 backend tree `998b6d1b22a240606203785467cbb657ca7bfd43` 的继承验证，本 publication 未重跑 full backend。BUSINESS_BASELINE、PRODUCT_BOUNDARIES、frozen Architecture、Implementation Plan、WU / DAG 和 runtime 不变；不启动 WU-016、WU-017、WU-020、WU-031..038、source research、scheduler 或 cleanup。发布后停止返回 Owner。

以下历史 V3、Product V6 冻结表、原 Work / review / SHA 与 WU-014 metadata seal 原时点记录保留；本节只替代其当前前端发布状态，不重写历史。

## 历史权威状态 — 2026-10-19 WU-014 remote publication metadata seal

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Baseline: `PRODUCT_BASELINE_V6` / `FROZEN / PUBLISHED` / `REMOTE_PUBLISHED`

`MAIN_INTEGRATION=PERFORMED` / `REMOTE_PUBLICATION=PERFORMED` / `PUSH=PERFORMED` / `MERGE=PERFORMED`。WU-014 为 `INTEGRATED / COMPLETED / REMOTE_PUBLISHED`；已核验的 sanitized WU-014 集成及远端发布 main 锚点为 `10039d10b0dc11f1b176f1d8b457ae9fe50d7acd`，authoritative sanitized candidate 为 `72348814eeb66af88732eeab44007ea7476ef36d`。此处 main SHA 是本次 metadata seal 之前的 WU-014 发布锚点；后续 metadata commit / 集成 HEAD 由普通 Git 历史和本轮返回回执追溯，不引用本文未来自身 SHA。

`SOURCE02_CURRENT_STATUS=CLOSED_FOR_APPROVED_WU014_OWNER_POLICY_V1_SCOPE`，仅表示批准的 WU-014 Owner-policy V1 scope 已 closure；不外推其他 source / transport / BodyStore / WU 或部署 gate。`PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID`、`MANAGER_PRODUCTION_DEPENDENCY=NO` 保持。

业务冻结保持 `23 parents / 79 shares / 29 可购 / 48 暂排 / 2 不合格 / 0 未决`。8 个 source-required 字段为 `632/632 official`；DIRECT_SALES_ELIGIBILITY 为 `58 official + 21 OWNER_POLICY_DEFAULT`，总业务字段 `711/711 = 690 EID + 21 Owner policy`，不得称为 711 official。21 条默认保留 Owner policy provenance、`official_source_claim=false`，不转换成官方来源；explicit official negative 始终优先。

完整后端证据为 `1975 passed / exit 0`，由相同 backend tree `998b6d1b22a240606203785467cbb657ca7bfd43` 的 exact runtime-tree equivalence 继承；本次 metadata correction 不重复 full backend，也不把历史证据描述为本次新运行。

已发布前端基线仍继承下方冻结表中的 `FRONTEND_BASELINE_V3`；用户已确认“方案 C · 编辑式极简”正式设计方向，但 `FRONTEND_BASELINE_V4=CANDIDATE / NOT PUBLISHED`。`ARCHITECTURE_FE01_ALIGNMENT_REQUIRED=YES`，单独 ACR 必须先于 WU-031..038 runtime implementation；本 seal 不发布 Frontend V4，不改变 frozen Architecture、Implementation Plan、业务正文或 runtime。

下方冻结正文表、历史 Work / review / SHA 引用及原 local-branch publication metadata 按各自作者时点保留。此前的 LOCAL_BRANCH_ONLY、未集成/未 push、SOURCE02 NOT_PASS 及 runtime 未实施文字均属于下方历史阶段，当前 WU-014 状态以上述权威状态为准。旧 pre-sanitization SHA 仅作历史追溯，不替代上述 sanitized identifiers。

## 历史 local-branch publication 记录 — 原作者时点保留

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Baseline: `PRODUCT_BASELINE_V6` / `FROZEN / PUBLISHED` / `LOCAL_BRANCH_ONLY`

Publication branch: `wu014-close-source02-owner-default-direct-sales-20261019`。本清单仅在本地该分支发布；`MAIN_INTEGRATION=NOT_PERFORMED`、`PUSH=NOT_PERFORMED`、`MERGE=NOT_PERFORMED`。不声明 main 已采用本版本。

Aligned local baselines: `PRODUCT_BASELINE_V6` / `ARCHITECTURE_BASELINE_V17` / `IMPLEMENTATION_PLAN_V14`；Frontend `FRONTEND_BASELINE_V3` 原 blob 继承。

Governance: `MANUAL_GIT_GOVERNANCE`。Authority: Owner 2026-10-19 `CLOSE WU-014 SOURCE02 WITH OWNER DEFAULT DIRECT-SALES POLICY + COMPLETE FORMAL WU-014 RUNTIME CANDIDATE`；原指令字节 SHA256 `4f2163dc868485cef87e081a334e1cec2cdecd9ece5c0edfa80a9daaf2e19d22`。Change record: `BCR-005`。仅改变既有WU014/SOURCE02的direct-sales证据要求及关联gate/本轮执行停止点，不改业务分类。

Exact reviewed Work: `2b22eec80320b414f384247495aac41a2ec1e00c`；ordinary parent `2604d623a891ff062008b7572c6c2a6f05c8cca3`。Candidate inventory SHA256 `61f98b1b75c3ef54c8b716cec7a967fe47aa2f4abae54f5a4a9a5af564d61007`。72份正文全部精确绑定该 Work；本 metadata-only publication 不修改受审正文。

以下三类 fresh 独立治理审查各自 PASS / 0 material findings，均绑定相同 exact Work 与 inventory；不沿用旧 review，不由一类代签其他 scope。

| Review scope | Durable receipt | SHA256 | Result |
| --- | --- | --- | --- |
| Product | [SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-product-review.json](work-units/SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-product-review.json) | `eb43e1ab72e1b50ff2350b486ea1194ddc1748fba8e1a952001af19664d0cd9b` | PASS / 0 material findings |
| Architecture/security/maintainability | [SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-architecture-review.json](work-units/SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-architecture-review.json) | `50e7c64ad2392bb2ad9d6ff658ab8164f4b57add7530ddabc353ed1edc37c02e` | PASS / 0 material findings |
| Implementation/DAG | [SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-implementation-review.json](work-units/SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-implementation-review.json) | `a93347e6686ef254addbcacd676369ac450db0dba78fadf0f368ea432c8d6822` | PASS / 0 material findings |

Prior published manifest / immutable origin chain: `2604d623a891ff062008b7572c6c2a6f05c8cca3:docs/BASELINE_MANIFEST.md`。旧 manifest 与旧正文、review/FAIL/STOP/evidence/hash/provenance 保留在 Git。INHERITED 逐项与该旧 manifest 精确同 blob。受审正文里的 CANDIDATE / NOT PUBLISHED / PENDING 是原 Work 创作时点，当前本地发布状态以本清单为准；不改原候选 metadata，不引用 publication 自身或未来 SHA。

| Path | Git blob SHA | Classification |
| --- | --- | --- |
| [docs/PROJECT_GOVERNANCE.md](PROJECT_GOVERNANCE.md) | `272f4c2e7b8580e0ccf86be2ac4468a174a3cb77` | INHERITED |
| [docs/BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) | `69290e131afeb24848f5fe35b397d3de9bb1001b` | CHANGED |
| [docs/PRODUCT_BOUNDARIES.md](PRODUCT_BOUNDARIES.md) | `c65f86852351d52d8499aa7293891709e53aa47c` | INHERITED |
| [docs/FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) | `e6b4ea661c6f45e20ad2402f18c773d8cd1fc67d` | INHERITED |
| [docs/REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md) | `53a79bccfb97c4b98da8a0501c4ed555c2f33287` | CHANGED |
| [docs/changes/BCR-001-direct-sales-fund-universe.md](changes/BCR-001-direct-sales-fund-universe.md) | `0cc36d89467821bee24487f62f678600c1ff0864` | INHERITED |
| [docs/changes/BCR-002-official-snapshot-availability-evidence.md](changes/BCR-002-official-snapshot-availability-evidence.md) | `5c623f9ca6d3431469a824647618af1e70edf93e` | INHERITED |
| [docs/changes/BCR-003-current-use-refresh-maintenance.md](changes/BCR-003-current-use-refresh-maintenance.md) | `d2be87ee05a008b29a9de023a02bcc533fd4adf6` | INHERITED |
| [docs/changes/BCR-004-source02-eid-unified-formal-source.md](changes/BCR-004-source02-eid-unified-formal-source.md) | `a2d346a1408549728d6638a5393832a2cc7541f1` | INHERITED |
| [docs/changes/BCR-005-source02-owner-default-direct-sales.md](changes/BCR-005-source02-owner-default-direct-sales.md) | `777ef2f25427235ba2750d0df1ed42c1b6fcdcad` | NEW |

本 scope 10正文（2 changed / 1 new / 7 inherited）；总72正文＝Product10 + Architecture41 + Plan21（9 changed / 3 new / 60 inherited）。79需求/唯一primary、44 WU / 100 DAG边及其他43个WU段落保持。

`PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID` / `MANAGER_PRODUCTION_DEPENDENCY=NO`保持。仅BCR005明确21个exact code的DIRECT_SALES_ELIGIBILITY允许OWNER_POLICY_DEFAULT（policy_id OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1 / version V1 / effective2026-10-19），不扩至其他字段/份额。当前explicit official negative > positive > Owner default；Owner保留policy provenance、official_source_claim=false、source_id=null/NOT_APPLICABLE，不造official URL/document locator。58个EID direct-sales保留官方证据；其他八组632格仍official required；九business格711=690EID+21Owner，绝不称official/EID711。availability原basis/五分类不改，manager历史仍仅historical/corroboration/manual reference。

`SOURCE02_STATUS=NOT_PASS`，直至独立closure审查验证79/79 exact mapping、632/632 official-required、direct-sales79/79（58EID+21Owner）、business711/711（690EID+21Owner）、business守恒及当前用途条件，并fresh review PASS/0 material。治理publication不自授SOURCE02/source/transport/BodyStore/runtime PASS。NAV/WU013/SOURCE01独立不改。不得从manager/parent/已知值或额外Owner默认填其他缺格，不继续找manager/第三方。

最终业务freeze保持23parents /79shares /29可购48暂排2不合0未决，INELIGIBLE不因default YES重分类。本治理发布时WU014 runtime=NO；新指令明确closure fresh review PASS后本轮直接继续WU014候选，targeted→fresh独立code/security/maintainability review→最终exact tree fresh full后STOP返回Owner作集成决定，不开始WU016/WU020/下一WU，scheduler/cleanup仍DISABLED，不push/merge。Machine V4冻结基图+固定路径WU014 exact-runtime actual overlay协议按ACR016；overlay须code/tree/hash匹配并同受fresh review/full，缺失/失配MACHINE_MAP_STALE。其他WU/策略/UI/风险、安全/HTTP production/BodyStore/部署Gate不变；本docs-only治理不运行backend full、不把历史1946称fresh。
