# Task 4 Ops fix2 与实际精确包独立审查

日期：2026-11-08。范围：N1 限定修复、修复新增边界，以及 actual-607bd91-r2 的精确冻结值、source factory/runtime forward delta 和传输入口。没有重新审查未变旧工具或整套 SOURCE。

## 判定

- **N1：ADDRESSED。** 已有来源 FIFO/next/until 状态可通过原 host_admission 更新，同时保留个人域和其他设置的写保护。
- **规格：PASS；质量：PASS（本轮限定范围）。** 没有新增 Critical、Important 或 Minor。
- **精确执行审查：批准本报告所列计划及控制字节，在原全部 live/native/window 门禁下串行 stage、launch、一次受限初采。** 将在该实际包创建 review.json。任何封签/来源/路径/时间/授权变化不在本批准中。
- **不批准结果升级。** 原生七角色实际执行、实际 HTTP/解析/不可变入库、Owner wire/TS decoder/可信 TLS、自然估值、下一自然采集、完整备份仍须真实证据；本报告不将它们标为 PASS，不新增备份/crypto、恢复、清理、关机或期限权限。

## N1 限定复核

`publication/initial_dml.py:32`–`:35` 仅为直接 jobs_systemsetting UPDATE 放行 version/value/updated_at。每连接在设置 authorizer 前安装 TEMP trigger（57–65行），调用 guard 强制：

- 旧 key 为 collection-host:eid.csrc.gov.cn 或 collection-host:www.sge.com.cn；
- 新旧 key 相同；
- version 为整数且严格递增 1。

其他设置行、key/额外列、来自其他 trigger 的设置 UPDATE、个人/scheduler/definitions/backup DML、DDL/ATTACH 仍拒绝；TEMP trigger 不进入主 schema，也不安装到独立 web/Owner 连接。产品 host_admission.acquire/release/defer/_save 没有替换或绕过，因此原 FIFO、5.1秒间隔和退避状态语义保留。初采写入仍有原 authority/once/generation/资源门禁。

已阅读 fix2 新测试及实现者报告：真实 Django + 磁盘 SQLite + 原 acquire/release/defer，两个已有 host 行、旧队列/机会/退避均被覆盖；记录为最终17 passed/19 deselected。本轮未重复运行这17项或此前58/34项。

本轮独立最小复现使用实际 Django SystemSetting 模型、内存 SQLite 和实际 _save：host version7→8成功且 denied=0；随后 gold-otc-v1 scope UPDATE 被拒，version仍为1。输出：

```json
{"probe":"FIX2_REAL_DJANGO_HOST_SAVE_AND_SCOPE_DENY","host_version":8,"scope_version":1,"scope_denied":1,"passed":true,"source_http":0,"host_operations":0}
```

fix2 before/after manifest 的实际 delta 与声明完全相同，仅4文件；4文件当前 size/SHA 一致。新 manifest 为28项，SHA256：
`a7212e5667fd3f19b9473028af12bc6e651d94ff97023453b46e1d1ef66e8d05`。

## 实际冻结身份

包：`D:/Asset Manage/pam-gold-otc-20261107/publication/actual-607bd91-r2`

| 对象 | 精确身份 |
| --- | --- |
| source | 607bd91d371ff669c4eb1c91a87e77c53845372a |
| plan SHA256 | 1e6f68db9b62bbd0259fffca88b30c885b9c4480849a7be0f82d5dfcb14fe4d9 |
| manifest SHA256 | e17b29d53091f217611c413196cdad617656c4e11b063e1e9437447f9e7c7f7e |
| authority SHA256 | e4c6e1d5ee9b25bed7f06eefd6f9abe900334e6a3e0685a87ae845e6d39f8272 |
| runtime delta SHA256 | ca1546d5a6be27253cb7d4b4da2563b6d9aa45cafc21f7525bf8c335b4068d41 |
| prepare_sources.py SHA256 | 1dca814eeeb70a9e60dd6bc4b9756741b377232c6643be9081d19c3db53b496a |
| release_builder.py SHA256 | 74b102eff555bcab8d05ee564b629f46f867bada3ccdb5b9ee978ea9a3e9ade0 |
| transport_gold_exact.py SHA256 | 0713fd5b93e3ba0aa363fb06a53c096dfeefda1cf1decffa4e8f380a4041cde5 |

实测闭包：23 controls、257 source files、41 changed source files、3 UI files 的实际字节与各自冻结值一致；后端41项全部逐文件等于上述 commit 的 git show，未变前驱文件逐字相等。HEAD 与产品工作区状态匹配。UI files 与 plan.ui_build 闭合，frontend tree 为 babe8d637ec5a7659072f3797d1887237860e9b3；采用已存在、同一已提交树的定向构建证据，没有重跑构建。

