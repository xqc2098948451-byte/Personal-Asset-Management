# WU041 trial 自动化合同

此目录保存测试输入、独立 oracle 和静态追踪合同，不保存最终测试 PASS。只有一次新的、同一 execution/source 的 Linux 完整 backend、typecheck、lint、build、完整 Vitest 与 Playwright 都通过，原生节点集合闭合、79 正反例/A–T/RC02 校验无缺项，runner 才输出 `TRIAL_AUTOMATED_TESTS_PASS`。`formal_gate1=NOT_CLAIMED`、`gate5=BLOCKED_INDEPENDENT_COPY`、`production_authorized=false` 始终保留；自动化不替代正式 Gate5/8/9 或人类独立复核。

- `requirements-test-map.json`：保留冻结 79 ID、唯一 primary 和全部 supporting。每个 polarity 引用实际 native node、独立预期、源 symbol/assertion span/SHA256 与 fixture 来源。参数 case 还保存原测试的独立 literal vector declaration 和 native parameter ID；源指纹覆盖该 declaration 和 assertion。手算例保留具体数值。
- `retention-test-map.json`：A–T 恰好 20 项，另列 11 个 supplement。`required_results` 是需要复核的具体断言；core/supplemental case 引用共同支持这些结果。P 明列 superseded 不永久 pin、无 dangling FK 和 manifest 不变，R 明列完整与不完整 replay 区别，T 包括 database/manifest 同时重绑的反例。
- `rc02-cases.json`：七个手工核对向量和 domain/API/component/e2e 四层实际 case 引用。固定区间 `[0.2,0.4]`、容忍带 `0.05/0.1`；业务日期为 `2026-10-12`，不是执行日期。预期不读取被测函数的输出。
- `coverage-map.schema.json`：closed JSON 结构。stdlib validator 另检查冻结责任、精确集合、真实收集 node、源 fingerprint、oracle 引用与 polarity，结构通过仍须审查断言语义。
- `frozen-governance.json`：已发布 governance commit `1caee7a1b9aa6d425953d7907eb2bc6d7886c3bd` 的 31 份历史 authority/封存 `.gpt-codex` 文件集，逐项从合法 Git object 读取并核 hash。当前规范正文和 `.gpt-codex` 文件/集合仍严格保留；当前三份 manifest 与 MMA MD/JSON 可在保留原历史内容/对象的前提下追加两种已批准的 trial publication/reconciliation metadata。逻辑文本 SHA 只统一 CRLF/LF，不写回源；RC/source/tool/artifact 则绑定实际 raw bytes。该检查不证明后续人类批准或 formal gate 已通过。

SYS001–005、SYS011 和部署/禁止能力要求按 `static`/invariant、无路由与 fail-closed 反例分层。它们不被冒充成 API/browser 证明。UI001 使用当前 FrontendV4 已批准的浅色编辑式工作台 authority 与布局/viewport 断言；冻结责任表中的旧深色导航摘要没有触发样式回退。所有映射均需 exact-tree 独立 review；文件名、计数或 source fingerprint 本身不授予语义覆盖。

MMA 的 `.yaml` 文件实际采用 JSON，stdlib 解析拒绝重复 key。已发布 `contract_schema`、required/allowed 顶层集合及既有历史对象不能改写；只允许新增 `wu041_wu042_trial_runtime_reconciliation` / `wu041_wu042_trial_completion_publication`。新层计数只能 39→40→41/44，40/44 明列 WU041 `INTEGRATED_COMPLETE_TRIAL_PROFILE`，41/44 再要求 WU042 同值；版本仍 11/25/22/4。manifest/MD 可以在首尾追加与该 structured MMA 对应的 trial metadata，不能修改已有规范正文、提升版本或伪造 formal Gate/生产授权。合法 40/44、41/44 publication 有独立正例；unknown/duplicate key、schema/规范篡改、错误版本、嵌套 formal 误 PASS 及虚假完成计数有反例。新 metadata 的事实仍由主任务独立 review/publication 负责。

