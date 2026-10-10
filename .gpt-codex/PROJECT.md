# Project

## Identity

- Project ID: PRJ-PAM-1403500640
- Project Context ID: 295ed40a-eee1-4670-a983-48c2d76c3681
- Name: Personal-Asset-Management
- Repository ID: 1403500640
- Repository: xqc2098948451-byte/Personal-Asset-Management
- Default branch: main
- Authoritative root: D:/Asset Manage/Personal-Asset-Management
- Framework source: D:/通用开发框架管理/gpt-codex-framework
- Framework version: 2.13.0
- Purpose: 个人资产状态看板、风险诊断与再平衡检查系统。

## Evidence-derived project profile

仓库当前仅有 Markdown 业务需求、产品边界、开发状态与投资研究资料，以及 .gitignore。
尚无业务语言、运行时、技术栈、应用、测试、数据库、部署或 CI/CD 实现。
既有 README.md、docs/BUSINESS_BASELINE.md、docs/PRODUCT_BOUNDARIES.md、
docs/DEVELOPMENT_STATUS.md 和 docs/investment-framework/ 在本阶段保持原始字节。

## Current constraints

本次授权只覆盖 PROJECT_CONTEXT_BOOTSTRAP / CHALLENGE_BOUND Phase 2 的项目身份、
控制、初始状态、GitHub 绑定、必需 Built-in 快照与 bootstrap evidence。
验证完成后立即停止，返回 GPT；本阶段不创建 Work Unit 或授权执行槽。

- Project repository: AUTHORITATIVE
- Framework: GOVERNANCE / ADVISORY
- Framework Kernel / Built-ins: READ_ONLY
- production_access: DENY
- destructive_operations: APPROVAL_REQUIRED
- 自动交易、金融账户登录和金融账户凭证保存: DENY

Product / Frontend Baseline Freeze、需求追踪、Baseline Manifest、OPS-DEPLOY-001
publication、额外 baseline guardrail、Architecture Design、Technology Selection、
任何业务/前端/后端/数据库/部署设计与实现均未授权。
不创建 migration、API、采集器、Docker、CI/CD，不访问服务器或金融账户。

## Governance rationale

仅采用原生项目模板、原生身份 helper 和 Built-in INDEX 要求的必需 Skills/Guardrails；
GitHub repository binding guardrail 随明确的仓库绑定启用。
不新增项目自定义扩展，不复制 Framework Kernel、源脚本或历史管理资料。
source_checksum 记录源 manifest.json 的 SHA-256；所有快照文件逐字节核验。
可选 .harness、product 和 deploy 根目录尚未选择或创建。

初始 STATE 为 PROPOSED@revision-0，无 active_work_unit、无 execution slot。
连续性为 SYNC_PENDING；尚无 verified Result、Work Commit 或 Publication Commit。
Bootstrap 验证通过不等于项目授权、Work Unit COMPLETE 或远端 publication。
后续治理工作必须由 GPT 提供独立授权并进入正式门禁。

## Source-of-truth rule

- PROJECT.md 说明项目身份和当前范围。
- CONTROL.json 定义启用的治理配置与 Built-in 快照。
- STATE.json 是唯一当前机器状态及 revision 权威。
