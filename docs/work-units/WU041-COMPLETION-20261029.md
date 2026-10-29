# WU041 — trial-profile 完成记录（2026-10-29）

WU041 已按 `NON_PRODUCTION_ONE_MONTH_TRIAL_V1` 完成，状态 `INTEGRATED_COMPLETE_TRIAL_PROFILE`。完成集合 **WU001–WU038,WU040–WU041，40/44（90.91%）**。依据已发布 UDR-011/BCR-011/ACR-024/IPCR-021；Product V11 / Architecture V25 / Plan V22 / Frontend V4、79需求/44WU/100直接边保持。

## 实际资格、评审与工程集成

受测 source `feeccbd05abd3bd9e07c94e6c157a025b12b6048`，tree `855de0b773215a822f6dfc4985e5137e272b6591`；本次唯一 execution `cf0ecafd-3cda-4e92-8cf0-0310c54c16d0`。operation 为2026-10-28 21:04:12Z至23:41:21Z（Asia/Shanghai为2026-10-29 05:04:12至07:41:21）。最终报告 `TRIAL_AUTOMATED_TESTS_PASS`，backend/typecheck/lint/build/Vitest/Playwright六条完整命令均exit0、signal=null、timeout=false。

| 套件 | 精确收集 | PASS | 允许的Linux例外 |
| --- | ---: | ---: | ---: |
| Backend | 3912 | 3909 | 3 |
| Vitest | 319 | 319 | 0 |
| Playwright | 66 | 66 | 0 |

三条例外仅为既有Windows PowerShell开发入口 `tests/test_dev_entrypoint.py::test_backend_entrypoint_reaches_waitress_with_each_path_kind[default]`、`[absolute]`、`[relative]`；完整node ID保存在[脱敏摘要](evidence/WU041-COMPLETION-20261029/native-summary.json)。三个套件native collection/JUnit/report精确集合一致，无重复、缺失、额外或unexpected skip；backend原生-vv stdout逐项对应3912结果，无XFAIL/XPASS。79需求正反例的386映射用例、A–T20项及11补充、RC02 A–G四层28绑定、99 core nodes均对应实际PASS。

source/tools/locks/dependencies/test/semantic/ops完整前后bindings相同，fresh dist与supplied RC source精确匹配，前后binding指纹均 `c3ae329bc25c79755d31445a99cec450f8aa8c7289e2065bdf43cb9b48d19a73`。Node UV/V8 pool均1。实际UID1006、netns4026532223、无默认路由，真实kernel限制640MiB/CPU100%/tasks128。supervisor真实exit0，精确scope inactive/empty/drained；stop rc5原样保留，含义为临时scope已not-loaded，最终明确观测确认无遗留。125次进度采样含124次kernel观测，最大采样tasks117，采样pids.denied/OOM/OOM-kill均0；不推导采样间每个瞬时状态。最终logical预算code3,502,992,195<4GiB、private968,092,961<2GiB、free30,587,928,576>10GiB。末次旧web/Caddy active、guard allowed；测量不等于磁盘硬quota或未来稳定性保证。

独立native完成评审 `wu041-native-completion-review.json/.md` 为 **PASS0 / spec PASS / quality PASS，0P1、0P2**，未重复测试；JSON SHA256 `fbf5e29dffa4782fdc96e2388fa424c02afe9806a4a9a35a391be5b0d5341a0e`。review独立核对220个正式产物的SHA/size和原始归档225成员。完整原始归档保留；Windows首次长路径解包失败后，resume工具从同一pinned archive核验到短路径 `ci-preflight/cf0-proof/{formal,operation}`，没有重写归档/索引或重跑测试。报告15,303,574字节，低于未放宽的16MiB上限。

普通工程merge **`998452def83c5bdb7dcac3ed660a364e1ec4f34d`** 已在main完成，parents为 `1caee7a1b9aa6d425953d7907eb2bc6d7886c3bd` / `feeccbd05abd3bd9e07c94e6c157a025b12b6048`；完整tree `855de0b773215a822f6dfc4985e5137e272b6591` 与受测候选相等。实际回执 `D:/Asset Manage/wu041-wu042-trial-20261028/wu041-engineering-integration.json`，SHA256 `ef127ac931a0052baa105f8be69c9cedef0d60fb8a461975d6c16b3e63edf86c`。因此本段的工程集成结论来自实际merge，不能从之前review的候选时点文字反推。

