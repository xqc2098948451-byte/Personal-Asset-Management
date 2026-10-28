# WU040 runtime 初审

结论：**FAIL，修复后复审**。这是工程候选及外部 rollout 的初审，不是 WU040 最终完成签署。

- BASE：`11e7ae81a792c2c66a02219b3c27632a2f2cca82`
- HEAD：`9a44603a72e280d7f75d8899d3fd1b41577c4245`
- TREE：`aba9ca390f666c5f677e858954404b16306fe219`

## 阻断

**RUNTIME-01 / P2 — 守卫自身失败未 fail closed。** `ops/server/pam-storage-guard.service.in:10–15` 新增 32MiB、5% CPU、8 tasks、45秒超时，但只有 Python 主动发现预算/测量错误时会停止 Web/Caddy。OOM、启动失败、超时在执行 stop 分支前终止进程，或 logrotate 后置命令失败，都只让 guard 单元失败；运行服务仍可继续。应补充仅停止两个受限测试服务的有界失败路径，并用隔离合成单位验证成功不停止、失败/超时确实停止。当前这是预算外层保护的实际缺口。

## 已核对

10项新增差异、完整 rollout、spec/plan/ledger 已读；原候选 runtime/操作脚本、前端行为变化和测试修复纳入核对。应用树与部署 f52c8b7 相同，为 `27ba971b75e6a88a1ce54e3216b3d9fbee3969e6`；前端树与520dd56相同，为 `8c6735e5d7cf43069b7969834d74af9ece9892e2`。外部 disabled 返回码处理已在所审脚本修正。

提供的 Linux JSON、JUnit、文本回执一致：9a44603，107通过，0失败/错误/跳过。审查者未独立重跑 Linux 测试或操作服务。两个 schema 可解析。git diff --check 仅报历史原始失败日志/XML保留的尾空白，不应为此改写原始证据。

固定两个私有日志/最多3归档与 copytruncate 风险说明合理；非空 checkpoint/pins/prune intent/PRUNING 跨真实进程和 release 根保留；真实运行脚本保持旧配置快照、只读schema预检、原到期时间及静态根，没有添加迁移/GC/来源/业务调度动作。

## 一般问题

未发现额外一般问题。schema 本身不验证所有跨字段语义，最终产物仍需按精确 live backend/frontend/final main 映射复核，不能将 schema 校验当作运行验收。

## 尚未完成的验收

实际 switch/rollback/resume、最终 RC/status/MMA 与集成绑定未进入本次初审。Codex Desktop 实际关闭动作仍为 NOT_PERFORMED；不得据此声称 WU040完成或39/44。Gate1未申报、Gate5仍阻断、Gate8用户专属、Gate9生产未授权。

## Declined to judge

- 真实来源/调度/GC/实际业务备份恢复/生产：明确不在授权范围。
- 实际桌面关闭：必须由Owner执行；结构性证据不能替代。
- 最终RC/status/MMA和main集成：产物及精确集成版本尚未提供，须后续复审。
- 单进程全量及跨段顺序资格：现有证据明示未建立，本审查不升级其结论。

审查全程未修改工作树、index、refs或HEAD，未执行服务动作或创建代理；只写指定外部回执。
