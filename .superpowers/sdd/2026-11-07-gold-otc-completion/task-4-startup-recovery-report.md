# Task 4：已准入 WEB_STARTING 恢复实现报告

状态：本地最小修复与定向验证完成；真实新包冻结/独立复审/主机执行仍 PENDING。没有运行 SSH、源 HTTP、crypto、旧控制脚本、迁移或清理；没有修改旧 stage/原回执、产品 backend/frontend、Goldscope 或数据库。

## 根因与证据

1. r3 实际执行已通过 0036 准入及16/15定义，在 web 的第一个 runtime preflight 成功后，第二个独立 observer guard 输出 `{"allowed":false,"reason":"MEASUREMENT_UNAVAILABLE"}`。web ExecStart 尚未开始，Caddy依赖失败，OnFailure/最终保护留下 `SYSTEMD_STOP_REQUESTED\n`。
2. sealed V17 的 observer/backup 是独立入口，不调用 runtime.install。Gold工厂此前只给 runtime.py 加resources/scope/model hooks，未给独立reader加Gold hooks。
3. 已更新的 `fund_product_summary_entry.install_profile_loader` 在profile读取前调用 `gold_scope.load_from_config`。首次guard路径为 `storage_guard.main -> lifetime.validate_lifetime -> wrapped trial_profile.load_trial_profile -> gold_scope.load_from_config -> expected_manifest -> gold_catalog.catalog`。只扩展package.__path__不会改变importlib.resources原BASE loader，Gold JSON落到BASE不存在路径，OSError被guard统一收敛为MEASUREMENT_UNAVAILABLE。
4. Root零网络/禁止写入证据 `actual-2e5bc3c-r3/standalone-gold-resource-diagnostic.json`：真实observer前缀完成后resource_root=null；末端只调用真实gold_scope.load_from_config即得到BASE `/backend/pam/market/data/gold-otc-scope-v1.json` 的FileNotFoundError。此诊断没有调用guard callback，也没有绕过STOP。
5. 原 `standalone-guard-diagnostic.json` 在已有STOP下只捕获 `Test STOP requested.`，是后果证据，不能解释原始失败，也不是PASS。
6. 原七角色预检在observer/backup prefix之前通过 install_native→gold_binding预装Gold resources/scope，因此能通过而独立冷启动失败。这是工厂只更新主入口、证明又预热共享module状态的集成缺口，不需要改产品或降低校验。

## 最小源码工厂修复

外部 `D:/Asset Manage/pam-gold-otc-20261107/release_builder.py` 增加严格锚点转换 `transform_gold_reader`，`prepare_sources.py` 同时转换observer/backup。

两reader均在首次profile消费者之前，独立安装Gold sealed资源、比较manifest精确expected值，并以SQLite `mode=ro / query_only` 加载配置文件且校验现有setting。保留原BASE code seal、profile、lifetime、资源和旧scope验证；没有跳校验、伪造HEALTHY或吞掉新异常。

Root生成新source `ebb9b3b8c6b0e2827a2c84b2b29f1c91dee49dbc`，manifest `90a02fe7f26c5e5d97e67b7b5325b5692b2a245f5ce72cf148cf73a18339bfbc`。Root逐字节比对仅 observer_runtime.py/backup_runtime.py 变化，其他255文件（含runtime.py）与r3相同。Goldscope原字节SHA `682253cf2e6c89297a40a8ba44982122094d2f94f51b7dc273d1f1defd11fae9` 与effective `2026-11-08T02:38:54.429607+00:00` 不变。两reader工厂已另获独立review PASS，见 `task-4-startup-readers-review.md`；不是现场恢复PASS。

## 新受限恢复控制

目录：`D:/Asset Manage/pam-gold-otc-20261107/publication/recovery/`。完整精确操作交接在 `ROOT-HANDOFF.md`。

