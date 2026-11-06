# 2026-11-06 日备份兼容修复与服务恢复

11月6日03:10（北京时间）日备份校验拒绝上一份良好备份，经既定保护路径停止应用；主机一直可通过SSH访问，并未关机。原因是新增基金费率审计表后，校验器要求旧schema0026包也提供schema0027才引入的审计字段。失败发生在创建新备份点之前，旧良好包、原失败和STOP均保留。

## 变更

- `split_market._validate_projection` 按备份包记录的可信迁移前缀确定审计库存。旧包不要求未来审计字段；当前包不能省略当前字段。既有迁移、快照表、哈希、原文与语义校验保持。
- 原生运行source `2b17ac269f628020cf63115e228161b45241ec42` / manifest `011b842b7ca094a4e425edc38556f8f328104bcdea038cb983d2aafb5375ab07`，129文件中只改一份业务模块，六个既有入口前移。UI `239bf3b` 与Caddy配置 `90f2d7c9…` 不变，无迁移、来源/频率/预算/费用扩展。
- 已核对58份额实际费率接口：其中25个明确A类份额的销售服务费全部为0%。`160213`在已确认资料中为未标A/C的单一份额，原文为`---`，继续保留UNKNOWN/null，不擅自改写原始证据。

## 实际恢复和保留的中断

08:27先恢复原版本网页。随后只读诊断在live SQLite读事务中执行耗时文件验证，调度器08:29出现`DB_LOCKED`退出；长读锁是有代码依据的诱因，不能把这段时间计为正常调度。诊断改用分批复制至内存后立即关闭live连接，再做长验证；实际复制0.308秒，无磁盘快照、业务写入或crypto。

新修复版本的旧包真实校验通过。两个前置诊断分别因误拦PDF子进程管道写入、未处理可选`personal_check=None`而拒绝，未进入部署；原失败保留。最终只读证明通过既有良好包、既有恢复证明和当前含58份费率的投影，未创建新包或执行恢复。

首次发布后，验收脚本冻结整个`SystemSetting`表，误把自然SOURCE01预算v35→36视为配置变化，于09:04触发保护停服。将该预算替换为既有前态可还原精确冻结总hash，证实其余设置未发生本次差异。修正验收脚本后，只排除四个既有来源预算、两个固定host退避键及规范UUID的逐run资料库存审计，其他设置增删改仍严格拒绝。

**09:12:48限定恢复成功，generation66推进、原三服务/四定时器运行、STOP解除。09:18:33正常排期估值SUCCEEDED。** 原SOURCE01中断由原scheduler fencing标记`INTERRUPTED`，预算债务、原队列和checkpoint保留；控制器未直接改写这些记录。恢复后的六次有界采样均为三服务active、租约有效、STOPfalse，未手工派发估值。停服时间计入原月窗。

## 验证与限制

- 24项相关后端回归通过；诊断管道守卫2项、动态/静态设置守卫13项通过。原失败结果保留，未重跑全量测试。
- 原良好包及当前投影只读实证通过；这不是一次新的加密或恢复验收。
- 62个Owner内部DTO读取200，包括全部58份额费率；公网8页面、存活、两静态资源及两匿名403共13项严格TLS/哈希核验通过。真实浏览器登录完整流程未新增验收结论。
- 09:18:13独立监测数据库OK、完整性PASSED、租约CURRENT；**备份UNKNOWN、整体UNKNOWN继续保留**。DB quick_check=ok、外键错误0。
- 今日失败日备份未重跑、未新增crypto或备份点。下一次原定日备份计划为11月7日03:10北京时间，须以实际结果判断；既有良好本地包不能替代独立副本。
- 原SOURCE05超时、来源自然周期/新公告验证、真实完整浏览器交互、weekly封签HOLD和正式验收缺口继续保留，不因HTTP200或作业包装器SUCCEEDED宣称来源已成功更新。

正式仍40/44，WU042 `IN_TRIAL_ACCEPTANCE_PENDING`。原S=`2026-10-29T16:08:51.590327Z`、E=`2026-11-29T16:08:51.590327Z`不变；不通过正式Gate5/8/9，不完成WU039/043/044，不关机或延长试运行。

私有脱敏证据：`D:/Asset Manage/pam-outage-fee-class-20261106` 下的 `projection-diagnostic.json`、`a-class-fee-verification.json`、`targeted-green-verified.txt`、`fix-r3/graph-result.json`、`fix-r4/settings-diagnostic.json`、`settings-recovery/deploy-result.json`、`settings-recovery/host-final.json`、`settings-recovery/public-final.json`、`runtime-observation.json`、`actual-integration-review.json`。所有旧controller、初采、离线发布和恢复入口均不得重放；后续以最新CURRENT文件及实际新回执为准。
