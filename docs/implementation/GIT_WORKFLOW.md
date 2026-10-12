# Implementation Git Workflow

Plan: `IMPLEMENTATION_PLAN_V2`

Status: `FROZEN / READY FOR PUBLICATION`

Publication: `PENDING / NOT PUBLISHED`

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1` / `ARCHITECTURE_BASELINE_V2`

本文件属于 IMPLEMENTATION_PLAN_V2 / FROZEN / READY FOR PUBLICATION；Publication: PENDING / NOT PUBLISHED。WU-001..009 为 INTEGRATED / COMPLETED；WU-010..044 为 PLANNED / NOT AUTHORIZED / NOT STARTED；Current authorized Work Unit: NONE。仅修改规划文档，不实现 retention/GC，不执行 WU-010，不发布 plan manifest，不修改 DEVELOPMENT_STATUS，不合并 main。完整 release/source/deployment Gates 仍 NOT RUN，服务器 NOT AUTHORIZED；已集成 WU 的既有测试/兼容证据按其历史记录保留。

## 当前与未来范围

IPCR-001 语义候选从 authoritative main `d5017e0fe9b6244af30391efe2261dc95308c04c` 建立独立 `plan-002-market-data-retention` branch/worktree，以普通 commit `40a65aedbf0175cb2cfb47a55e5b82a3feff18cd`（`docs: align implementation plan with retention architecture`）通过最终独立 review。本次复用该 branch/worktree，以该 reviewed semantic HEAD 为 parent，只转换9个规划正文的状态/发布阶段措辞，创建一笔普通 freeze work commit，subject `docs: finalize implementation plan v2`，仅 push feature branch。不得 merge main、amend/rebase/force push、发布 IMPLEMENTATION_MANIFEST、修改 DEVELOPMENT_STATUS 或开始 WU-010。Plan V2 为 FROZEN / READY FOR PUBLICATION，publication 为 PENDING / NOT PUBLISHED；待 GPT 核验本 freeze work commit 后，发布仍须另行授权。

## 每个implementation WU的步骤

1. 获得具体WU ID、目标、scope、允许路径、预期starting commit、前置review及测试要求的明确授权；检查private仓库Repository ID1403500640和远端main。
2. 读取对应WU、冻结权威与前置接口；产品5 blob、架构V2 24 blob、产品/架构/实施三个manifest、.gpt-codex树及研究目录核对无变化。
3. 在reviewed main建立独立feature branch/worktree，例如wu-001-project-skeleton；先复用适合的已存在工作树，工作区非干净时不覆盖用户修改。一个worktree一次只处理一个WU。
4. 实施本WU并完成TEST_GATES的WU-A至E准备，检查没有无关模块、生成物或真实数据/secret入Git。dependent WU不能消费未经review的临时接口。
5. 创建本WU独立普通commit、保存parent/changed files/status与E0，push其feature branch供GPT review；并行WU使用各自分支/目录。不得将多个WU混成一个大实现提交。
6. GPT独立review通过且相关测试/manifest checks仍有效后，才merge main。若main已变，在本WU分支普通merge最新main、解决冲突并重跑受影响测试后重新review；不rebase已发布历史。
7. 集成可以fast-forward或保留WU边界的merge commit；不得squash混合多个WU。合并后核对相关回归、commit graph、live main与工作区，并回传证据。未review下一WU不得自动开始。

review修正使用补充普通commit；不amend已published commit。每个WU至少一个独立review候选commit，修复记录完整。共享基础文件或migration编号冲突时先串行集成并调整依赖，不在同一working tree抢写。

## 不可变与变更路径

- 禁force push main、rewrite published history、rebase published main、amend published commits；不把push main接成自动部署。
- 允许路径之外或冻结产品/架构含义需要改变时，停止受影响WU。业务规则用独立Baseline Change Request；架构/可靠技术source替换用独立Architecture Change Request/review；同时影响两者须两条权威一致。
- .gpt-codex/**保持历史bootstrap evidence，不能更新STATE/伪造SYNCED/AUTHORIZED/COMPLETE，也不创建Framework PRE/Result/Instruction。
- database migration由所属WU明确review与授权；运行/启动不得自行迁移或删除数据。release/data/raw/backup/secrets路径分离，Git只收应收代码和非敏感证据。
- 回退使用普通revert/修复提交；数据不能靠Git回退。账户事实/策略/audit/原snapshot/report/amendment与风险历史保持强不可变历史。accepted public-market 数据/证据仅 reviewed retention service 在 ACR-001 全资格、pin/保护/版本/FK/lease 验证后可删除，collector/普通业务无删除权。Git rollback 不能复活已 GC 行/body；旧代码先核验 PRUNED/compact history/引用兼容性。destructive schema/data rollback 必须显式 backup/隔离 restore/reviewed forward-fix 处理，不能无条件 downgrade。

## 合并前最低检查

使用git status --short、git diff --check、git diff --name-only及git show/diff-tree核对scope。逐冻结path从candidate用git rev-parse candidate:path取得blob并与原manifest一致；三个manifest/DEVELOPMENT_STATUS/.gpt-codex/研究目录与指定starting commit一致。对代码/依赖变化运行本WU和受影响已有tests，保存命令/结果。远端main变化时重新核对，不force覆盖。

push/merge/测试通过都不是部署授权；server WU只有Gate1–8有效和独立Gate9之后才可获得执行授权。

IPCR freeze work 只转换独立 planning body 的状态/发布阶段措辞；V1 immutable Git history 不被覆盖。Plan V2 为 FROZEN / READY FOR PUBLICATION，本提交不代表 GPT freeze-work verification 或 publication 已完成，也不能宣称 retention 已实现。WU-001..009 已集成，WU-010+ 未授权；V2 后续 freeze verification/publication/integration 完成后仍须另行授权 WU-010。正常 per-WU branch/review/merge 纪律不变。
