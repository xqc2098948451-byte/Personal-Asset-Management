# Project Context Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立可按需读取、可检测过期的项目机器索引和维护约束。
**Architecture:** 紧凑JSON兼容YAML索引＋金融语义文件；stdlib工具生成机械字段并只读校验；根AGENTS/README和独立CI引导使用。
**Tech Stack:** Python3.13标准库、Git、GitHub Actions；无产品依赖。
**Spec:** docs/superpowers/specs/2026-11-08-project-context-design.md

## Global Constraints

- 不重跑全量、不关机；不连接服务器/来源/数据库、不变更冻结基线。
- 根索引和金融文件各最多24KiB；不输出凭据或个人金额。
- Owner已授权直接实施，本计划记录具体做法，不重复请求相同授权。

## Review Focus

- Windows/Linux换行差异不能制造机械摘要过期。
- 不存在/逃逸/符号链接路径、重复JSON键、未知状态应失败。
- 代码变化后只运行generate不能冒充已复核语义；增量检查必须识别未更新模块。
- 发布/验证摘要必须有证据和检查时间，不能从Git HEAD推断运行状态。
- CI浅克隆/缺base不能默默跳过增量检查，check必须只读。

### Task 1: 轻量工具、索引与维护规则

**Files:** Create `ops/project_context.py`, `ops/tests/test_project_context.py`, `PROJECT_CONTEXT.yaml`, `docs/context/finance.yaml`, `AGENTS.md`, `.github/workflows/project-context.yml`; Modify `README.md`, `docs/DEVELOPMENT_STATUS.md`.
**Interfaces:** `generate(root: Path, document: dict) -> dict`只返回新generated；`check(root: Path, document: dict, base: str | None = None) -> list[str]`无写入；CLI generate/check。

- [ ] 先写stdlib unittest，用临时Git仓库覆盖重复键、错误路径/状态、机械过期、LF/CRLF、缺base、base后源变而模块语义未变、生成保留语义。
- [ ] `python -m unittest discover -s ops/tests -p test_project_context.py -v`应因工具缺失失败；保留RED结果。
- [ ] 实现最小工具和内容，generate，运行同一测试应PASS。
- [ ] 建立AGENTS规则/README入口/仅定向CI，更新项目状态。
- [ ] `python ops/project_context.py check`应exit0；`git diff --check`应无错误；确认check无写入。
- [ ] 提交独立变更；一次新上下文审查工具、事实和测试，重要问题以定向测试修复。

### Task 2: 金融后续交接

**Files:** `PROJECT_CONTEXT.yaml`, `docs/context/finance.yaml`, 现有两份金融设计和后续金融实施计划。
**Interfaces:** 模块状态使用DESIGNED/IMPLEMENTED/DEPLOYED/VERIFIED的独立字段，不把草图当实现。

- [ ] 在索引明确金融三个阶段待办及现有代码入口。
- [ ] 按Owner顺序继续实际代码核对和金融实施计划，后续功能每次变更同步更新索引。
