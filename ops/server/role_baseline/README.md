# 试运行角色软件基线

这组文件记录 2026-11-22 只读盘点所得的八个服务绑定。每个角色以现场入口所绑定的 manifest SHA-256 为准。Git 历史中的源提交只说明构建来源，单独检出该提交会遗漏历次发布叠加的修复。

## 离线复建

使用带有本分支完整祖先历史的 Git 克隆、Python 3.13 和 Git。以下命令都在仓库根目录执行。恢复目标须为新目录，父目录须已存在。

```sh
python ops/server/role_baseline.py verify
python ops/server/role_baseline.py restore /path/to/new-role-baseline
python ops/server/role_baseline.py verify --tree /path/to/new-role-baseline
python -m unittest discover -s ops/tests -p test_role_baseline.py -q
```

`verify` 验证共同 RC 的固定 Git 树、软件成员字节、角色清单封印以及入口之间的依赖。恢复目录保留各自的发布目录名。Linux 复建同时设置并回读现场的软件文件权限，Windows 复建回读文件内容。这里的复验不启动服务、不连接数据库。运行环境、现场私有配置、账号及口令由原环境管理。

| 角色 | 入口 | 已密封成员 |
| --- | --- | ---: |
| web | runtime.py | 353 |
| scheduler | runtime.py | 351 |
| display_snapshots | snapshot_runtime.py | 353 |
| intraday_reference | intraday_runtime.py | 339 |
| monitor | observer_runtime.py | 328 |
| backup | backup_runtime.py | 3 |
| backup_dependency | runtime.py | 351 |
| backup_finish | observer_runtime.py | 328 |

2,406 个角色成员涉及 515 种字节内容。472 种取自本分支可达的 Git 对象，43 种现场 Python 源码只保存一次。部分 Windows 来源文件发布时使用 CRLF，`sources.json` 记录所需换行转换。保留字节的归档使用 `.source` 扩展，历史静态文件使用 gzip。每个成员写出前均以原始 SHA-256 验证。所有角色共用调度清单模板与少量逐角色差异，重建后按原始序列化逐字节校验。

共同 RC 固定于 `a22d7575a3908f5304e69377309f65a754018800`，其中 257 个后端文件已逐项与现场核对。软件恢复范围另含该 RC 的 43 个运维文件、3 个前端文件及原始 RC 清单。旧式 web 调用债券扩展，scheduler 调用 EID 扩展并继续调用 source05 导航扩展。这三个旧扩展也复建各自的软件与清单。

备份入口依赖 `backup_dependency` 的调度包装器，同时核对另一个历史目录中 `backup_runtime.py` 的指纹。这两个位置均保留。早期 `backup-proof` 的 manifest 和 runtime.py 内嵌当次备份实例与修复标识，这两项只保存 SHA-256。共同 RC 的 159 个历史文档与证据（含原始采集响应）也仅保留原清单中的路径和指纹。需要原生启动时，原包装器仍会核验目录中的现场材料；单凭软件复建目录无法完成此项启动检查。当前 Caddy 指向的 UI 同时恢复 15 件静态产物。入口当前引用 JS 和 CSS 各一件，加上入口共三件。另保留 12 个历史哈希资源，供已打开的旧页面继续加载其对应版本。所有文件均校验大小和 SHA-256，当前三件与既有发布回执一致。

## 逐角色生成候选

先在版本库实现修复，再用两个不可变提交定义变更。对每个受影响角色填写源文件、目标成员、角色清单前像和成员前像。以下样例回放已有的两处监控修改，可直接用于本基线的离线演练。

```sh
python ops/server/role_baseline.py candidate ops/server/role_baseline/scheduler-replay.json /path/to/new-candidate
```

`release/` 包含该角色的新清单和全体成员。`receipt.json` 记录角色、原目录、前后两份清单指纹、源提交以及每个修改成员的变更前后指纹；应将它与外部发布流程的复核结果一起留存。工具对每个成员将 Git 前后差异三方合入现场版本；现场独有修改得以保留。前像不符、冲突、语法错误均停止生成候选。

新增模块可将 `old_sha256` 置为 `null`，工具会验证目标角色、共同 RC 与 Git 前像均不存在该文件。需要对共同 RC 中已有模块添加角色覆盖时，填写该 RC 成员 SHA-256。两种情况均要求目标位于角色已有包并与 Git 模块同名。新增包、删除和改变入口时，还需单独审查实际导入顺序、回落来源、外部绑定及联动角色。生成的候选没有现场激活授权；发布后重新盘点才能证明它成为新的在服前像。