已将实际 runtime.py 从 sealed V17 runtime + 当前已审 prepare_sources 中精确 RuntimeHooks 在内存重建，逐字相等。21KB文本 diff 的大部分为 FILES 集合；其余只有 V18 kind/root/gold_scope key、resources/scope/setting/model identity 接入。旧 manifest scopes/entries/calendar policy 均相等，原 RC 不被替换。

七个新 unit 文件等于旧文本的精确 release-root/manifest 替换，资源字段不变。实际 Caddy 新 root 指向本次 UI；原 HTTPS/路由/安全配置保留。plan 的 schema/SQL、旧定义静态字段、个人 COUNT 基线、fixed config、resource states、原 S/E 与 before.json 逐项相等。0036 DDL 共7句：新表、4不可变约束 trigger、2索引；后续 native prospective 仍必须重新编译并匹配这7句，不能以本地核对替代主机证明。

## 实际时间、基线和受限活动

- baseline：2026-11-08T02:22:59.502140Z；STOP=false、active BackupLease=false、controllers=0；DB quick_check=ok、foreign_key_errors=0；旧0035、13defs/12enabled。
- 3 core active、普通/expiry 五 timer active、其他角色没有活跃工作；原 backup-check.service 的 failed 状态保留，不据此宣称旧备份已修复。
- 实际父：2684354560 bytes / 1.600000s / TasksMax160；池：1342177280 bytes / 1.200000s / TasksMax160。
- plan/authority created：02:22:56.065142Z；effective/not_before：02:23:01.065142Z。
- authority start_before：03:18:56.065142Z；authority deadline：03:19:56.065142Z。
- business deadline：03:22:56.065142Z；audit deadline：03:27:56.065142Z。
- 原 S：2026-10-29T16:08:51.590327Z；原 E：2026-11-29T16:08:51.590327Z，均不变。

authority 独立于 plan hash；实际43代码与 scope 一致；fees→returns→nav、000307 NAV复用；133 EID/4SGE/256MiB/79PDF/3000s为上限，实际start只捕获一次，并随余下窗口缩短，不从本审查时刻补造过去 start。旧定义/cursor/机会不重置。批准不延长 business/audit 或原E。

本地 coordination 冻结身份为 GOLD_OTC_PUBLICATION_20261108_607bd91，GOLD_OTC_RESERVED、Root active、无 backend/frontend controller；传输前必须仍逐字匹配该已封签 claim。先前因主机快约0.83秒而拒绝的 freeze 未产生本包，该失败不被覆盖或转成成功。本包的真实基线/窗口检查已通过；执行时继续依靠新鲜 live gates，不能复用历史观察替代。

## 传输与原生门禁

已审 transport_gold_exact.py 全文：

- 先核对 plan/review/controls、未过期窗口、精确本地 coordination claim；只支持 stage/launch，无重试/恢复分支。
- stage 的固定 bootstrap 仅在 config/trial-v2 创建 gold-stage-607bd91d371f.py，O_EXCL/O_NOFOLLOW/0600、UID1006、无symlink父路径、script SHA与读回相等；再以 /usr/bin/python3 -I -B 执行同一已封签 stage_entry。
- stage_entry 原有 payload/plan/review封签、before pins、STOP/lease/controller/schema门禁和 source/UI/control create-only 行为仍生效。
- launch 需要成功 stage receipt，经已审 launch_command 构造原父 slice/限额/剩余RuntimeMax/独立ExecStopPost；明确启动同包controller。launch-command.json create-only 与 systemd unit身份限制不允许重复启动同一计划。
- SSH或传输返回不能代替控制器终态；异常/超时不得重放，只能按已有边界只读观察。Root继续监测 controller/finalizer 和精准 unit回收。

controller 在任何业务写前必须通过实际 prospective 七角色/DDL验证，之后仍须真实 actual 七角色和 serving证明再初采。O1/O2 的既有修复字节未改：web/Caddy先恢复，scheduler仍隔离；STOP写失败仍继续所有保护尝试。原生不匹配必须停止，不能用本审查记录跳过门禁。

## 尚未验证的实际结果

本审查没有执行任何主机操作或来源 HTTP。原生 Linux imports/systemd/cgroup、0036落库、实际初采来源覆盖、公开Owner wire解码、外部可信TLS、自然估值、下一合法采集和完整备份全部仍需后续真实回执。批准只覆盖上述已审字节及原权限内的执行，不覆盖来源可用性或其他工作单验收。