## 真实 HTTP/磁盘 fixture

完整 backend 的 `tests/release/test_browser_fixtures.py` 在现有 migrated synthetic fixture 的正常 test body 内导出七份 SQLite backup。只接受 `.scratch.sqlite3`、单一合成 owner、fixture source 和零 enabled jobs，重开导出库检查 integrity/FK/持久结果。没有 pytest observer、progress hook 或跨测试 current pointer。

`PAM_RELEASE_FIXTURE_ROOT` 必须为新的绝对 scratch 目录。fixture 密码只进入各 case 的 `private-fixture.json`（POSIX 0600），不进本目录或最终 report。`frontend/tests/release.spec.ts` 复制不可变导出 DB 到该 test 自己的 outputPath，启动自己拥有的 Waitress 127.0.0.1:8000，真实登录/CSRF 并捕获浏览器实际 GET `/api/v1/risk/` 的 response。没有 API/auth route interception/fulfill。它核对七 oracle 的 risk/DataStatus、known/unknown ID、level、coverage、原因、真实日期和 UI，并附脱敏 DTO、源/运行 DB hash、PID/port/namespace；只停止自己的 PID。

K 的新用例通过真实 SchedulerRuntime 处理注入的 Permission/IO 异常，核对留存和独立 maintenance 故障。M 用独立实际进程与 native lock syscall 的 contention 回执协调 backup lease/GC/同 hash collector，不用 sleep 猜竞态；快照含 current/window/predecessor/fallback/pin/config，恢复后逐表比较不可变业务数据。N 保留窗口、边界、required calculator 和策略。T 区分 missing/PRESENT/合法 PRUNED，并在独立可损坏 package 上重绑 file set、manifest hash 和 database hash，确认不能消除 required/pinned 保护；正常 PRUNED 正例复用既有 S 测试。

## 最终 runner

```text
python ops/server/test_release.py --profile trial --repo ABS_GIT_REPO --scratch ABS_NEW_SCRATCH --manifest ABS_RC_MANIFEST --host-attestation ABS_ROOT_ATTESTATION
```

`--validate-only` 仍要求相同隔离 preflight 与 fresh native collection，但不执行 tests，只能报告 `NOT_RUN`，退出 2。只有最终 trial PASS 退出 0；其他情况非零。非法/旧/symlink scratch 不写入任何报告，不覆盖旧证据。

主任务负责提供 Linux 非 root、无默认 IPv4/IPv6 路由的 namespace 和有界 cgroup、合法 clean Git checkout、已有工具及新的 scratch。runner 不创建网络/namespace、不提权、不装依赖、不控制现场服务，也不读取 live DB/web.env。`host_attestation` 是 closed 对象：

```json
{
  "execution_id": "root-issued-unique-id",
  "linux_namespace_id": 4026532223,
  "default_route": false,
  "uid": 1006,
  "resource_limits": {"memory_max_bytes": 671088640, "cpu_quota_percent": 100, "tasks_max": 128},
  "tool_versions": {},
  "scratch_root": "/absolute/new/scratch",
  "source_commit": "40-hex-exact-commit",
  "recorded_at": "root-recorded-zoned-timestamp"
}
```

实际 namespace、路由、UID、`/proc/self/cgroup` 所属 cgroup 的 memory.max/cpu.max/pids.max 都重新读取并与 root 值比较；不会只信 JSON 的 false。`tool_versions` 必须由同一环境的 `current_tool_versions()` 返回值填入，不能使用上面的空示意值。source 和工具在执行前后重新绑定，dist 在 fresh build 后与 RC 比较。

