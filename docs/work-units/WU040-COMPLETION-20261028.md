# 当前结论：WU040 已完成

Owner 已按此前约定反馈“验证完毕”，关闭 Codex 后独立浏览器重新登录并读取总览/系统设置的手工项已由 Owner 确认闭合。工程已集成发布，正式完成集合更新为 WU001–WU038 加 WU040，39/44（88.64%）。这是 WU040 的运行环境验收，不是后续正式 Gate8；Gate5 阻断与生产门槛保持。

新[验收证据及来源](WU040-ACCEPTANCE-20261028.md)取代下方历史“手工验收待完成”状态，原工程记录、失败及原始 RC/status 快照不改。

---

# 当前工程交付集成结果（手工验收仍待完成）

工程独立复审[PASS/0](evidence/WU040-COMPLETION-20261028/review-runtime-final.json)，受审Work `905f233eeacf9d6331453739a82fecdd18645d26` 已经普通no-ff merge `063b413c18ab8445718eb623c6b5e97e50c7ea27` 集成本地main；完整tree与Work一致，runtime/source子树等价检查通过。初审发现与修复、真实回退/恢复及所有原始失败仍保留。下方“待最终复审/集成”为候选报告编写时点，当前事实以本段及MMA publication为准。

本次不代签Owner手工动作，**正式仍38/44、WU040未完成**。所需动作只有关闭Codex、独立浏览器重新登录并读取总览/系统设置后反馈。Owner无须提供任何凭据。publication review/远端结果不在编写时预报，实际后续回执位于 `D:/Asset Manage/wu040-completion-20261028/engineering-publication-return.json`。

---

# WU040 工程收尾与手工验收待办

## 当前结论

WU039 Phase 1 满足 WU040 前置的局部修订已在 main `11e7ae81a792c2c66a02219b3c27632a2f2cca82` 发布，Product V10 / Architecture V24 / Plan V21 生效，Frontend V4 不变。本次工程候选已部署并完成下述定向验证，最终独立复审、普通集成及 Owner 手工关闭客户端验收仍须分别记录。

正式完成集合仍为 **WU001–WU038，38/44（86.36%）**。WU040 不因工程可运行而提前计数；全部自身条件关闭后才可以记 WU001–038 加 WU040，39/44。WU039 整体未完成，独立副本未交付，Gate5 仍阻断；正式 Gate1、Gate8 和生产 Gate9 均未申报通过。

## 实际运行与变更