本次后续publication只增加获准metadata，**没有在metadata新SHA重跑完整套件**。受测版本仍为feeccbd；工程merge完整tree已证明相同，metadata候选的实际代码/测试等价seal由root在仓库外记录。自身SHA、后续publication独立审查、普通merge/push及fresh远端结果在创作时尚未产生，不在此预报；事后回执 `D:/Asset Manage/wu041-wu042-trial-20261028/wu041-completion-publication-return.json` 才记录真实结果。无等价证明不得继承本次PASS。

## 证据索引与边界

[脱敏native摘要](evidence/WU041-COMPLETION-20261029/native-summary.json)和[选定原件hash索引](evidence/WU041-COMPLETION-20261029/native-hash-index.json)仅保存合成范围的结果、SHA256/size及原件路径引用，不复制raw DB、identity、private-fixture、密钥、凭证、账户值或未审查环境内容。外部原件根 `D:/Asset Manage/wu041-wu042-trial-20261028`；完整正式artifact index另有hash绑定，不将debug树导入public证据。

| 原件 | SHA256 |
| --- | --- |
| `cf0-proof/formal/report.json` | `b68ee7e4f35f6c18ec3d6fc748c05f4d9539d1d38aea221569f030167c92aa60` |
| `cf0-proof/formal/artifact-index.json` | `983aef544315ebc30c7859d01080eb6ebd270f3e0da47c306d9edffbec0f309b` |
| `cf0-proof/formal/bindings.json` | `9e88fce47dcf9be9a21aef7676b554e36d55ecdf4731ab4ff86007bbc181ed7d` |
| `completed-full-cf0ecafd3cda.verification.json` | `dacb5fcbd3eba8287289e1a9503958475afdf39e738d258cfe43e070a311377b` |
| `completed-full-cf0ecafd3cda.tar.gz` | `d977b59cd11f24f1376dc9552ab7afc8b83288221e3ef9dad5b0da8320f55fb3` |
| `full-cf0-supervisor-return.json` | `027479d92ff4f52ffd7ac77bb54933573de413d67587b2b3d3664ff156990aa3` |

表内原件均位于外部 `ci-preflight/`；归档12,407,714字节，225成员/76,939,989逻辑字节，正式索引220项/76,610,389字节。选定文件的完整相对路径及raw size见hash索引。仅描述本次有限合成资格，不声明全面隐私取证或每张截图/每行业务记录均人工审计。

历史非PASS原样保留：5f中断/存储失败，c693浏览器66失败及任务数资源问题，f802因reporter缺陷主动中断143。有限225项及10项native检查、静态审查保留原scope，不相加、不继承为cf0完整PASS。c693原journal于2026-10-28 **16:24:47Z** 出现一次 `MEASUREMENT_UNAVAILABLE` 并触发guard/OnFailure；root ledger记录旧web/Caddy停止、下一次测量通过后约16:26Z仅恢复原服务并检查HTTPS200/TLS0。详细异常被抑制，scratch churn只是未经证实的假设。CI与旧服务共享受guard计量的存储故障域；本次资格不证明全程无中断、独立副本或生产可用性。原journal `ci-preflight/storage-guard-c693-transient-20261028T1625Z.log` 已hash绑定。

WU042实现代码随工程集成，但真实source/jobs/GC/LOCAL_ONLY恢复/UI/故障验收均未执行；其实际trial验收仍pending。S/E=null，一个月 `NOT_STARTED`。WU039仅Phase1、整体未完成；WU043待Owner本人验收，WU044生产未授权。正式Gate1=`NOT_CLAIMED`、Gate5=`BLOCKED_INDEPENDENT_COPY`、Gate8=`OWNER_ONLY_UNCLAIMED`、Gate9=`PRODUCTION_NOT_AUTHORIZED`、MMA-PREDEPLOY=`NOT_PASSED`，正式Gate6/7不宣称通过。

