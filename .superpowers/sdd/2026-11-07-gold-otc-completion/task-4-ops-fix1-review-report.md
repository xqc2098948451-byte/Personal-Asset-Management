# Task 4 Ops fix1 限定独立复审

日期：2026-11-08。范围仅为 O1、O2 与本次修复新增的运行边界，不重审未变更旧工具或已独立通过的 SOURCE 修复。

## 结论

| 项目 | 结论 |
| --- | --- |
| O1：初采覆盖长时间全站停服 | **ADDRESSED**：actual 七角色后先启动并验证 web/Caddy，scheduler 仍被隔离，初采/审计后才恢复 scheduler。 |
| O2：STOP 写失败跳过所有保护 | **ADDRESSED**：STOP 持久化与其他保护逐项捕获错误；stop core/timers、stop initial、thaw 不再因前一步失败而被跳过。 |
| fix1 新增 N1：初采 DML fence 阻断原全局来源门控 | **NOT ADDRESSED / Important**：必须修复后再冻结执行。 |
| 规格、质量总判断 | **CHANGES_REQUIRED**；0 Critical、1 新增 Important、0 独立 Minor。 |
| 实际执行批准 | **NOT_REVIEWED / NOT_APPROVED**。本轮没有最终实际 plan/authority/baseline/stage/native 绑定，不能据此批准主机执行。 |

## N1 — 新 fence 禁止正常来源 FIFO/backoff 必需的 SystemSetting 更新

主要位置：`D:/Asset Manage/pam-gold-otc-20261107/publication/initial_dml.py:28`–`:29`；集成位置 `mutation_worker.py:47`–`:51`、`:93`。

实际依赖：`D:/PAMDIV/backend/pam/market/host_admission.py:59`–`:63`、`:93`、`:101`、`:114`；调用入口 `backend/pam/jobs/collection_context.py:41`。

新增 SQLite authorizer 对 jobs_systemsetting 仅允许 INSERT，拒绝 UPDATE。但已批准继续复用的跨进程同源门控正是把 FIFO、next（5.1秒间隔）、until（退避）及 version 存在该表的 collection-host:<host> 行。host_admission._save 对已存在行调用真实 Django row.save(update_fields=['version','value','updated_at'])。

因此，只要 EID/SGE 的 host 行已存在，正常 acquire/send admission 就会被新 fence 拒绝；即使原来没有该行，也会在后续更新时失败。release/defer 同样依赖这条写路径。该问题发生在来源 HTTP 前，不是应被允许的“来源部分失败”。初采 once claim 可能已经消耗；拒绝计数大于零也会令 validate_proof 失败，无法形成合格 initial-result，随后进入控制保护停服。

### 独立最小复现

只在本机进程内使用真实 Django、实际 pam.jobs.models.SystemSetting、内存 SQLite 和实际 pam.market.host_admission._save：

1. 安装 pam.core/pam.jobs，创建真实 SystemSetting 表，插入 collection-host:eid.csrc.gov.cn、version=1。
2. 给真实 Django SQLite handle 安装本次 Fence.authorize。
3. 调用原 _save 更新该来源门控行；未调用 HTTP、wait 或主机适配层。

实测：

```json
{"probe":"REAL_DJANGO_HOST_ADMISSION_SAVE","outcome":"DatabaseError:not authorized","denied":1,"stored_version":1,"source_http":0,"host_operations":0}
```

这不是假模型或源码 grep：真正的 ORM UPDATE 被 SQLite authorizer 拒绝，事务未更新原 version。

### 最小修复边界

让初采进程内的 fence 与已审来源门控写集兼容，允许这两个获准 host 的必要 FIFO/间隔/退避状态更新；继续拒绝个人表、scheduler/definitions/backup 写入，保持 scope/authority/typed activity 的既有约束。不要为通过测试绕开 host_admission、重置旧机会、禁用 authorizer 或全局放宽所有数据库写入。

新增定向验证应覆盖真实 host_admission.acquire/release/defer 对既有 host 行的更新（可使用本地数据库、受控时钟、零 HTTP），以及个人表/trigger 写拒绝仍有效。当前 fresh Django smoke 仅插入 market_public，无法覆盖此生产依赖。

## O1 / O2 具体复核

- `controller.py:45`–`:65`：actual role proof 后先标记 WEB_STARTING，执行 concrete web 启动与证明，再进入 INITIAL；初采/audit 后才调用 scheduler 恢复。
- `contract.py:108`–`:112`：serving 只允许 web/Caddy 活跃；scheduler 与其他角色仍停、lease 仍过期。WEB_STARTING 已加入 final_action 的保护阶段。
- `native_host.py:212`–`:251`：验证 web/Caddy 实际 MainPID/start identity/cmdline/source/manifest/config、原资源及实际静态树/匿名403；后续 start_core 方法只启动 scheduler。没有把正常 initial 50分钟变成全部 core 停机。
- `mutation_worker.py:65`–`:79`：初采使用 serving gate，保留原 ProcessLock、generation、authority、deadline、真实 cgroup/资源检查。去掉初采后全局个人 COUNT 比较，避免把合法 Owner 并发写入归因给初采；但其替代 fence 需先解决 N1。
- `native_host.py:290`–`:308`：STOP 创建失败进入 errors，后续三项保护均独立尝试；并发真实 EEXIST 保留既有 STOP；所有失败汇总为 PROTECTION_FAILURES。
- `controller.py:82`–`:88`：保护错误可记录为 protection_error，未把 STOP 写失败伪报为已持久化；独立 finalizer 仍调用同一修正保护函数。
- `prepare_package.py:18`：新 initial_dml.py 已进入实际控制字节闭包，不依赖临时未封签导入。

## 身份与验证范围

- 新 local-controls-manifest SHA256：`a787c84bd2cc2cc50536c7c14f15752475cdceb1bd3113c296808502f5928f19`，27 个声明文件。
- before/after manifest 计算出的 delta 与 ops-fix1-file-delta.json **完全一致**；9 个变化文件当前 size/SHA 全部匹配，无 mismatch。
- 阅读实现者 RED/GREEN 报告及实际日志尾部：33 passed/45 deselected；Django 适配后 3 passed/18 deselected。这些属于实现者证据，本轮没有声称重跑。
- 本轮仅运行上述 N1 命名疑点的真实 Django/SQLite 最小复现和本地 delta/字节验证；未重跑旧58项或修复34项集合，未修改实现代码。

实际 source hook、最终 plan/authority、fresh baseline/coordination、实际 Linux 图、服务恢复/cgroup 回收、初采 HTTP/解析/入库、Owner wire/TS decoder/TLS、自然估值/下一自然采集/完整备份仍须按原独立阶段验证。无 SSH/网络/来源HTTP、主机 mutation、备份/crypto、恢复、清理、关机或仓库 index/HEAD 写入。