- 测试入口：[https://110.42.240.113](https://110.42.240.113)，保留既定来源 IP 限制、可信免费 IP 证书和续期配置；实际后续续期尚未发生。未新增域名或付费资源，使用原有每月 500GB 套餐。
- 实际后端 release：`74658829b71fdeed86e99e46828a04f54d59b29c`；`backend/pam` tree 为 `27ba971b75e6a88a1ce54e3216b3d9fbee3969e6`，与原部署 `f52c8b7` 完全相同。本轮只补运维配置、验收和交付记录，没有新增业务 schema 或修改应用业务源代码。
- 实际前端静态 release：`520dd56bef85cd7be11b1c1db61d1a3e194efc80`，frontend tree `8c6735e5d7cf43069b7969834d74af9ece9892e2`；实际 dist 三个文件逐字节匹配原受审清单。九页样式、17 个折叠区、75 个策略字段保持已交付版本。
- 两个固定私有运维日志 `data/logs/web.log`、`caddy.log` 使用主机已有 logrotate；1MiB 阈值、最多三份归档、压缩、保留写入描述符。现有存储守卫检查成功后轮转；失败时通过既有到期停止服务关闭 Web/Caddy。不新增业务定时任务、HTTP access 日志或数据清理。
- 四个运行单元总资源上限为 1008MiB / 单 CPU 100%；代码/运行时预算 4GiB，私有数据/配置/秘密预算 2GiB，主机保留至少 10GiB 空间。日志为阈值轮转，copytruncate 有短暂诊断输出丢失窗口；不把它作为业务证据或硬磁盘配额。
- 到期时间保持 **2026-11-04 09:10:56（北京时间）**，Web/Caddy 保持显式启动、未启用开机自启；scheduler 单元未安装、未运行，启用作业、真实来源尝试和运行作业计数均为 0。

## 本轮验证与证据边界

Linux 候选 `9a44603a72e280d7f75d8899d3fd1b41577c4245` 的 390 个包内文件逐项 SHA-256 核验，在已有无默认路由网络命名空间中运行 **107/107 PASS，0 failure/error/skip**。覆盖只读 schema 预检、期限、存储边界、控制脚本、真实日志轮转、非空持久状态跨 release，以及既有 retention / PRUNING 恢复测试。后续 `7465882` 只增加 guard 的 OnFailure 及对应说明；该差异用真实受控停止/恢复验收关闭，不能改写 107 项的原受测提交。

新增合成数据测试创建持久策略、保护引用、已提交批次/非空检查点、PRUNING 和 prune intent；真实 Waitress 进程按旧/new/旧目录启动。所有表行、结构和 body 哈希一致，启动没有自动迁移、恢复、作业执行或清理。真实运行库另按新 release→旧 release→新 release 切换，89 张稳定业务表、结构和 body 哈希均保持基线。

守卫故障验收只临时将其 ExecStart 改为 `/bin/false`，没有真实耗尽内存或磁盘。观察到 guard `Result=exit-code`、状态码 1，既有处理器成功执行，Web/Caddy 均 inactive；删除精确临时覆盖后恢复正常 guard 与可信 HTTPS。没有残留故障覆盖，没有改动 DB、秘密、来源、scheduler 或期限。

与最初 SSH 启动连接断开后，用户 systemd 的 PID/cgroup 保持稳定，新的连接通过真实 HTTPS 完成登录、14 个只读 API、ACL、私有路径隔离及 SQLite 检查。Caddy 因文件 capability 的进程保护，普通用户读取 `/proc/<pid>/cwd`、fd 链接返回 EACCES；证据分别记录该限制、systemd 配置和实际私有日志输出，不伪称读到了受保护路径。

早前整体准备性回归的后端 3470 PASS / 3 Windows 专属 skip、前端 Vitest 311 PASS / Playwright 59 PASS 按原受测版本和等价边界保留，详见[原整体测试报告](OVERALL-TESTS-STATUS-20261028.md)。本轮未重跑全量，也没有把分段结果提升为单进程全量 PASS 或正式 Gate1。

原始失败均保留：缺失日志配置的 RED、首次本地验收 Host 与 ALLOWED_HOSTS 不匹配、一次启动清单写错测试目录导致 exit4/零收集。其后修正仅针对验收工具；实际 Linux 107 项成功回执为独立新文件。

## 交付接口和维护图

[ReleaseCandidateManifest](evidence/WU040-COMPLETION-20261028/ReleaseCandidateManifest.json) 和 [LinuxTestRuntimeStatus](evidence/WU040-COMPLETION-20261028/LinuxTestRuntimeStatus.json) 分别受 `ops/server` 下的两个封闭 JSON schema 约束，绑定实际后端/前端、锁、migration/calculator/adapter/dist/config 哈希、拓扑、版本、期限、健康分层和授权状态。产物不含秘密内容、Cookie 或口令，仅保存在私有配置根和脱敏仓库证据中，不增加公共 API。使用本地校验器验证了这两个 schema 实际使用的全部关键字，不宣称一般 JSON Schema 实现合规。

MMA 人读/机器件新增 `wu040_runtime_completion_reconciliation` 实际运行层，区分代码能力、部署事实、未激活 scheduler/source/backup 和生产计划。候选/source 与未来集成 main 的绑定必须靠实际 merge/tree/blob 结果，不能预报自身 SHA，也不替代 WU044 的 MMA-PREDEPLOY。

包清单记录实际导出/部署字节，并非统一宣称与 Git canonical blob 逐字节相同：390 项中 34 项原字节一致、356 项仅 LF→CRLF 表示差异，归一化后全部绑定同一源码；`ops/server` 明确保留 LF。原 `contracts-validation.json` 的 schema 哈希来自 Windows 工作区 CRLF，原件保留；新增 `contracts-validation-final.json` 绑定 Git/实际部署的 LF schema 字节，并与 RC 内模板哈希一致。两份验证的 schema 语义相同，见 `source-normalization-seal.json`，不将行尾差异当作业务代码变化。

## 唯一待 Owner 执行的手工步骤

WU040 的 Manual validation 明确要求“Codex 关闭后的重新登录”。当前已证明 SSH 断开后独立运行，但 **没有实际关闭 Codex Desktop**，状态保持 `NOT_PERFORMED`。请在本轮交付完成后：

1. 关闭 Codex Desktop，保留服务器运行。
2. 在独立 Edge/Chrome 窗口访问上述 HTTPS 地址，退出后使用现有测试账号重新登录。
3. 查看总览与系统设置，确认页面可读取；重新打开 Codex，反馈登录和页面读取结果。

无需提供口令、Cookie 或令牌。只有取得这项实际结果，并完成独立复审与普通集成，WU040 才能正式计为完成。观察期仍须 Owner 另行确认真实起点；不得从本报告推导两个月已经开始。

## 后续 WU

| WU | 当前状态 | 剩余工作 |
| --- | --- | --- |
| 039 | Phase 1 已集成；整体未完成 | Phase 2 独立副本、真实取回及适用恢复验收；Gate5 阻断保留 |
| 040 | 工程已部署和验证；待最终复审、集成与手工验收 | 本文列明的最终交付与桌面关闭实测 |
| 041 | 准备性测试证据已有；正式未完成 | 完整 RC/冻结功能与前置、79 需求正反例、A–T 映射及正式 Gate1 |
| 042 | 正式未完成 | 同 RC 按序 Gate2–7，各实际操作另需相应授权；Gate5 尚阻断 |
| 043 | 用户可试用；正式 Gate8 未签署 | Gate1–7 有效后由用户本人验收 |
| 044 | 未完成、生产未授权 | 原生产前置、MMA-PREDEPLOY、独立 Gate9 授权 |

[本轮原始证据索引](evidence/WU040-COMPLETION-20261028/evidence-index.json)保留真实受测版本、失败和限制；私有回退快照及登录凭据未纳入仓库。