实际Linux仍为旧WU040 profile，backend7465882/static520dd56、原到期2026-11-04 09:10:56（Asia/Shanghai）、现IP/ACL/500GB月套餐保持；没有新费用、资源、来源或本轮WU042 activation。Owner已取消Windows关机：`CANCELLED_BY_OWNER / attempted=false / shutdown_authorized=false`；从未启动关机helper或OS命令，两台电脑均保持运行。

## 既有工程裁定及代价/限制

下表对应外部 `wu041-rulings-for-publication.json` 的八条既有Ruling，SHA256 `608ac008678c203b077d09229601e8eaf2740f3c6a55f126b6aa7584fa8b2375`。它记录执行取舍，不改冻结规范或授予WU042/生产权限；第7条保留历史动因并明确最终实现及Owner后续取消关机，避免把旧措辞写成当前事实。

| # | 既有裁定及落实 | 代价与限制 |
| --- | --- | --- |
| 1 | trial签验明确G1自动、G2runtime/scheduler、G3sources、G4persistence/GC、G5LOCAL恢复、G6UI、G7fault/recovery；准备稿先fault后UI仅为诊断顺序，实施前已修正并将整体accept放到G7后。95治理冻结正文保持。 | 必须按最终顺序取得同RC真实证据；计划诊断步骤不构成签验。本轮未执行WU042的G2–G7。 |
| 2 | ORM初始化前使用stdlib `config.TrialProfile` loader；business slice992MiB/99%，紧急停止actor16MiB/1%在slice外，避免import cycle及资源失败导致停止死锁。 | 合计仍≤1008MiB/单CPU100%，不扩资源；配置和stop闭包需真实验证，不能由此声称新runtime已部署或弱化source/risk语义。 |
| 3 | 独立实现任务不在共享worktree stage/commit/deploy，由primary按owned files串行Git；runtime安全/coverage可并行，dispatcher等待中央接口；area review后再whole-change及actual integration review。 | 增加串行集成等待及接口协调；区域PASS不替代整体或现场资格，无共享Git并发写权限。 |
| 4 | 外部项目证据ledger长期保留；plan/spec与真实commit为恢复authority，压缩上下文后不重复setup/full。 | 需保管外部证据和交接路径；ledger不自动证明PASS，实际版本/结果仍须核验，不将其当可删临时skill目录。 |
| 5 | 权限故障测试在真实mode000/PermissionError期间断言后，finally只恢复自建确切目录权限，属于必要teardown。 | 判断错误须局部测试返工；不改raw负例字节、不读写live数据、不弱化guard及故障期断言。 |
| 6 | 既有mountns无cgroup挂载时，以同UID存活普通启动连接的proc-root pin真实kernel cgroup2只读视图，核syscall/fs/mount/PID/namespace/membership；无新helper、mount、admin/network或limit waiver。 | 原连接须在核验期存活；无效/漂移bridge fail-closed，native证明失败则保留失败并拒绝完整资格。有限兼容证明不等于final full或月准入。 |
| 7 | 成功tmp_path迁移库持续保留导致约5GiB scratch累积后，决定只在成功fixture完成后回收精确owned目录，失败/skip/error/interrupt及正式证据保留；先完整归档核验失败现场，再限界回收并以新RC fresh full。最初“pytest failed-only”方案后经验证修正为原生 `tmp_path_retention_policy=all`＋成功fixture精确teardown回收，最终实现及README为准。 | 增加归档/本地存储和重跑成本；不改变运行中负载、observer、guard限额或真实data/backup/history，旧中断run不继承PASS。原条目“shutdown AWAITING”已被Owner取消。 |
| 8 | Owner完成/进度请求与既定manual-Git流程已授权普通main集成/仓库publication，不重复泛化确认；精确受测tree复用ordinary merge/等价证明，metadata不重复full；外部证据/worktree为WU042续作保留。 | 等价失败即停止完成声明并处理实际漂移；实际publication审查/push/远端结果另留回执，不删证据/worktree，不把授权延伸为WU042现场或生产。 |
