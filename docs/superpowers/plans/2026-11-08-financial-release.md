# Financial Closure Server Release Plan

> **For agentic workers:** Use superpowers:executing-plans. Owner已明确授权本次发布；不重复询问，不重跑全量，不关机。

**Goal:** 将36e9f7f本地已验证金融功能发布到既有非生产IP HTTPS主机，并同步真实项目状态。
**Architecture:** 从现行9206c95d备份入口的完整封签包向前构建，保留ebb9b3b8业务来源/日历/预算；统一七个Python入口到新包，更新现行Caddy静态根。accounts0016–0018一次有界原子迁移，保留个人事实和已知良好备份。
**Tech Stack:** 现有Django/Python/SQLite/Vue及user systemd；不新增云资源、依赖或来源。
**Spec:** docs/implementation/FINANCIAL-CLOSURE-20261108.md；既有金融设计与Owner本次“发布到服务器”。

## Global Constraints

- 固定主机tencent-pam / pamtest，原S/E、来源/作业定义/游标/额度、父2560MiB/160%和既有子进程预算保持。
- Root串行窗口，STOP/未知controller/维护租约存在时不切换；不得重放旧控制器、清理历史失败、创建备份点或执行crypto。
- 数据库新增三表及cashflow既有表约束迁移；旧个人行哈希/计数、既有配置、定义及备份包保持；不录入测试持仓或私人金额。
- 切换前完成精确独立审查；读取/安装图不调用来源，不运行备份/恢复。失败保留证据；迁移后不降级schema或丢弃新事实。

## Review Focus

- 备份新schema不能被旧委托再次覆盖：核对实际子进程装载的结算/金融状态/撤回与PERSONAL合同路径。
- populated cashflow表重建及自引用：迁移前后旧行hash一致、FK/原生守卫存在，失败整批回滚。
- 原调度仍活动时不得迁移：自然drain、短暂停止准入、冻结PID身份保护、独立ExecStopPost解冻/保护路径。
- 现场实际工作区/封签/权限偏差须在停业务前拒绝；不以本地普通样本替代web配额下受限试算验证。
- 部分切换或controller被杀不得继续混用新旧PERSONAL合同；已ARMED失败走原唯一停止路径，不撤回STOP。

### Task 1: 精确候选与迁移/资源局部证明

- [x] 读取最新协调/账本与真实主机，只读确认3服务/5timer、无STOP/在途维护、accounts0015、market0036及现有封签。
- [x] 新建私有控制目录，生成源码/静态/七入口差异和时间有界计划；固定0016–0018精确SQL与合成populated升级证明。
- [x] 限制安装图/迁移/资源探针无外部socket、无真实业务写；迁移 SQL 比对、批次上限与侧车权限现场核对。

### Task 2: 独立精确审查

- [x] 独立审查候选、原生探针、stage/controller/finalizer、SQL写集、资源和失败路径；重要点局部修正，不重跑全量。

### Task 3: 一次发布

- [x] create-only安装已审查文件；先原生图/模型/SQL与backup委托核对，未通过不暂停业务。
- [x] 暂停原四个非expiry timer，自然drain；固定PID冻结准入并停止原核心服务，原expiry保持。
- [x] 原子应用三个迁移、旧个人事实核对；前移七unit与Caddy静态根，重载后按新实际封签启动。
- [x] 验证3服务/5timer、唯一新租约、DB/FK、配置/定义/原月窗与备份入口；本次不手工采集或执行日备份。

### Task 4: 发布后核验与记录

- [x] 实际Owner只读新API/前端解码、匿名403、严格公网TLS及静态SHA；临时试算只读，个人设置缺项保持未知。
- [x] 更新索引模块revision、项目状态与脱敏现场证据；普通Git提交/同步，不改WU/Gate/S/E。
- [x] 释放Root窗口。真实新schema日备份、实际浏览器完整工作流及独立副本仍按原计划独立观察，不凭本次发布完成验收。

实际完成以发布证据为准：前两次探针安全退出，R3/R4接口失败保护后向前修复至64345ce；未运行新crypto或全量。完整浏览器/用户交易和新schema日备份仍单独PENDING。