仅允许必要的工具环境：`PAM_TEST_NODE` 指定 Node24.21.0；`PAM_TEST_NPM_CLI` 可指定 npm11.19.0 的 npm-cli.js；Node bin 需在 PATH。`PAM_TEST_AGE_BIN`/`PAM_TEST_AGE_KEYGEN` 仅接受绝对 regular executable，identity/secret 环境不继承。`PLAYWRIGHT_BROWSERS_PATH` 固定 `/home/pamtest/pam-wu040/runtime/trial-ci-20261028/browsers`；实际 revision1248 headless shell 和 ffmpeg1013 执行 version probe，binary/raw resources hash 入 binding。`LD_LIBRARY_PATH` 可选，但每个非空、唯一、canonical 目录都必须处于固定 `.../trial-ci-20261028/libsysroot`；实际文件/target raw hash 入前后工具 binding，越界及 LD_PRELOAD 不准入。

`source_bindings(repo)` 提供现有 `ReleaseCandidateManifest` schema 的 source 对象；migration、calculator/risk、market adapters、ops/server 均按完整集合哈希。另绑完整 tracked tree/test files、两份 backend lock、frontend lock、实际 Python distribution 与平台适用 JS package inventory、工具 binary、完整 supplied RC canonical SHA、治理 authority 及实际 test profile/config。使用 base test settings 和唯一 scratch DB；实际合成配置与 supplied deployment RC 分开记录，测试环境不会推导生产/HTTPS runtime PASS。该 manifest 的 runtime version/Caddy binary SHA 仍须与实际工具一致。

pytest 使用 `--collect-only -q`；Vitest5 使用 native `list --staticParse=false --json=...`（不是静态推断）；Playwright1.64 使用 `test --list --reporter=json`。Vitest 的 list/full run 都固定 `--maxWorkers=1 --no-file-parallelism` 以保持 640MiB/100% CI 预算，仍在单条完整命令中执行全部 node，不 filter 或分段。三者单独生成精确 inventory，再运行完整套件和原生 JUnit。Playwright JUnit 打开 project name，关联键保留 file/project/full title。重复、丢失、额外、歧义、截断 XML、exit 冲突、超时、signal、xfail/xpass、core skip 都 FAIL。仅 Linux 上既有三条 Windows PowerShell entrypoint node 有固定精确豁免；无法临时增加豁免或隐藏失败。

原生 stdout/stderr 在启动前打开，命令保留原 exit/signal/timeout 与 hash；Linux timeout 结束该命令拥有的 process group。报告输出 `report.json`、`bindings.json`、`inventory/`、`junit/`、`logs/`、`fixtures/` 和 `artifact-index.json`。索引形状仍只有 path/hash/size/type，正式 qualification 仅声明以下输出：

- 固定 `bindings.json`、存在于 scratch 时的 `supplied-release-candidate.json`；`report.json` 在最终写出后单独加到 index，`artifact-index.json` 不索引自身。
- `inventory/normalized.json`、`inventory/vitest.native.json`；`junit/{backend,vitest,playwright}.xml`。
- `logs/{collect-backend,collect-vitest,collect-playwright,backend,typecheck,lint,build,vitest,playwright}.{stdout,stderr}.log`。
- 必要七组浏览器合成输入 `fixtures/{A,B,C,D,E,F,G}/rc02.scratch.sqlite3`。
- `browser-artifacts/` 下实际普通非 symlink 产物（合成 DB、真实 HTTP DTO、hash/PID/截图等）；不导出 trace/storageState。任意层级文件 basename 按大小写归一化后精确排除 `identity`、`identity.txt`、`private-fixture.json`，不按泛化的 `key` 字符串排除公共 hash 或测试 ID。

`pytest/` 的整个临时夹具子树仅供 debug。测试及依赖 fixture 执行期间保留原始文件字节、超大载荷、可执行工具权限与 symlink；索引器不进入、不遍历、不读取它，也不将它作为 native proof 或交给 qualification 准入。权限故障测试在真实 mode000/非 root PermissionError 期间断言索引不访问且目录模式不变，随后用 `try/finally` 仅将该测试自建的确切 mode000 目录恢复0700，断言失败也恢复；这是结束临时故障注入，不改变其他负例、文件字节或正式证据权限。返回普通 scratch 后，`storage_guard.directory_bytes` 仍完整计量包括 debug 在内的保留树，不跳过未知、不可读或超大数据。

