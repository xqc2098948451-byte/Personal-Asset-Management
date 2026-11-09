# 资产工作区发布记录（2026-11-09）

本文件记录实际发布，与[功能实现及本地验证](ASSET-WORKSPACE-REDESIGN-20261109.md)分开。用户授权按最终设计实施并部署；历史报告页面、功能和历史 API 不修改，Windows/Linux 保持开机。

## 已安装的产品版本

- 产品提交：`4d4a5ece94186f9c0aa2dcc4c7db4749837996fd`，已普通推送 `origin/main`。
- 七角色共用发布 manifest：`6fcda1ea2bcdce949915fefcf6cc95d3ee0c0b6255a723360a1a6343ee9b0c52`，282 个受检文件；包含 web、scheduler、guard、monitor、两个备份入口和参考行情入口。
- 静态文件：`index.html`、`assets/index-BHmZW2is.css`、`assets/index-YAZxn-me.js`，对应 SHA256 为 `69eb976a09ffa25d90e06c20b71ce0280bec2116b0ea30fa1321f1b74c443c54`、`5f40c1cbbe33b46222763c60029211b41649a576e91e0201427d0c294806099e`、`64c424b7b7b74268a53d5adcceca282648a8db0be115d0160dcbc5d61603dd6c`。
- 策略 `0006_strategy_benchmark_weights` 已应用，迁移总数 90→91；calculation closure setting 按精确 CAS 从 version 1→2。迁移校验旧事实和历史版本未改，完整性正常、外键错误为 0。

## 原失败与保护记录

R1/R3/R4 在准备阶段原生加载检查退出，R2 在既有目录复用权限检查停止，均未进入产品迁移。各失败、回执及原路径完整保留；未将这些结果改记为发布成功。

R5 操作 `09d7b8e1-2b2e-44ca-bca0-f64b3bac7105` 的 9 项 BEFORE、原子迁移和 7 项真实 AFTER 校验通过，随后 Owner 只读 API 的部署探针发生 `OWNER_EXACT_VALUE` 错误。控制器在 `CORE_STARTING` 进入 `PROTECT_PRESERVE_ALL`，生成 STOP 并暂停服务；原 R5 状态保持 `FAILED_RETAINED`。

只读诊断证明 13 个 Owner API 均返回 200，匿名访问均为 403。误报仅来自债券页和当前策略中 `rebalance.interval_months` 的合法注册整数参数，非金融金额格式问题。修正只作用于部署探针：按实际 `PARAMETER_REGISTRY` 的整数键调用原 `normalize_parameter` 校验完整类型、单位、边界和可空规则；其他金额仍要求有限 Decimal 字符串，布尔、浮点及非法金额不能绕过。

最终修后诊断 `r5-owner-structure-20261109T063513Z.json` 校验实际 schema 91、scope version 2、全部既有 scope 等价加载以及 13 个 API，通过；服务器数据库写入、来源请求、文件写入均为 0，STOP 与既有锁内容、inode、mtime 保持。4 项分类回归和 47 项部署准备测试通过。

## 实际向前恢复与线上验收

2026-11-09 14:53 北京时间，独立受审恢复操作 `5ca89aa7-bd8e-416c-b959-b4e4fc19e24a` 完成。恢复计划 SHA256 为 `27a7281ab86e4621dadccc5bbd51712e80ef43d66d7bab09444fca7e4a3f64aa`，独审回执为 `8581c64338faddf2dcf11ea8cfd199cc8a13fb68816726adf64141293b8cf704`。

- 精确核对已安装源、1000 个 schema 对象、91 条迁移记录和实际 scope version 2；只归档本次 R5 STOP，原字节和 inode 保留。未重复迁移，未改写 bundle、unit 或 Caddy。
- 7 项真实 AFTER 入口及启动前、运行中两组各 13 个 Owner API 通过，匿名均 403。三个核心服务一次事务启动，scheduler 新租约 generation 100 接续，五个原 timer（含 expiry）全部恢复。
- 新恢复操作 `DONE`、`FORWARD_RECOVERY_RUNTIME_VERIFIED`、finalizer `NONE_COMPLETE`，控制器成功退出、PID 为 0；14:59 回读 STOP 为 false，数据库完整性正常、外键错误为 0。原 R5 的 FAILED 及保护回执未修改，不能把两次操作混记为一次无故障发布。
- Windows 公网严格证书和主机名校验通过，18 次只读检查覆盖九个 SPA 页面、三个静态文件及六个匿名 API 边界；静态文件 SHA 与已封签版本相同。没有绕过 TLS。
- 原定 `valuation-risk-refresh` 的 14:58:25 槽自然执行成功，14:58:35 生成新捕获 `BOND_PRESENTATION_V1`：六组期限、市值加权久期贡献及 DV01 风险占比共 8 个结果为 EVALUATED。原捕获不回填；本次没有手动触发估值或来源采集。

最终复合回执逐项绑定原 R5 失败、独立恢复、主机、严格公网检查和自然任务证据；[仓库脱敏回执](../evidence/asset-workspace-release-20261109.json)保存结论和外部证据哈希。恢复逻辑 22 项、部署准备 47 项、独立分类器 4 项及恢复行为 12 项通过；没有重跑全量。

## 保留边界

- 不手动触发采集、估值或新加密备份，不回填旧估值，不改个人账户事实。
- 原 16 个作业定义、15 个启用处理器、资源额度和试运行 S/E 保持；正式进度仍为 40/44，WU042 为 `IN_TRIAL_ACCEPTANCE_PENDING`。
- 本地真实隔离 Django API 浏览器测试与服务器进程内 Owner 只读检查，不替代用户真实 HTTPS 登录及全部业务交互验收。
- 新 schema 自然日加密备份与恢复、既有来源问题和独立备份限制分别保留，不以本次界面发布宣称已解决。
