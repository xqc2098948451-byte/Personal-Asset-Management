# Implementation Git Workflow

Plan: `IMPLEMENTATION_PLAN_V1`

Status: `READY_FOR_REVIEW`

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1` / `ARCHITECTURE_BASELINE_V1`

本文件仅为规划；所有WU尚未开始、未获执行授权，所有兼容/source/deployment检查当前NOT RUN，服务器NOT AUTHORIZED。

## 当前与未来范围

本轮按用户明确指令在main提交docs-only planning候选并push，随后停止。这个发布方式不授权任何implementation WU在main连续开写。未来main保存已review稳定实现；planning候选只标READY_FOR_REVIEW，尚待GPT独立review。

## 每个implementation WU的步骤

1. 获得具体WU ID、目标、scope、允许路径、预期starting commit、前置review及测试要求的明确授权；检查private仓库Repository ID1403500640和远端main。
2. 读取对应WU、冻结权威与前置接口；产品5 blob、架构23 blob、两个manifest、.gpt-codex树及研究目录核对无变化。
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
- 回退使用普通revert/修复提交；数据不能靠Git回退。已有immutable事实、策略、原snapshot/report、amendment、accepted observations与证据永久保留；需要真实restore/switch按明确授权方案。

## 合并前最低检查

使用git status --short、git diff --check、git diff --name-only及git show/diff-tree核对scope。逐冻结path从candidate用git rev-parse candidate:path取得blob并与原manifest一致；两manifest/.gpt-codex/研究目录与指定starting commit一致。对代码/依赖变化运行本WU和受影响已有tests，保存命令/结果。远端main变化时重新核对，不force覆盖。

push/merge/测试通过都不是部署授权；server WU只有Gate1–8有效和独立Gate9之后才可获得执行授权。