成功临时数据的回收归测试 owner 管理：`tests/conftest.py` 委托 pytest 原生 `tmp_path` 创建目录，只在内存中记录该目录及 basetemp 的 canonical 路径、文件身份和 owner。所有依赖 fixture 释放，且最终 setup/call/teardown 三份报告全部 PASS、无 `wasxfail` 后，才回收该确切 per-test 目录；身份替换、越界、symlink、owner 不确定或清理错误均保留。标准 `tmp_path_retention_policy="all"` 防止 pytest 的 `failed` 策略在 setup/teardown ERROR 或中断时提前丢失诊断，普通历史 session 保留数仍为3。FAILED/ERROR/skip/xfail/xpass/中断临时数据保留，session auth-db 和独立的正式日志、JUnit、inventory、RC02/browser 产物不在此回收范围内；没有进度文件、业务写入或运行中载荷改写。生命周期窄测通过实际子 pytest 加载同一测试插件验证；Windows 不提供 POSIX mode/symlink 的原生证明。本地有限 RED/GREEN 与标准策略冲突证据记录在外部 `ci-preflight/scratch-lifecycle-report.md`，不构成 Linux 或完整套件 PASS。

根目录 `default.scratch.sqlite3` 及其他未声明文件同样不进入正式索引。只有 browser-artifacts 目录需要递归枚举，不先扫描整个 scratch 再过滤；不通过删除夹具、修改正式证据权限或放宽消费者大小/0600限制使证据通过。正式日志、JUnit、inventory 及其完整性绑定仍必须存在并通过校验，缺失、变造、重复或 unsafe 文件仍拒绝。未通过时保留失败证据；排除 debug 索引不豁免物理存储计量。WU042 必须消费最终 fresh report 的 status/execution/bindings/artifact-index，而非本说明中的文字或开发 targeted 回执。

## 本轮开发验证边界

开发 RED/GREEN、native collection、386 case 结构校验、targeted component 和真实 A–G browser 回执保存在主任务指定的外部 `release-coverage/`。它们用于审查实现，不累计为新的完整 backend/frontend PASS。本目录没有 `report.json` 或声称完整 Linux RC 已通过的历史继承文件；最终 exact-tree review 与 fresh 全套由主任务在所有 area 冻结后执行。

独立审查 round1 的修复回执位于外部 `review-release/`：Linux timeout 和等待异常均结束 owned process group 并回收直接子进程，保留 signal/timeout 原始结果；另有真实 Linux 后代生命周期测试，Windows 开发环境不能代替其执行。EQ-004 改绑实际中国低波红利 020602 持仓、active DCA、官方 admitted adapter 的合成 NAV/provenance/业务日期，以及未持有候选不进入持仓、定投、NAV 或中国全市场池的 API 边界。

现有隔离 mount namespace 若没有 cgroup2 挂载，可显式设置正整数 `PAM_TEST_CGROUP_VIEW_PID`，仅通过同一非 root 用户的存活普通宿主启动 shell 的 `/proc/PID/root/sys/fs/cgroup` 只读观察真实 kernel 视图。直接 cgroup2 挂载优先；显式无效 bridge 始终拒绝。该 PID 必须在验证期间存活，不能用 PID 或 JSON 声明替代 kernel 证据，也不依赖 systemd user-manager、额外服务或特权 helper。runner 不挂载、不进入其他 namespace、不改网络或 cgroup 限制。

观察先 pin proc/目录 FD，再核对 procfs、所有 UID、cgroup namespace、PID starttime 与前后 membership；用 `fstatfs` 的 cgroup2 magic 及 kernel mountinfo/fdinfo mount ID/root 绑定实际成员路径、目录和固定三个控制文件，拒绝路径穿越、symlink、额外挂载、歧义、无界/非法值及读取期间漂移。实际 `cgroup` 和 `resource_limits` 字段保持原形状，仍逐项比较 supplied root bounds；bridge 变量不进入 synthetic/application 子进程环境。Windows syscall 注入单测只证明控制流，不能冒充 Linux 原生验证。对应有限 RED/GREEN、实现审查和 raw file 索引在主任务的 `ci-preflight/kernel-view-compatibility-report.md` 与 `kernel-view-compatibility-files.json`，最终原生 preflight/完整测试由主任务另行执行。

