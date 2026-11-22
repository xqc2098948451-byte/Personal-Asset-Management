# 试运行更新与回退

## 正式发布的交付范围

正式服务器只接收可运行的发布包。包内按清单收录后端程序、前端构建产物、锁定的生产依赖、运行所需的资源和部署入口，以及本次涉及的迁移文件。迁移文件随候选核对，执行按独立的迁移流程安排。发布清单、哈希和回退版本引用随候选登记。

测试代码、测试依赖、合成数据、测试数据库、临时文件、历史演练和验收原件留在 CI、隔离验收环境或经授权的归档位置。生产业务数据、密钥、正式备份与恢复点使用各自的持久目录。

复用现有按角色构建的服务候选和前端 `dist` 构建。测试使用与候选相同的源码提交和依赖锁，在隔离环境完成。上传前逐项核对实际压缩包、外置依赖包和发布清单，凡超出运行范围的文件应从候选中移除并重新生成清单及哈希。整仓打包、复制开发工作区或附带历史演练目录均不属于正式发布流程。

操作机可在离线环境检查已打包的候选。命令使用与 `stage` 相同的检查，读取封存的清单、实际 ZIP 和全部运行依赖 wheel。

```sh
python -B ops/server/quality_release/publish.py verify-artifacts <候选目录> <计划SHA256>
```

`stage` 在申请部署窗口和建立 SSH 连接前自动检查。程序核对成员和哈希，并通过源码路径、文件名和已识别的格式签名检查前端产物及 wheel 中的文件。发现测试目录或模块、测试夹具、演练资料、数据库、嵌套归档、无法读取的压缩包或清单之外的文件时终止，并输出原因。上游 wheel 自带的测试模块同样会触发拦截。涉及更换依赖包时，使用经审核的纯运行 wheel，同步更新依赖锁和哈希，再重新生成候选。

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
python ops/server/quality_release/publish.py --store <操作机管理目录> prepare --base <基线提交> --source <修复提交> --out <候选父目录> --wave service --wheels <已核哈希的Linux-wheel目录>
python ops/server/quality_release/publish.py --store <操作机管理目录> prepare --base <静态站基线提交> --source <修复提交> --out <候选父目录> --wave static --node <node绝对路径> --npm-cli <npm-cli.js绝对路径>
```

`service` 更新 Web、调度、展示快照和盘中行情。`backup` 包含备份入口、依赖和关联观察器，需要与备份负责人共用串行窗口。审核候选目录内的 `plan.json`，重点核对旧哈希、源码和目标角色、依赖锁与解释器、容量预算、前端旧资源和回退版本。原有现场修改通过三方合并保留。冲突必须用现场文件和两个 Git 版本逐项解决。

## 切换、验收和登记

```sh
python ops/server/quality_release/publish.py --store <操作机管理目录> stage <候选目录> <计划SHA256>
python ops/server/quality_release/publish.py --store <操作机管理目录> preflight <候选目录> <计划SHA256> <staged回执SHA256>
python ops/server/quality_release/publish.py --store <操作机管理目录> apply <候选目录> <计划SHA256> <staged回执SHA256>
```

预检与切换以同一份清单和同一份暂存回执为准。每波单独核对协调文件、现场前像、受保护的备份/恢复操作和调度状态。候选解释器放在独立目录，公布前核对包版本、系统 TLS 和角色实际解释器。切换后从新进程回读入口、角色模块、租约、HTTPS 以及静态资源哈希。涉及定投、估值和备份时，再记录该角色自然运行的结果与业务日期。自然轮次待发生时，在交付记录保留其待验状态。

完成切换后，通过相同只读盘点取得新的独立现场清单，再运行以下命令。登记程序交叉校验已应用回执、新现场清单、原版本、候选载荷与目标指纹。把新增的软件差量记录与脱敏发布结果纳入同一分支，随后从干净的远端克隆运行 `verify`。这些记录是下轮更新的起点。

```sh
python -B ops/server/release_baselines.py capture-readback <候选目录> <切换后现场盘点.json>
python -B ops/server/release_baselines.py record <候选目录> <切换后现场盘点.json>
python -B ops/server/release_baselines.py verify
```

若切换结果未知，先用原候选执行 `readback-new` 或 `readback-old` 核实当前状态。确认需要回退时，按同一控制器执行 `rollback <候选目录> <计划SHA256> <staged回执SHA256>`。若已写入新业务事实，控制器会要求单独核对，避免旧代码误读新记录。回退完成后重新盘点，以 `record --rollback` 登记新的实际前像。历史清单和旧回执继续保留。

## 跨版本数据和财务日期迁移

发布会产生新持久化格式时，先用正在值守的备份读取版本对新写入样本做导出、校验和隔离恢复。只有读端已验证能处理该格式，才能启动相应的新写端。若备份窗口由另一负责人持有，可先用保持旧格式的源提交发布独立修复，将新格式写端及其读端作为后续一波。

财务日期纠错迁移 `accounts.0020` 单独排期。执行前取得同一 PostgreSQL 环境的新加密恢复点，在隔离库验证解密、迁移链及守卫。先核对待迁移版本、写入窗口和访问角色，再按现场既有的迁移流程执行，读回 0020 状态与守卫签名。原错误修订继续保留。若已追加过回溯纠正，旧守卫会拒绝逆迁移，应从已验证备份恢复或审查前向修复。11 月 22 日当前发布授权将这步留给后续恢复窗口。

本轮待交接的免迁移源码为 `24f14ace044b9ad737e704bdadd34a4c24498388`。备份窗口先从八角色初始基线 `20ba6fb0` 核对自身最新清单，构建 backup 候选，核对 PERSONAL 和 MARKET 的加密、隔离恢复及冻结估值复算。服务端的下一次增量从已发布源 `33f9a96c` 取到同一免迁移提交。具体角色和解释器仍以新盘点为准。0020 保持独立。
