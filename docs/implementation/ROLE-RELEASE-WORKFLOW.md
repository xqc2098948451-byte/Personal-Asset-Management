# 试运行更新与回退

> 此页保留试运行的发布流程。现行正式发布、回退和验活步骤见[维护与发布交接](../AI_HANDOFF.md)及[正式运行手册](../../ops/server/formal/README.md)。

## 确定本次从哪里更新

每次更新从完整 Git 克隆开独立分支。先找包含最近一次现场登记提交的远端分支。PR #5 合并前使用 `origin/codex/quality-alignment-20261122`；合并后确认 `origin/main` 已包含登记提交，再切回主分支作为起点。记录 GitHub 主分支提交、本次源提交、在服各角色的清单和解释器、Caddy 静态目录。11 月 22 日初始基线见 [角色基线](../../ops/server/role_baseline/README.md)。仓库内保留软件和材料指纹，操作机保管 SSH 身份、发布协调文件、私有配置与现场回执。

```sh
git fetch origin
git branch -r --contains <最近一次现场登记提交>
git switch -c codex/<topic> <包含该登记提交的远端分支>
python -B ops/server/release_baselines.py verify
python -B ops/server/role_baseline.py verify
```

第一条校验回放历次已发布的软件变更，最后一条校验最初建档的角色。如需独立复验，在干净克隆运行 `python -B ops/server/release_baselines.py restore <新目录>`，再用 `verify --tree <新目录>` 逐文件核对。用 SSH 的已登记主机身份执行随仓的 `ops/server/quality_release/inventory.py`，将 JSON 原样保存到仓库外。比对八个角色的实际入口、清单哈希、单元绑定和前端全部成员。快照目录有三个进程，共享一个软件角色；备份入口、引用的依赖、收尾进程分别核对。发现其他窗口已发布，就先登记该次可复建版本，再基于新的前像打包。

## 开发和验证

1. 从接口或任务入口复现问题。写入类测试用隔离账户和数据库。旧冻结输入继续走生成时的规则，新口径记录在新批次。
2. 用路径差异选择受影响角色、前端、依赖锁和定向测试。新增逻辑要检查后台任务、重放、备份与恢复的导入路径。涉及迁移时单独演练前进、兼容与回退条件，并取得可恢复的数据库备份。
3. 更新模块索引与金融规则。执行 `python ops/project_context.py generate`、`python ops/project_context.py check` 及 `python ops/project_context.py check --base <开始提交>`。把验证提交推送到 GitHub，在拉取请求记录 Actions 的实际结果。
4. 锁定完整的两个 Git 提交。分波发布须使用各波自身的实际来源提交。可从同一个变更依次发布服务和静态站，最后合并已验证的业务提交、清单和回执。

## 准备候选

操作机运行随仓的 `ops/server/quality_release/publish.py`。管理目录、当前解释器清单、wheelhouse 和候选均放在工作区外。`--mapping` 支持经审查的逐模块目标角色映射。前端构建使用锁定的 Node、npm 和两个随源码版本固定的构建输入。

```sh
python ops/server/quality_release/publish.py --store <操作机管理目录> readiness
python ops/server/quality_release/publish.py --store <操作机管理目录> readiness --migration
```

在预约切换窗口前运行只读检查。普通波次检查现役代码、私有空间以及磁盘底线。迁移波次另外读取服务器原生回执，确认当期包、两份密文和快照与已验证恢复相符。已有发布要求规定最早快照时，通过 `--not-before` 传入带时区的时间。已有空间预算时，通过 `--reserve-bytes` 查看私有配额和磁盘底线能否容纳该预留量。容量或恢复未就绪时命令输出原因并返回非零状态。暂存仍按实际候选包核对容量，迁移控制器在写入前重新核实恢复点。

PostgreSQL 日备按实际磁盘余量预留写入峰值，并为业务私有空间和物理磁盘保留各自的保护。个人恢复点和行情包取消固定份数门槛，监控按实际数量显示个人恢复点。新行情包通过隔离恢复并发布后按既有规则退役上一代。历史 SQLite 封签沿用生成时的检查规则。 [磁盘核算与独立守卫切换](POSTGRESQL-BACKUP-DISK-BUDGET-20261124.md)

```sh
python ops/server/quality_release/publish.py --store <操作机管理目录> prepare --base <基线提交> --source <修复提交> --out <候选父目录> --wave service --wheels <已核哈希的Linux-wheel目录>
python ops/server/quality_release/publish.py --store <操作机管理目录> prepare --base <静态站基线提交> --source <修复提交> --out <候选父目录> --wave static --node <node绝对路径> --npm-cli <npm-cli.js绝对路径>
```