TEST-06 N 保留原义“显示配置问题”：现有未释放 REQUIRED_HISTORY_WINDOW pin 的窗口跨度超过该分类观测留存天数时，health/settings 的当前策略返回既有 `DEGRADED` 状态及 `RETENTION_WINDOW_CONFLICT` 原因，由现有 PolicyFacts 展示中文诊断。使用 GC 同一 strict-before 自然日口径，恰好覆盖窗口的天数、分类 override 和已释放窗口不误报；读取不改变 pin、窗口、策略、估值、风险或 DataStatus，也不缩窗口或停规则。

合成测试子进程环境统一固定 `UV_THREADPOOL_SIZE=1`、`NODE_OPTIONS=--v8-pool-size=1`，覆盖继承的任意同名值，不修改父进程环境或生产启动配置。该策略用于减少 Node 的 libuv/V8 后台线程池，仍保持 640MiB/CPU100%/128tasks；没有新增 Chromium feature flags、测试筛选或 skip。两个精确值由同一固定策略写入 `bindings.json` 的 `before/after.synthetic_config.node_worker_environment`，参与既有 fingerprint；`command.synthetic_env` 的原八键 closed 结构保持兼容。源码改变仍要求重新绑定 RC/source/tool 与 fresh 执行证据，旧回执不能证明新策略已执行。工具版本探测仍使用原有环境，版本回执不等同于线程池生效证明。

该策略针对 c693 原生浏览器执行失败后的资源假设：已有回执出现 pids.max 命中及 `Target crashed`，不能仅由此断言唯一根因或修复成功。本地 pinned Node24.21.0 接受精确 flag，有限环境隔离、真实 Node 子进程和绑定回归的 RED/GREEN 记录在外部 `ci-preflight/bounded-node-pools-report.md` 与 `bounded-node-pools-files.json`；Windows 本地结果不构成 Linux 128tasks 资源验证或完整 WU041 PASS。正式 Gate1 仍为 `NOT_CLAIMED`，Gate5 仍为 `BLOCKED_INDEPENDENT_COPY`，`production_authorized=false`；原生有限资源验证、独立审查及 fresh 完整 RC 由主任务负责。

原生身份与结果按 pinned pytest9.1.1 的实际语义关联：先在首个 `[` 分出完整参数，再对地址部分分割 `::`，因此 IPv6/URL 参数不进入 class hierarchy。testcase 的名称、classname 和参数文本中的 `xpass`/`xpassed` 不再作为结果元数据。pytest 原生 JUnit 会把显式 `xfail(strict=False)` 的意外通过写成普通通过项，故 runner 与准入消费者均必须重读既有 SHA 绑定的 `logs/backend.stdout.log`，从 `-vv` 原生输出取得每个完整 collected node 的唯一状态，并与 JUnit 一一核对；missing/extra/duplicate/ambiguous 状态或两源矛盾均 FAIL，真实 XFAIL/严格及非严格 XPASS 都拒绝。全局 `xfail_strict` 默认值不作为替代证明；没有新增插件、observer、hook 或命令/schema 字段。

新生成的 JSON 使用无缩进的 UTF-8 序列化，以保留大型完整结果的空间余量；数据语义、exclusive-create、消费者 16MiB 上限和所有 raw SHA/size/source/tool 绑定保持不变，不改写历史证据。本地有限 RED/GREEN、真实 pytest 正负控制和旧 c693 只读审计记录于外部 `ci-preflight/native-identity-outcomes-report.md` 与 `native-identity-outcomes-files.json`。旧 c693 的 4272 项可完整关联，但其中 66 个 browser FAIL 仍为 FAIL；这些有限开发证据不构成 WU041、Linux final RC 或 WU042 PASS，独立审查与 fresh 完整资格执行仍由主任务负责。
