# Task 4 第五轮无初采网页恢复独立精确审查

审查者：independent-agent:/root/gold_ops_review。时间：2026-11-08 03:38 UTC。

## 结论

规格 PASS；质量 PASS。本轮没有 Critical、Important 或 Minor 发现。批准决定为 **APPROVED_EXACT_GOLD_WEB_RESUME**，仅适用于 actual-ebb9b3b-web-r5 的精确 plan、12 controls 和下列 Root transport；允许实时门禁约束下创建新控制根并恢复既有服务/timers。没有初采、重试初采、重复 admission/migration、产品修改、source/UI/unit 覆盖、控制器 SQL 写、来源 HTTP、backup/crypto 补跑、清理或关机授权。

本轮审查没有主机动作。实际网页、scheduler generation、timer、外部严格 TLS、实际 Owner wire TypeScript decoder 仍待 Root 执行并验证，不能以本批准替代实际 PASS。

## 精确身份

| 对象 | SHA-256 / 身份 |
|---|---|
| plan.json | 2c051a404ef7f91da349ae0dfe53f44685eec97d6435a8235c4c4a1e6157407f |
| before.json | 512c1ec18b5ecf60d71f0fa89c56d9acfe3cefa21e84b92ec1304c44d36106e9 |
| 原 source | ebb9b3b8c6b0e2827a2c84b2b29f1c91dee49dbc |
| 原 manifest | 90a02fe7f26c5e5d97e67b7b5325b5692b2a245f5ce72cf148cf73a18339bfbc |
| transport_web_resume5_exact.py | 266927080a018bf461e2a92a5e0cca5284d52de5db6b2c09274b944c1cfa630f |
| read_web_resume5_actual.py | 91846ce824e4a405a1260de52908a2563df492df4f333e8580bfc12d4a5072bd |
| 原 r4 plan | 6631c00a68d5fc1083ebb05016f42e159a8ae481797add4db14b6d233edddbf9 |
| 当前原 STOP | 00bfe3f77d25abf22efdc6d943e0ce68097256ca6ed62c0749f87b32e9d268f2 |

新控制根：/home/pamtest/pam-wu040/config/trial-v2/gold-funds-ebb9b3b8c6b0-web-r5。新 controller unit：pam-gold-web-resume-ebb9b3b8c6b0-r5.service。source 继续使用 r4 ebb，UI/Caddy 继续使用 2e5/r3；无新 source 根或 UI 根。

实际基线 03:35:51.586125Z：STOP=true、core/普通 timers 停止、expiry active，0036、16 definitions/15 enabled、once=1、Gold revisions=0、DB quick_check=ok/FK=0、无 controller/backup lease。created=03:35:53.365206Z，business=04:05:53.365206Z，audit=04:10:53.365206Z。原 S/E、Gold effective、Gold scope、全部资源和已部署 unit 字节保持不变。

## 审查要点与优势

