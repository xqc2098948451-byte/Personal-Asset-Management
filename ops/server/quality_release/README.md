# 试运行增量发布

从已匹配试运行现场的基线提交，取到本次已审提交的产品差异。已有角色分别保留自己的覆盖文件和加载器。每波先取得现场八角色、所有单元及 drop-in、保护、Caddy 和静态资源清单，本地重建每个目标角色，记录最终清单 SHA-256。已导入的部署基线由 `ops/server/release_baselines.py` 读取。

PowerShell 示例在仓库根目录执行。把 `$base` 和 `$source` 设置为受审的完整 Git 提交，`$out` 设置在本地私有目录。默认现场协调目录为 `D:/Asset Manage/pam-parallel-deployment-20261101`，SSH 从当前用户配置读取 `tencent-pam` 别名，可用 `PAM_TRIAL_SSH_ALIAS` 指定已审的别名。

```powershell
$publisher = 'ops/server/quality_release/publish.py'
$tools = Join-Path $env:LOCALAPPDATA 'npm-cache/_npx'
$node = Join-Path $tools '387698761821791d/node_modules/node/bin/node.exe'
$npm = Join-Path $tools '81d468605400e209/node_modules/npm/bin/npm-cli.js'
$p = python -B $publisher prepare --base $base --source $source --out $out --wave static --node $node --npm-cli $npm | ConvertFrom-Json
if ($LASTEXITCODE) { throw '候选构建失败' }
```

`service` 包含 Web、调度、三个共享展示角色的单元以及盘中引用。三个展示单元共用同一份角色清单。`backup` 包含包装器、重放依赖、完成入口和独立监控。`static` 只切换 Caddy。可用 `all` 构建联合候选。审阅本地 `plan.json` 的 placements、patches、targets、静态清单和 source/base。新增共享文件进入原角色封签。现有红利指数元数据 `market/data/dividend-benchmarks-v1.json` 可与校验它的程序一起更新，候选读取器会核对角色路径和内容指纹。原位删除、迁移、其他非 Python 资源以及缺少共同基包和角色前像的文件需要独立核对。若其他窗口改动目标角色，先按实际发布回执更新基线，再重新构建。

```powershell
$r = python -B $publisher stage $p.path $p.seal | ConvertFrom-Json
if ($LASTEXITCODE) { throw '暂存或原生探针失败' }
python -B $publisher preflight $p.path $p.seal $r.staged_sha256
if ($LASTEXITCODE) { throw '现场候选验证失败' }
python -B $publisher apply $p.path $p.seal $r.staged_sha256
if ($LASTEXITCODE) { throw '切换结果须读回' }
```

本地过程锁、协调记录 CAS 和主机发布锁串行保护各阶段。主机阶段复查保护标记、试运行期限和原映像，调度切换等待空闲工作进程、有效租约、定时备份间隔和原有调度间隙。预检没有业务写请求。候选代码通过独立进程验证原生入口，PostgreSQL 会话强制只读。静态资源保留旧页面仍可能引用的指纹文件，实际切换后按字节检查 HTTPS 资源、健康和匿名 API 边界。自然任务及加密恢复另行据其回执验收。

发生断连时保留协调窗口。切换阶段用同一 seal 与 staged SHA 执行 `readback-new` 或 `readback-old`，取得整套状态后释放。需要回退时用 `rollback` 及相同两个 SHA，按精确前像恢复。调度的新租约已写作业事实时，工具阻止盲目回退。若仅在 stage 或 preflight 阶段中断，`release-stage <path> <seal>` 在主机锁内逐项确认原状态后释放窗口，适用于尚无 staged 回执的情况。实际业务启动、运行中指纹、PG 日备和异机恢复分别留证。

## 解释器变更

以受审 source 中的 `backend/requirements-postgresql.lock` 及其引入的应用锁，准备 Linux x86-64 CPython 3.13 官方 wheels，再给 service 或 backup 波次传入 `--wheels <目录>`。只有该参数会构建并绑定新解释器。每个发行包只接受锁内一个精确版本和哈希。一个准备方式如下。

```powershell
python -m pip --isolated download --index-url https://pypi.org/simple --no-deps --only-binary=:all: --require-hashes --implementation cp --python-version 3.13 --platform manylinux_2_28_x86_64 --platform manylinux_2_17_x86_64 --platform manylinux2014_x86_64 --abi cp313 --abi abi3 --abi none -r backend/requirements-postgresql.lock -d $wheels
$p = python -B $publisher prepare --base $base --source $source --out $out --wave service --wheels $wheels | ConvertFrom-Json
```

静态波次只取 Git 的前端差异，仍对照八个运行角色、协调记录及全部已发布静态文件。后端波次从每个角色的实际单元读取解释器路径，核对环境树、Python 版本、解释器及 pip 引导 wheel 的哈希、已安装分发集。初次接管证据在 `initial_environment.json`。后续更新使用上轮部署的环境签名和协调回执。变动应用锁或 PG 锁时必须提供 wheelhouse。若已登记的环境锁与 Git 起点或已安装的目标均有差异，应以现场部署的提交为起点合并本轮锁变更。

暂存先核对代码、私有及磁盘空间。使用现役角色的解释器创建新的独立目录，通过已核验的标准库 ensurepip wheel 将生产锁离线安装到候选。首次接管时，原环境含 31 个分发包，独立生产环境按 PG 和应用锁安装 24 个。经 `pip check`、完整分发集、psycopg binary、CA 与 HTTPS 握手核验后，签名随部署回执登记。备份子进程和盘中单元固定路径同步重封。回退恢复原单元及解释器绑定。用 `inspect-venv --path <解释器目录>` 取得环境前像。

纯离线演练可以提供含每一角色 `venv` 路径的 `--inventory`、完整的 `--venv-preimage` 及匹配的本地协调记录。一波涉及多个环境时，前像文件是各路径读回对象的 JSON 数组。现场信息会在 stage、preflight、apply 和读回时复核。定向回归命令为 `python -m unittest discover -s ops/tests -p test_quality_release.py -v`。
