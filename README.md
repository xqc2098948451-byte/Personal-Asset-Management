# 项目阅读入口

AI或维护者先读[PROJECT_CONTEXT.yaml](PROJECT_CONTEXT.yaml)和[项目规则](AGENTS.md)，再按模块读取相关代码。金融口径见[finance.yaml](docs/context/finance.yaml)。相关变更必须同步更新摘要/模块revision，并运行`python ops/project_context.py generate`和`python ops/project_context.py check`；后续任务用`--base`核对增量语义复核。此工具离线、stdlib、无产品依赖，不执行全量测试或主机操作。

运行版本、现场状态和采集排期集中在[当前版本与采集窗口](docs/CURRENT_VERSION.md)。历史发布与验收回执见[开发状态](docs/DEVELOPMENT_STATUS.md)。

---

# 2026-10-28 当前工作：WU041/WU042 非生产trial验收与一个月观察

Owner已明确选择非生产试运行口径。治理Work `95e0a7df6afb9e43e369148a2933e96b120bf5c0` 经普通merge `a4bd6570cb8947c357a5220934315f0dd5c0a9d5` 集成，三类独立审查PASS/0，ProductV11/ArchitectureV25/PlanV22发布，FrontendV4保持。**当前仍39/44（WU001–038,WU040），WU041/WU042工程与实际trial验收未完成，一个月尚未起算。**

先补齐release覆盖/runner、真实dispatcher与日期输入、完整停止链、日历月兼容及资源内monitor，再对最终RC执行完整适用自动测试和真实trial验收；成功受审集成后才分别记40/44、41/44且明确TRIAL_PROFILE。正式Gate5仍为BLOCKED_INDEPENDENT_COPY，Gate8用户本人、Gate9生产及MMA-PREDEPLOY原门槛不变。月末无问题不自动完成039/043/044。

一个月从Owner本次预授权的真实验收后准入事件S起算，E=S当地时刻加一日历月；旧WU040截止仍是2026-11-04 09:10:56（北京时间），新profile未部署。现IP/ACL、合成资产、已有准入公开来源、1008MiB/单CPU100%、500GB月套餐/no新增付费保持。每小时线程跟进已建立（pam），准备期只跟进进展，不等同主机monitor已上线。

本publication不预报自身SHA、下一独立publication审查与远端结果，事后回执：`D:/Asset Manage/wu041-wu042-trial-20261028/governance-publication-return.json`。下方旧状态保留其原时点。

---

# 2026-10-28 当前进度：WU040 完成，39/44（88.64%）

Owner 在本对话按既定手工步骤反馈“验证完毕”：关闭 Codex Desktop 后，通过独立浏览器重新登录并读取总览、系统设置。该结果按 **Owner 实测确认**记录；不伪称由 Codex 执行了关闭客户端动作。工程代码已在 main `d62c151a146e9e8e443712721761e299c573c2c2` 集成并远端核验，独立工程/集成审查及本轮只读配置、运行状态核对均通过，WU040 最后一项手工验收现已闭合。

**正式完成集合：WU001–WU038 加 WU040，共39/44（88.64%）。** WU039 仅 Phase1 已集成，独立副本未交付、整体未完成；WU041–044 未完成。WU040 完成只满足其相应技术前置，不自动通过 WU041 或 Gate1–9；Gate5 继续阻断，Gate8 仍须用户本人按原门禁验收，生产未授权。

本次仅追加验收/项目状态和 RC/status 记录，没有业务代码、部署配置、schema 或拓扑变更，没有重跑全量测试。既有107项定向测试及分段全量、前端证据保留原受测版本。实际后端7465882、静态520dd56、原IP/ACL/每月500GB套餐和 **2026-11-04 09:10:56（北京时间）** 到期保持不变；两个月观察期仍未由Owner确认起点。

详见[WU040验收闭合记录](docs/work-units/WU040-ACCEPTANCE-20261028.md)。Product V10 / Architecture V24 / Plan V21 / Frontend V4 不变。当前变更的普通集成和远端结果以事后回执 `D:/Asset Manage/wu040-owner-acceptance-20261028/publication-return.json` 为准；以下旧段保留原时点，不再代表当前待验收状态。

---

# 2026-10-28 当前进度：WU040 工程已集成，手工验收待完成

正式完成 **38/44（86.36%），WU001–WU038**。WU040 的部署、日志、发布/运行接口、维护图和定向工程验收已交付；精确候选 `905f233eeacf9d6331453739a82fecdd18645d26` 经独立审查 PASS/0 后普通 no-ff merge `063b413c18ab8445718eb623c6b5e97e50c7ea27` 集成本地 main，完整 tree 与受审候选相同。

**WU040 尚不计完成：只缺 Owner 实际关闭 Codex Desktop 后，在独立浏览器重新登录并确认总览、系统设置可读取。** SSH 断开后的独立登录已实测，但不会替代这项合同手工动作。收到实际结果并闭合交付记录后，才可计为39/44（WU001–038加WU040）。WU039整体未完成、Gate5阻断、正式Gate1/8/9未通过，生产未授权。

本轮 Linux 定向107/107通过；实际升级/回退/恢复保留89张稳定表、结构和body；守卫失败停止/恢复通过，最终工程复审无剩余阻断。实际后端7465882、前端520dd56；当前 main 与部署源码的 backend/frontend/ops 子树一致，部署路径未伪称改为本地main。此前分段回归/前端证据按真实版本保留，本轮未重跑全量。