- **无初采能力的控制闭包。** `web_resume/prepare_package.py:14` 仅封装十个 Python control 加 coordination/timer-baseline；没有 mutation_worker、initial_dml、admission、migration、initial authority。`stage.py:9` 只接受精确新控制根，集合等于 plan/12controls/review/before；拒绝 source/UI/unit payload。`native_host.py` 删除了 initial/pin 安装方法；native_process 删除 freeze/thaw/kill 辅助能力，保留只读 process/lease 身份检查。common/API 探针与已审 r4 原字节一致。
- **旧失败和 spent 事实永久保留。** `contract.py:146` 起检查一次性 typed setting/failed receipt、once 及失败 result、r4 terminal 和成功 startup proofs；实际失败值仍是 1 EID、0 SGE、3863 bytes、0 PDF、results={}。`verify_spent_rows` 在 scheduler 恢复前要求所有这些行完全相同，恢复后允许自然历史追加但全部旧行须原样，三个 Gold settings/once/result 仍严格相等。没有清 once、重写 receipt 或将请求总量说成 0。
- **现有源码和控制证据再次绑定。** stage 和 `native_host.verify_existing_source` 核对原 manifest 全部文件、r4 全 controls 和 authority SHA；六个原终态/审查/启动证明文件逐字绑定。冻结 plan 的 before_units=after_units=实际 r4 after_units，unit_seals 还覆盖 Caddy/timers/expiry/slices。原 Gold config/setting、sqlite_schema/migrations、16 定义、恢复前全部游标和过期 lease 都由物理只读 SQLite 查询核对。
- **网页恢复顺序具体且不依赖初采。** `controller.py:6` 顺序为保护门禁/现 source 核验 → 原 expiry → 精确 STOP 原文件 rename 归档并 fsync → 真正独立 observer guard → proof 持久化 → web/Caddy → 只读 spent metadata audit → 原 scheduler 新 generation/heartbeat/PID/source → Owner API wire → 原 timers。cold_check 在载入 observer 前拒绝任何 pam 预装，实际完整 guard 需 allowed=true，不以旧前缀结果替代当前测量。网页验证实际 PID、manifest、资源、静态字节和匿名403。
- **SQL/HTTP 范围准确。** 控制查询使用 mode=ro/query_only；没有 SQL DML/DDL。cold guard/API 探针保持既有只读/no-network约束。控制器本身只访问本机网页/API验证，不访问来源站点；scheduler 恢复后在原授权下可正常来源 HTTP 与持久化，不能把 `controller_source_http=0` 扩张解释为整机或历史 0 HTTP。
- **失败保护完整。** STOP 持久化、core/普通timer stop、原 expiry 保留分步处理并汇总失败，STOP 写失败不会跳过停止。无初采启动入口，所以不需要新增初采 kill/reap；每次恢复门禁要求旧 initial unit 不活动。独立 finalizer 不依赖业务时窗，未达精确 COMPLETE 则保护；原 STOP 和原 r4 证据不覆盖、不删除。恢复不 freeze 进程。
- **资源和 timer 不放宽。** 父 2560 MiB/160%、collection 1280 MiB/120% 继续核验，web/scheduler PID 和旧 unit 资源保持。expiry 保持原 E。ordinary timers 启动后要求 active；daily 只在精确今日 LastTrigger、原 stamp、原 service timestamp 等无补跑证据吻合时恢复，并读回 next=明日03:10、LastTrigger/service 不变；缺证据则保持 paused/PENDING，不直接 start backup service。
- **传输和只读观察。** 对已审 transport 的差异仅说明、import web_resume 和新 -web-r5 bootstrap 文件名；create-only/private/O_EXCL/字节验证、独立协调封签、禁止重放、systemd 父资源与 ExecStopPost 保持。新 launch unit 与只读 observer 精确一致。observer 只用 systemctl show/journalctl/read-only SQLite，不执行恢复或初采。

## 验证和明确限制

读取实现报告、ROOT-HANDOFF、新控制代码、11项定向测试和 web-resume-green.log（11 passed in 0.36s；初始 RED 8 failed/1 passed）。未重跑旧套件或这11项测试。本轮独立执行本地只读封签/差异/实际 baseline 验证：12controls与冻结原字节相符，spent baseline合同通过，source/UI/Goldscope/S/E/resources/units/旧controls关系严格一致，当前 coordination SHA 匹配。对最终实际文件执行纯 payload/review-binding 验证后 create-only 写 review.json。

旧 initial DML fence 拒绝真实 body_intents._durable_write 的 synchronous=EXTRA 已有本地机制反例；本轮未重新跑该反例、未修复或批准重用已 spent 工具。原 r4 子进程 stderr 未保留，现场原始异常仍不能确证；机制兼容缺陷不应写成捕获到的现场栈。正常 scheduler 不走该 initial fence，r5 控制闭包也不包含它。

本批准不升级初采失败、来源质量、自然 valuation/下一自然 slot、full backup 或 overall UNKNOWN。实际外部严格 TLS 与 wire decoder 仍须独立后验，本机未验证证书的 HTTPS 不等同外部 TLS PASS。没有 SSH、来源网络、主机写入、服务动作、crypto、清理或关机。