- 新operation `GOLD_OTC_ADMITTED_RECOVERY_V1` / decision `APPROVED_EXACT_GOLD_RECOVERY`；新authority `PAMGoldAdmittedInitialAuthorityV1`。
- 新authority使用真实新created/start/deadline，不把旧Gold effective重写或回填旧created。绑定旧STOP SHA、旧manifest/plan、现Gold文件SHA、新source/manifest和原S/E。
- 原单操作≤3600秒、audit尾≤300秒；初采仍≤133 EID/4 SGE/256 MiB/79PDF/3000秒、1PDF、5.1秒同源、父2560MiB160%、池1280MiB120%。无续原月窗。
- 工厂冻结新source/control两根，保留现2e5 UI/Caddy。stage验证V18→V18除两reader外所有文件hash相同；无UI写入。
- controller没有admission调用；新mutation_worker仅initial/audit，不包含admit分支；新包不含admission.py或migration_ddl.py。
- 精确baseline绑定完整16定义含cursor、SQLschema/0036、现Goldsetting、旧6回执/控制seals、STOP inode/device/mtime/hash、原lease与资源。恢复前/初采前验证unspent；初采通过原唯一claim，不新增第二套jobs。
- 在STOP仍在时启动经过原字节/S/E验证的原expiry timer；冷reader独立检查通过后，将旧STOP原文件rename保存在新control并fsync，再跑真实七role和完整standalone guard --check-only。
- 四reader role dispatch不再在prefix前运行install_native/gold_binding；backup模型/投影另在冷prefix之后验证。真实七role结果和冷启动结果立即写 `startup-proofs.json`，并进入最终result。
- guard通过后优先启动web/Caddy，实际HTTPS/assets/匿名403后才初采；scheduler保持停至初采audit完成，随后验证新generation。
- daily timer恢复需原bytes、今日LastTrigger、原stamp mtime及backup服务timestamp一致；恢复后next必须明日03:10且服务未启动。前置证据不足记录daily PENDING并维持暂停，不发起crypto。
- 任意失败保护STOP/core/timers/initial，保留原expiry；独立ExecStopPost不受business窗口失效影响。旧stage/回执和个人事实不删除不重置。

Root-only新transport `D:/Asset Manage/pam-gold-otc-20261107/transport_recovery_exact.py` 复制原transport，仅将local contract/launch导入改为recovery目录。没有执行。不能用旧transport，它导入首次准入合同。

## 定向验证原输出

固定解释器：`D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe -X utf8`。按用户指示未跑全量测试或重跑旧大组合。

1. `-m pytest D:/Asset Manage/pam-gold-otc-20261107/test_startup_readers.py -q --tb=short`
   - RED：8 failed；有效scope的cold observer/backup在旧BASE Gold JSON FileNotFound，原输出 `startup-readers-red.log`。
   - GREEN：`8 passed in 2.39s`，`startup-readers-green.log`。两个reader各覆盖有效scope、配置缺失、错版setting、manifest漂移。fixture保留真实module/cold resource读取，平台seal为明示本地seam，不伪称Linuxseal验证。
2. `-m pytest D:/Asset Manage/pam-gold-otc-20261107/publication/test_admitted_recovery.py -q --tb=short`
   - RED：`4 failed, 4 passed`，旧window/initial合同拒绝真实新created (`EFFECTIVE_BOUNDARY`)，新recovery controller缺失；`admitted-recovery-red.log`。
   - 最后GREEN：`18 passed in 1.63s`，`admitted-recovery-green.log`。覆盖真实新authority/反倒填、无admission流程、cold失败保护、4reader无预装、V18 stage仅两根/拒绝runtime漂移、STOP原文保留与异物拒绝、实际ebb候选local freeze/payload验证、daily stamp匹配/不匹配两分支。
   - STOP测试在Windows仅对目录fsync做平台seam，保留真实rename/readback；Linux durability仍现场PENDING。freeze测试的fresh时间是明示本地fixture，不能当新鲜主机baseline。
3. 全部recovery控制与新transport纯compile：`RECOVERY_AND_NEW_TRANSPORT_COMPILE_PASS`。没有执行其主机入口。

## 精确写集与仍PENDING

允许实际写：新source/control目录及本包reservation/state/result/proofs；Root transport create-only stage runner `/home/pamtest/pam-wu040/config/trial-v2/gold-stage-ebb9b3b8c6b0.py`；七原unit的release/manifest pins；原STOP移动至新control审计路径（失败时新保护STOP）；原既有services/timers启停；唯一初采原public-market/typed-setting写集及host配额更新、原受限raw-body/source-collection/tmp路径中的采集证据。初采继续沿已审 `initial_dml.py` 的SQLite隔离：个人、scheduler、jobdefinitions、backup、DDL、ATTACH等写被拒绝。

禁止：迁移/再准入、Goldscope/setting重写、defs/cursors重置、旧stage或旧回执覆写、crypto/backup执行、数据清理、关机、新来源/费用/作业/延长原月窗。UI/Caddy和产品文件不变。

PENDING：Root提供真正新鲜baseline+真实newauthority、冻结并独审新完整包；实际stage/guard/web恢复；初采typed receipt/预算；实际Owner wire decoder与Windows严格TLS；scheduler新fence/timer读回。自然估值、后续自然槽、完整备份仍独立PENDING；旧backup/overall UNKNOWN保留。本报告不声称主机恢复或初采完成。