测试入口 [https://110.42.240.113](https://110.42.240.113) 保持既定来源限制、免费可信证书、原每月500GB套餐；到期仍为 **2026-11-04 09:10:56（北京时间）**。Product V10 / Architecture V24 / Plan V21 / Frontend V4 不变，观察期起点未由Owner确认。

详见[WU040工程交付报告](docs/work-units/WU040-COMPLETION-20261028.md)。本次publication不预报自身SHA、后续独立publication审查或远端推送结果；事后回执保存在 `D:/Asset Manage/wu040-completion-20261028/engineering-publication-return.json`。下方条目保留其原发布时点。

---

# 2026-10-28 WU040 工程已部署验证 — 待最终集成与 Owner 手工验收

正式进度 **38/44（86.36%），WU001–WU038 已完成**。WU040 前置修订已发布（Product V10 / Architecture V24 / Plan V21；Frontend V4），工程收尾候选已部署，但不能提前计为完成。

本轮 Linux 定向107/107通过；补齐固定私有日志轮转、RC/status接口和实际MMA映射，完成非空持久状态跨release、真实部署升级/回退及守卫失败停止/恢复核验，89张稳定表/结构/body不变。当前测试入口 [https://110.42.240.113](https://110.42.240.113) 保持原来源限制和2026-11-04 09:10:56（北京时间）到期。

剩余 Owner 动作为：实际关闭 Codex Desktop，在独立浏览器退出并重新登录、检查总览和系统设置，然后反馈结果。该动作目前 NOT_PERFORMED；最终独立复审/普通集成也须另有真实回执。全部关闭后才可计39/44（完成集合为WU001–038加WU040）。WU039整体未完成、Gate5阻断、正式Gate1/8/9未通过，生产未授权。

工程和证据详见[WU040收尾报告](docs/work-units/WU040-COMPLETION-20261028.md)。以下旧条目保留原发布时点。

---

# 2026-10-28 当前治理与实施入口

已发布政策为Product V10 / Architecture V24 / Plan V21，Frontend V4不变；本地正式发布、远端核验待完成。按Owner最新决定，已受审集成的WU039 Phase1可满足WU040前置，当前工程验收和集成仍待收口，进度仍38/44。WU040真实完成后才更新为39/44；WU039整体、Gate5独立副本、完整RC自动化、用户验收及正式生产门槛不因此通过。详见[开发状态](docs/DEVELOPMENT_STATUS.md)和三份manifest。

下方README为此前历史入口，旧版本/来源/未实施文字保留其原时点，当前事实以上方和开发状态最新段为准。

---

# Personal-Asset-Management

个人资产状态看板、风险诊断和再平衡检查系统。当前正式完成 **WU001–WU038，38/44（86.36%）**；Product V9 / Architecture V23 / Implementation Plan V20 / Frontend V4 为已发布基线。

- 已集成能力：登录与安全、资产事实/版本/审计、策略配置、估值与风险/目标/再平衡、基金与债券数据适配、调度与保留机制、历史快照/报告/更正，以及总览、股票、债券、黄金、现金、策略、风险、历史、设置九个页面。代码能力已实现不表示当前试用环境已启用真实来源或调度。
- WU039 Phase 1 本地备份/隔离恢复代码已集成 main 并远端发布；独立副本未交付，WU039 整体与 Gate5 尚未完成。
- [受限浏览器测试版](https://110.42.240.113)已运行，后端 `f52c8b7`、前端 `520dd56`；候选尚未集成 main。页面风格与 17 个折叠分组已更新，信息和策略字段保留。
- 本轮前端 **311 项 Vitest + 59 项 Playwright** 全部通过，类型检查/lint/build 通过；后端全 **3473 项现有用例已核对覆盖：3470 通过、3 项 Windows 专属跳过并已另行补测通过**。采用分段、精确等价继承和定向重验，单进程全量 PASS 未建立。正式 Gate1–9 尚未由本轮申报通过，生产未授权。
- 测试环境使用合成数据，限制来源 IP，scheduler 和真实采集未启用；自动到期为 **2026-11-04 09:10:56（北京时间）**。
- 最新 WU039–044 状态和剩余工作见 [开发状态](docs/DEVELOPMENT_STATUS.md)，完整结果与覆盖边界见 [本轮整体测试报告](docs/work-units/OVERALL-TESTS-STATUS-20261028.md)。
- 治理方式为 [MANUAL_GIT_GOVERNANCE](docs/PROJECT_GOVERNANCE.md)；`.gpt-codex/**` 仅保留为归档审计证据。冻结文件清单见 [Product](docs/BASELINE_MANIFEST.md)、[Architecture](docs/architecture/ARCHITECTURE_MANIFEST.md)、[Implementation](docs/implementation/IMPLEMENTATION_MANIFEST.md)。

## 投资研究知识库

长期投资思想、AI 产业周期、资本周期与风险监测框架：

- [独立投资研究知识库与治理边界](./docs/INVESTMENT_RESEARCH.md)

研究已迁移至独立私有仓库 `xqc2098948451-byte/Investment-Research-Knowledge-Base`，角色为 `EVOLVING_RESEARCH_KNOWLEDGE_BASE`，不属于 `PRODUCT_BASELINE_V1`，不是产品需求权威或应用 runtime dependency。研究可独立演进；转为产品规则须经明确 Owner decision 和适用 BCR / ACR / IPCR。

2026-10-14的历史来源评估见[当时执行返回包](docs/work-units/SOURCE-USER-ALIGNMENT-RETURN-20261014.md)；其中NOT_PASS仅代表当时结论，当前实施与准入状态以[开发状态](docs/DEVELOPMENT_STATUS.md)最新段为准。