`service` 更新 Web、调度、展示快照和盘中行情。`backup` 包含备份入口、依赖和关联观察器，需要与备份负责人共用串行窗口。审核候选目录内的 `plan.json`，重点核对旧哈希、源码和目标角色、依赖锁与解释器、容量预算、前端旧资源和回退版本。原有现场修改通过三方合并保留。冲突必须用现场文件和两个 Git 版本逐项解决。

## 切换、验收和登记

常规候选审阅完成后，可用一条命令执行阶段切换与登记。

```sh
python ops/server/quality_release/publish.py --store <操作机管理目录> rollout <候选目录> <计划SHA256>
```

发布成功后，结果给出新增或复用的角色账本记录名。独立现场盘点保存为候选目录的 `inventory-applied.json`。静态波次切换 Caddy 资源，调度继续运行。调度波次在允许窗口内用实际作业、进程和租约确认可切换，窗口外只检查时间和停止保护。控制器可识别启动中的监控和盘中任务，切换前仍会等待它们结束。

切换结果未知时，可重跑同一条 `rollout`。控制器先验证新版现场状态，核验通过后继续登记。若新版回读失败，按下面的原有读回与回退流程诊断。切换后保留发布窗口直到独立盘点和账本登记完成。已应用的候选重新登记时会重新取得现场盘点，并校验已有记录。数据库迁移继续走对应的受审迁移入口。

需要分步检查时可使用以下命令。

```sh
python ops/server/quality_release/publish.py --store <操作机管理目录> stage <候选目录> <计划SHA256>
python ops/server/quality_release/publish.py --store <操作机管理目录> preflight <候选目录> <计划SHA256> <staged回执SHA256>
python ops/server/quality_release/publish.py --store <操作机管理目录> apply <候选目录> <计划SHA256> <staged回执SHA256>
```

预检与切换以同一份清单和同一份暂存回执为准。每波单独核对协调文件、现场前像、受保护的备份/恢复操作和调度状态。候选解释器放在独立目录，公布前核对包版本、系统 TLS 和角色实际解释器。切换后从新进程回读入口、角色模块、租约、HTTPS 以及静态资源哈希。涉及定投、估值和备份时，再记录该角色自然运行的结果与业务日期。自然轮次待发生时，在交付记录保留其待验状态。

分步切换后，通过相同只读盘点取得新的独立现场清单，再运行以下命令。登记程序交叉校验已应用回执、新现场清单、原版本、候选载荷与目标指纹。把新增的软件差量记录与脱敏发布结果纳入同一分支，随后从干净的远端克隆运行 `verify`。这些记录是下轮更新的起点。

```sh
python -B ops/server/release_baselines.py capture-readback <候选目录> <切换后现场盘点.json>
python -B ops/server/release_baselines.py record <候选目录> <切换后现场盘点.json>
python -B ops/server/release_baselines.py verify
```

若切换结果未知，先用原候选执行 `readback-new` 或 `readback-old` 核实当前状态。确认需要回退时，按同一控制器执行 `rollback <候选目录> <计划SHA256> <staged回执SHA256>`。若已写入新业务事实，控制器会要求单独核对，避免旧代码误读新记录。回退完成后重新盘点，以 `record --rollback` 登记新的实际前像。历史清单和旧回执继续保留。

## 跨版本数据和财务日期迁移

发布会产生新持久化格式时，先用正在值守的备份读取版本对新写入样本做导出、校验和隔离恢复。只有读端已验证能处理该格式，才能启动相应的新写端。若备份窗口由另一负责人持有，可先用保持旧格式的源提交发布独立修复，将新格式写端及其读端作为后续一波。

账户 0019→0021 使用单独的受审波次。角色账本登记核对暂存 0019/93 与现场 0021/95 的两份回执，守卫均为 691 项。仅按精确指纹认可 0020、0021 和守卫资源，复建候选角色清单后再登记。其余改动按原常规发布校验。

升级前取得同一 PostgreSQL 环境的原生加密恢复点，核对个人与组合恢复回执都绑定当前备份。迁移窗口按现役 systemd 依赖停止 HTTPS、写端与定时器，保留 PostgreSQL 和存储守卫。如果监控轮次覆盖窗口，可提前暂缓监控定时器，等待已启动的检查结束，再用原条件确认可切换。迁移前退出时恢复该定时器。0020 和 0021 在同一事务内执行并分别校验，先回读迁移与备份角色再启用写端。恢复时同时启动 Web 和 Caddy，先核验 HTTPS，再恢复调度与定时器。若结果不明，按实际迁移状态恢复服务。已提交的新版本走前向验证；仍是旧版本时恢复旧端。已追加回溯纠正时，旧守卫会拒绝逆迁移。此时应审查前向修复或验证备份恢复。最后重新盘点后端角色，再绑定静态包并登记现场回执。

这轮完成后，从已登记账户 0021 和静态站回执的 `origin/main` 开新分支。下一次含数据格式变更的更新仍需验证恢复端能够处理新写入，再按备份、服务、静态各自的现场前像分波发布。
