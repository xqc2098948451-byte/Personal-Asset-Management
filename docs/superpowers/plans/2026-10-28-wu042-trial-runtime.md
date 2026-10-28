# Root execution rulings (take precedence over the prepared task details below)

- Central `TrialProfile`, `load_trial_profile(config_root, test_root, *, now=None, require_observation=False)` and closed manifest schema live in **backend/pam/config/trial_profile.py**, use stdlib only, and must be safe before django.setup. Runtime lifecycle/lifetime code never imports ORM-backed jobs modules. `jobs/trial_runtime.py` imports this central contract and performs ORM/source/handler checks afterward.
- Business slice cap is992MiB/99%; emergency stop/expiry16MiB/1% stays outside it. Child caps web512/45,Caddy160/15,scheduler256/32,guard32/5,monitor32/2 sum992/99. The total remains1008/100. These are initial bounded caps to verify, not an untested performance claim.
- Profile has explicit validation versus observation phase. Existing7-day record is retained during acceptance; no observation clock before real admission. Only validated required gates and the Owner's current preauthorization permit recording actualS/month end. No arbitrary max_days, no second human start confirmation.
- Mandatory initial trial capabilities are authenticated HTTP/nine-page workflows, admitted real NAV jobs, synthetic valuation/risk persistence, actual LOCAL_ONLY encrypted restore, bounded synthetic retention/failure exercises, lifecycle/budget safety and independent observation. Full formal data/source Gates are not claimed. Live quote automation is conditional on a genuine same-query/UI/raw-hash date proof provider; absent proof must stay disabled and be a declared limitation, not a fabricated date or source PASS. Admission cannot silently remove any mandatory initial capability.
- Every real operation is exact-RC/root/source/job bounded; no production/personal assets/new fee. Daily backup uses the test public recipient, test private key is kept off host except ephemeral authorized restore. Destructive cases touch only the named synthetic exercise root, never overwrite running DB/good package.
- Source/job/date scope and full month observation have no effect on formal Gate5/8/9. Original denied capabilities remain denied. The default no-active-investment-notifications rule is unchanged; infrastructure-only current-thread heartbeat is the Owner-requested assistant follow-up.

# PAM 非生产一个日历月运行工程 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. 本计划只定义三个实施任务；各任务可由另一实施者按下列文件边界接手，不授予并发写仓库或额外主机操作权限。

**Goal:** 在既有Linux原生栈和固定预算内，完成可真实验收、可独立监测、按一个日历月自动停止的synthetic-only trial；保持formal Gate5与生产阻断。

**Architecture:** 封闭trial profile绑定实际RC、数据根、已审来源、作业与输入provider；独立scheduler使用现JobRun/lease账本。用户systemd统一slice/停止链及轻量monitor脱离Codex运行。真实验收与本地加密恢复通过精确动作harness执行，不把诊断、LOCAL_ONLY或缺失能力写成formal PASS。

**Tech Stack:** 既有Python3.13、Django5.2、SQLite DELETE、APScheduler、Waitress、Caddy、user-systemd、age CLI；不加云服务、队列、容器或新业务算法。

**Spec:** `D:/Asset Manage/wu041-wu042-trial-20261028/wu042-trial-audit.md`、Owner最新决定，以及主代理将发布的ProductV11 / ArchitectureV25 / PlanV22实际manifest。后者尚未发布，本计划不预报其SHA或把候选当权威。

## Global Constraints

- 起始审计HEAD `99e07c967917b9f6571ea59852955caa0729b9da`；执行者先读新治理实际published manifest与AGENTS，再核对实际base；未完成该前置不得部署/激活。
- 运行根保持`/home/pamtest/pam-wu040`，uid1006、无sudo、原IP/HTTPS ACL/免费证书/500GB月套餐；无新增费用。代码/运行时<4GiB、私有数据<2GiB、主机free≥10GiB、所有并行业务1008MiB/100%单CPU上限。
- 默认synthetic-only；真实公共来源严格限已审literal targets。无真实个人资产导入、金融凭据、交易或主动投资通知；不重构UI风格/业务算法。
- active trial常驻GC关闭；GC/PRUNING/坏包/IO/锁故障仅在独立合成演练根执行。回退不删失败证据，不重建运行库掩盖失败。
- trial-local-restore=LOCAL_ONLY；测试age key与formal key/独立副本分开。formal Gate5=BLOCKED_INDEPENDENT_COPY，formal后续Gate6/7不得据trial通过；WU043/044/生产保持独立。
- Owner已预先授权“041/042完成后开始试运行”。实际准入通过后由harness真实记录S，无须再次询问起点；S不可回填为治理/安装/空跑日期。终点E=S下一个日历月同Asia/Shanghai时刻，月底钳到目标月末。到期停止全部业务，保留数据日志。
- 当前7日期限至2026-11-04T01:10:56Z；若验收尚未通过且到期，现服务必须照旧停止，不能借计划自动续期。

## Review Focus

1. 相同job_key但handler/source/profile/owner/版本漂移：任务1必须启动失败，零来源请求，不能只有handler_unavailable日志。
2. provider缺同查询UI标题/raw hash证据：任务1禁止报价发布；required能力失败会阻断trial准入，不能静默SKIP凑成功。
3. 月末/时钟倒退/重启/重复start：任务2原S/E不可延长，过期启动零业务动作，旧7日文件继续有效。
4. guard/expiry停止web后worker仍写库，或并发restore突破总预算：任务2共同slice和完整停止闭包真实演练，任务3峰值/互斥验收。
5. DB锁/整机故障导致monitor假健康、restore sanitize被误判业务损坏：任务3输出UNKNOWN/观测空洞、校验业务immutable hash及允许sanitize差异，不宣称未配置的通知送达。

---

## 文件归属与跨任务协议

所有下列代码路径相对`D:/Asset Manage/Personal-Asset-Management`。本计划文件在repo外；实施时仅新增/修改明确列出的文件。任务1拥有profile schema及loader，任务2/3消费其稳定接口；跨任务需要新字段时回任务1修改schema和负例，不接受自由dict扩展。

### 运行输入profile：`ops/server/trial-profile.schema.json`（任务1）

单独schema/version，保留现WU040 ReleaseCandidateManifest / LinuxTestRuntimeStatus v1封闭结构；新增`TrialRuntimeStatusV1`而非悄悄扩展旧schema。所有object均`additionalProperties:false`，所有以下字段required；JSON禁止duplicate keys/NaN、上限64KiB、UTF-8、普通文件、0600、uid1006、无symlink或路径逃逸。除明确nullable字段，其它不可null；不能用boolean“已批准”代替可核对的授权引用。

| 对象/字段 | 封闭类型与固定语义 |
|---|---|
| root | schema_version=1、kind=PAMTrialProfile、environment=isolated_linux_test、profile_id（1–80允许标识符）、authority、binding、data、jobs、sources、providers、backup、monitor、limits；无额外字段 |
| authority | governance_manifest_sha256、owner_decision_sha256均64hex；decision_reference非空≤256字节；trial_authorized=true；production_authorized=false；formal_gate5=BLOCKED_INDEPENDENT_COPY。必须与实际published治理/Owner决定seal核对，不能只匹配字符串格式 |
| binding | test_root固定`/home/pamtest/pam-wu040`、release_root必须该根/releases下且与运行code一致；config_root=root/config、data_root=root/data、db_path=root/data/sqlite/pam-test.sqlite3；rc_manifest_sha256=64hex；https_origin固定现批准origin；演练根固定root/data/trial-exercise（与运行DB/body分离） |
| data | classification=SYNTHETIC_ONLY；synthetic_owner_id为正int；dataset_manifest_sha256=64hex。dataset manifest绑定合成资料来源/允许owner及ID，不在公开日志保存资产值 |
| jobs | 2–12个Job对象，key唯一，至少含fund-nav-refresh和valuation-risk-refresh且二者required_for_trial=true；key/handler须各自精确枚举且key==handler；interval_seconds=60..604800、max_attempts=1..3、config_version≥1、required_for_trial为bool、version_bindings为1..16项已存在SystemSetting整数版本；config依key使用oneOf封闭子schema；不得任意handler import/额外owner/path。其余required集合必须等于已发布trial准入条款的确定集合，caller不得全改false绕过 |
| sources | source01_codes唯一数组，仅016452/000307/020602/021707/019172/017641；source06_codes唯一数组，仅269953/260016/250420/250220/2604103/2605682/2603001；source05_profile=null或固定CHINABOND_ABC_0002/v1/strict-v2；literal_targets_sha256绑定repo原JSON精确目标；nav_max_runs_per_local_day=1..2、contract_max_runs_per_local_day=1、quote_max_opportunities_per_local_day=1..2。来源配置不能出现任意URL/header/request正文 |
| providers | valuation=TRIAL_ACCEPTED_INPUTS_V1；quote_date=null或MATCHED_TYPED_RECEIPT_V1；quote_receipt_root=null或root/config/quote-date-receipts；timezone=Asia/Shanghai；source_calendar=NONE（不得推定完整calendar）；quote为空时不能启用required quote job |
| backup | mode=LOCAL_ONLY；test_key_only=true；recipient为合法age X25519公钥；recipient_fingerprint=64hex；package_root固定root/data/trial-backups；restore_root固定root/data/trial-restores；max_ready_packages=1..3；max_backup_bytes为明确正数≤私有预算；auto_delete=false。identity路径不进入profile，恢复单次参数另验证并不落日志 |
| monitor | interval_seconds=300；daily_timezone=Asia/Shanghai；log_max_bytes=1048576；log_backups=3；report_root固定root/data/trial-reports；external_notification=NONE或单独受批的EXISTING_OPERATIONS_CHANNEL；channel_reference=null或非秘密授权引用；未配通道绝不能记DELIVERED |
| limits | memory_total_mib=1008、cpu_total_percent=100、code_bytes=4294967296、private_bytes=2147483648、minimum_free_bytes=10737418240；end_policy=ONE_CALENDAR_MONTH_FROM_ACTUAL_ACCEPTANCE；maximum_elapsed_seconds=2678400（附加31日硬边界，不能用它替代日历月算法） |

Job key/config子schema：fund-nav-refresh config仅codes且等于sources中选中code；fund-universe-refresh/purchase-constraint-refresh config为空object，只允许一次性初始化模式而不列常驻jobs；bond-contract-refresh config仅codes且为已审scope交集；bond-quote-refresh config仅request_day_mode=ACTUAL_LOCAL_SLOT_DAY与receipt_mode=MATCHED_TYPED_RECEIPT_V1；valuation-risk-refresh config仅synthetic_owner_id/trigger_mode=ON_INPUT_GENERATION_CHANGE；monthly-snapshot config仅synthetic_owner_id/period_mode=PREVIOUS_MONTH_DAY6；market-reference-refresh/freshness-evaluation/market-data-retention不允许进入常驻jobs。缺source/calendar只披露能力缺口，不注册假成功job。

业务原函数需要静态`quotation_date`/valuation日期时，dispatcher使用每run派生的typed invocation传入，不修改旧JobDefinition/JobRun/checkpoint。现JobContext.config与definition一致约束必须保持：推荐在`MarketRefreshJobs`增加显式`quote_request_provider(context)->QuoteRequest`注入点，quote函数从该provider取得单日请求，不以构造更改后的context绕过`_checked`；旧静态调用保留兼容。provider版本和本次输入摘要写新run checkpoint，使用已存在commit_batch机制。

typed quote receipt另用封闭schema而非自由dict：envelope仅schema_version=1、kind=TrialQuoteDateReceipt、profile_sha256、rc_manifest_sha256、captured_at、ui_evidence_sha256、operator_evidence_reference、binding；binding恰为现DateBindingEvidence的request_context_date/ui_title_date/query_identity/ui_query_identity/response_query_identity/raw_evidence_id/raw_sha256/validator_binding/validation_pass/date_conflict_status/explicit_date_count。日期单一且相等，三个query_identity相等，explicit_date_count=1、validator=strict-v2、validation_pass=true、date_conflict_status=CONFLICT_FREE，raw id/hash等于实际candidate。ui_evidence_sha256须指向实际人工/受审捕获材料，loader核内容与绑定；不能只写true/生成UUID当作证明。receipt权限/根绑定沿用profile规则，禁止输入任意外部取证URL。

### 生命周期记录：`ops/server/trial-lifetime.schema.json`（任务2）

旧`test-lifetime.json`三字段原语义完全保留≤7天。新v2记录只可由`trial_operator start`写入原子替换：schema_version=2、profile=TRIAL_MONTH_V1、test_root、profile_sha256、rc_manifest_sha256、acceptance_evidence_sha256、owner_decision_sha256、starts_at、expires_at、timezone=Asia/Shanghai、state=RUNNING，全部required且无额外字段。S/E为带偏移UTC实际时刻，E由S本地月算法唯一派生，字段hash均绑定实际产物。批准方向来自上述Owner预授权，不再要求事后确认；未通过准入时不得产生v2 RUNNING记录。STOP_REQUESTED/stop receipt另文件，不修改原S/E。

### 输出协议

- `CapabilityReport`：每能力`ADMITTED_READY|NOT_ADMITTED|EVIDENCE_MISSING|CALENDAR_UNKNOWN|DISABLED_BY_PROFILE`+闭合reason；这是代码推导事实，profile不得自报READY。
- `TrialAcceptanceEvidenceV1`：实际profile/RC/hash、7项trial结果及原始证据hash、required能力列表与结果、formal Gate5 BLOCKED、formal Gate6/7 NOT_FORMALLY_PASSED、生产false。字段`PENDING_REAL_CYCLE`/`NOT_EXECUTED`不能作为PASS。
- `TrialRuntimeStatusV1`：真实S/E、采样时刻、unit/lease/source/job/backup/capability/预算与观测空洞；只含分类/count/date/hash。上述schema由任务3创建/实现校验，任务1/2只依赖typed参数，不提前构造未知输出。

## Task 1：封闭profile与可用业务dispatcher/provider

**Files**

- Create `backend/pam/jobs/trial_profile.py`：纯读取与校验；Create `ops/server/trial-profile.schema.json`。
- Create `backend/pam/jobs/trial_runtime.py`：明确handler装配、能力判定、启动核对与边界检查；Create `backend/pam/jobs/trial_inputs.py`：真实accepted inputs和日期receipt provider。
- Modify `backend/pam/jobs/management/commands/run_scheduler.py`：新增`--trial-profile`显式入口；无参数旧foundation行为保留，但不能声明trial-ready。
- Modify `backend/pam/jobs/market_refresh.py`：只增加quote request provider注入点；Modify `backend/pam/jobs/valuation_refresh.py`：允许显式typed input_provider+generation未变化时有事实的幂等outcome，不改算法。
- Test Create `backend/tests/integration/test_trial_profile.py`、`test_trial_dispatcher.py`、`test_trial_inputs.py`；Extend现`test_market_refresh_jobs.py`、`backend/tests/jobs/test_valuation_refresh.py`。

**Interfaces**

- `load_trial_profile(path: Path, *, expected_root: Path, expected_rc_sha256: str) -> TrialProfile`：只读，拒绝profile/authority/path/version不一致，零DB写入与网络。
- `assess_capabilities(profile: TrialProfile, *, db_reader, receipt_reader) -> CapabilityReport`：有界只读，不实例化会创建目录或register owner的对象。
- `build_trial_handlers(profile: TrialProfile, *, clock) -> dict[str, Callable[[JobContext], JobOutcome]]`：仅在显式运行入口调用，创建BodyStore/OwnerRegistry、MarketRefreshJobs、calculation/history owners并精确提取允许key。
- `validate_enabled_definitions(profile: TrialProfile, handlers: dict) -> None`：所有enabled definition/config/version/owner/source必须与profile相符，unknown/missing handler启动失败；缺required能力失败。
- `accepted_valuation_inputs(context: JobContext, profile: TrialProfile, *, clock) -> ValuationInvocation`：包含本次真实valuation_at/date、精确accepted IDs、实际data_status、generation/input_hash/provider版本；不能FRESH-default。provider不发来源请求、不改旧数据日期；不得把会维护pins/注册source的adapter.current函数当只读selector，复用纯选择器，最终capture/pin仍在现capture_inputs原子边界。
- `quote_request(context: JobContext, profile: TrialProfile, *, clock) -> QuoteRequest`及`load_matching_date_receipt(candidate, request: QuoteRequest, profile: TrialProfile) -> DateBindingEvidence`：单日scope、同查询标识、UI标题日、raw id/hash/strict-v2逐项一致；不凭today生成validation_pass。缺receipt禁止业务发布；已知无可用证据流程时先不发wire。
- `register_trial_definitions(profile, *, start_at) -> RegistrationReceipt`：显式operator调用且全部disabled；`activate_trial_definitions(profile, *, expected_versions) -> ActivationReceipt`使用既有短事务/version CAS，不重置source机会或旧run。

**TDD与交付步骤**

- [ ] 写`test_profile_rejects_extra_keys_unknown_source_owner_and_rc_drift`，断言额外key、source literal变更、owner错配、无已发布authority、symlink/权限错误全部拒绝，socket/BodyStore/ORM mutation spy调用数均0；运行证明RED。
- [ ] 实现profile loader/schema与上述能力事实推导；覆盖SOURCE05准入不意味着date receipt已存在，calendar未知绝不能READY/FRESH。
- [ ] 写`test_dispatcher_enabled_unknown_handler_fails_before_lease_or_wire`、`test_definitions_register_disabled_and_activation_cas`：unknown key或过期scope启动失败；注册不启job，重启不重复定义/清账本，版本改变旧run不重绑；运行证明RED后实现最小接线。
- [ ] 写`test_valuation_exact_inputs_new_generation_once_and_stale_date_preserved`：同代两tick只有一次publication，发生真实代变化新run一次；缺FX/calendar/输入保持现算法NOT_EVALUATED/UNKNOWN，market date不被valuation_at覆盖；竞争代改变有界重取而不覆旧结果。
- [ ] 写`test_quote_receipt_requires_matching_ui_query_raw_id_hash`与`test_missing_required_receipt_blocks_publication_and_acceptance`：真实typed receipt正例；UI日期错/identity复用/错误raw hash/空proof负例；provider/受批捕获流程本身缺失时wire调用数0。实际response的raw id/hash只能收响应后绑定，不能要求发送前已有该响应receipt；响应后缺receipt时禁止业务发布/accept，不报SKIPPED-success。quote未在required列表时只披露EVIDENCE_MISSING并disabled。
- [ ] 所有新用例GREEN后运行`python -m pytest tests/integration/test_trial_profile.py tests/integration/test_trial_dispatcher.py tests/integration/test_trial_inputs.py tests/integration/test_market_refresh_jobs.py tests/jobs/test_valuation_refresh.py`（使用backend既有锁venv）。预期全部适用项PASS，source网络spy0；保留RED/GREEN原回执。
- [ ] 提交本任务限定文件，做独立review并修实质问题；尚不得host激活，任务2/3未完成停止链与准入前置。

## Task 2：兼容期限、共同slice与统一停止闭包

**Files**

- Modify `backend/pam/config/lifetime.py`、`preflight.py`、`storage_guard.py`、`ops/server/control.sh`。
- Create `backend/pam/config/trial_lifecycle.py`、`ops/server/trial-lifetime.schema.json`、`ops/server/pam-trial.slice.in`、`ops/server/pam-trial-stop.service.in`。
- Modify现`pam-web.service.in`、`pam-caddy.service.in`、`pam-scheduler.service.in`、`pam-storage-guard.service.in`、`pam-test-expiry.service.in`、`pam-test-expiry.timer.in`；Create `ops/server/trial-resource-budget.json`。
- Test Extend `backend/tests/integration/test_runtime_lifetime.py`、`test_linux_runtime.py`、`test_runtime_storage_budget.py`；Create `test_trial_lifecycle.py`。

**Interfaces**

- 消费Task1 `load_trial_profile`、`TrialProfile`；不另定义宽松loader。
- `calendar_month_end(start_utc: datetime, *, zone='Asia/Shanghai') -> datetime`：下月相同时刻，月底钳制、aware UTC、E>S且≤31天。
- `validate_trial_lifetime(profile, record, *, now) -> LifetimeWindow`；原`check_window(start,end,now)`继续旧≤7天，不改默认上限。
- `commit_trial_start(profile, acceptance_evidence, *, clock) -> StartReceipt`：验证全部required trial条目实际PASS/hash、Owner预授权、profile/RC/actual topology匹配，S取真实clock，写v2记录与rendered expiry；重复调用只返回同S/E，任何不同参数拒绝。失败在启业务前结束；不得把acceptance timestamp冒充S。
- `request_trial_stop(profile, *, reason, observed_at) -> StopRequest`：先尝试原子落私有STOP_REQUESTED，无论DB/磁盘导致落盘失败与否，都必须执行固定user-systemd stop unit；不能接受caller unit列表或shell文本。落盘失败记独立证据缺口、停止失败返回非零，不因“写不出标记”让业务继续跑。
- `assert_trial_operation_allowed(profile, *, operation, now) -> None`：启动及每次wire/publication前检查期限/STOP标记/作用域。重试时再查，不能仅启动检查一次。

**固定运行资源与stop语义**

共同业务`pam-trial.slice` MemoryMax992MiB、CPUQuota99%，紧急停止/expiry16MiB及1%在业务slice外；合计1008MiB/100%，验证用户cgroup真实生效。unit初始web512MiB/45%、Caddy160/15%、scheduler256/32%、guard32/5%、expiry16/1%、monitor32/2%；只是首轮实测配置，不预报足够。backup/restore借scheduler份额且互斥，停scheduler确认inactive及lease按原协议结束后才运行。不得降低最低free/增大private cap求通过。

统一stop单位固定停止scheduler、可能运行的trial backup/restore harness、web/Caddy和其业务timer；所有新业务unit的ExecStartPre检查STOP和期限，不能由Restart绕过。expiry与stop共用一个实际16MiB/1%停止controller，使用受审alias/直接Unit指向，不能再并发新增第二个16MiB进程却漏算。monitor只允许写最后摘要后inactive；storage guard保留失败/到期证据。只停止PAM精确units，不碰其它项目、主机或用户服务。停止不能依赖业务DB可写；无论DB锁或full都能阻止新wire。每次job回调/发送前检查最终期限；终点已经发出的事务/短请求无法物理回滚，发送临界检查+到点stop/KillMode=control-group保证不再新业务，记录边界在途结果/INTERRUPTED而不伪称不存在。

expiry原Persistent=yes保留，UTC OnCalendar严格等于E。新dispatcher预检查通过后才能移除模板的RefuseManualStart；删除该行须由受审template变化完成，不用随手override留后门。为长周期可靠性，可在授权profile内enable Web/Caddy/scheduler/timers，但各启动仍先验期限/STOP；若用户unit boot能力或quota delegation无权配置，返回精确管理员动作，不给pamtest sudo、不改root系统策略。

**TDD与交付步骤**

- [ ] 写`test_v1_seven_day_contract_unchanged`和`test_month_window_clamp_leap_exact_expiry_future_start`：7天+1s仍拒绝；Jan31→Feb28/29、Mar31→Apr30、S前/E时拒绝；时区/UTC等价、无时区/额外字段拒绝。RED后实现月profile分支。
- [ ] 写`test_start_records_real_clock_once_only_after_bound_acceptance`：未闭合required条目/RC漂移/伪造hash零start、零业务；重复start不延期；Owner预授权实际引用正确即可，不要求第二次Owner确认。
- [ ] 写`test_stop_marker_prevents_tick_retry_and_restart_when_db_unwritable`：DB锁/full/clock过期/guard测量未知均停止精确workers，新的wire/publication数0；旧7日profile仍走原停止行为且加入新workers安全闭包。
- [ ] 写`test_units_share_real_budget_and_no_scheduler_bypass`，断言slice绑定与总额1008/100、停止unit固定清单、模板不存在任意unit插值；真实Linux集成测试另读取cgroup实际memory.max/cpu.max，不能只测文本。
- [ ] GREEN运行`python -m pytest tests/integration/test_runtime_lifetime.py tests/integration/test_trial_lifecycle.py tests/integration/test_linux_runtime.py tests/integration/test_runtime_storage_budget.py`；shell语法和systemd-analyze verify辅助检查通过后保留回执。
- [ ] 提交限定文件并独立review；完成Task3前不提交RUNNING起点、不长期启scheduler；真实stop测试由Task3 harness统一做。

## Task 3：有界monitor、真实操作harness与LOCAL_ONLY恢复闭合

**Files**

- Create `backend/pam/config/trial_monitor.py`、`backend/pam/jobs/management/commands/trial_operator.py`、`backend/pam/backup/trial_check.py`。
- Create `ops/server/pam-trial-monitor.service.in`、`pam-trial-monitor.timer.in`、`pam-trial-backup-check.service.in`、`ops/server/trial-runtime-status.schema.json`、`trial-acceptance-evidence.schema.json`。
- Modify `ops/server/runtime-components.json`与相关非秘密部署说明，仅反映实际新profile；现health只在确有错误的事实分类处最小修改，不改UI风格。
- Test Create `backend/tests/integration/test_trial_monitor.py`、`test_trial_operator.py`；Extend现`test_backup_restore.py`、`test_backup_history.py`、`test_runtime_log_rotation.py`、`test_runtime_release_preservation.py`。

**Interfaces**

- `collect_trial_status(profile, *, now, system_reader, db_reader) -> TrialRuntimeStatus`：有界只读，DB timeout≤1s、UNKNOWN明确，不创建ORM配置/owner。
- `write_daily_report(profile, status_samples, *, local_day) -> ReportReceipt`与`write_final_report(profile, *, stopped_at) -> ReportReceipt`：原子私有文件，日期/count/hash/空洞，不抄资产值/raw/secret。日报与业务monthly-snapshot区分。
- `run_local_restore_check(profile, *, identity_path, target_name, exercise_receipt) -> LocalRestoreCheckReceipt`：仅synthetic验收库、exact roots、互斥scheduler；使用现create_local_backup/encrypt_local_package/restore_encrypted_package，不另写备份算法。密钥仅通过本地受控路径单次提供，参数不写日志；正式钥匙拒绝代用。
- 管理命令固定参数：`trial_operator --profile <private-path> --action <inspect|register|exercise|accept|start|stop|report> [--exercise-case <closed-enum>] [--receipt <private-receipt>] [--identity-file <controlled-private-file>]`。default=inspect，新增写入/来源行为必须显式action；不接受URL、unit列表、任意执行代码、任意DB root。
- action inspect不联网不写业务库；register只建disabled定义；exercise按授权矩阵单步；accept验证证据写trial结果；start消费Task2 commit_trial_start后启精确单位；stop落标记与stop receipt；report只生成指定日/最终摘要。所有文件输出只写profile固定private roots。

**monitor最小集合**

300s一次用户systemd oneshot，写有界私有日志1MiB×3；每天合并摘要。记录unit/Result/NRestarts/OOM、共同slice内存CPU峰值、code/private/free、expiry/guard最近执行、HTTPS alive与TLS真实notAfter、scheduler lease-generation/heartbeat、每job expected/overdue/失败分类、source实际机会与accepted日期/coverage、valuation输入hash/date、snapshot资格、backup/restore LOCAL_ONLY/保护状态。无数据/权限不足/DB忙→UNKNOWN，不等于HEALTHY；低频quick_check/FK只读带时限。heartbeat deadline15s是DB字段判定，300s采样最坏发现延迟约5分钟，如需更快即时停止由worker fence和systemd OnFailure承担。

失效/expiry/budget/integrity/越权→统一stop；普通单次429/parse/cleanup维护失败不篡改投资风险，保留last-good/date并按现退避。OnFailure本地incident不是外发通知；external_notification=NONE时通知状态NOT_CONFIGURED；整机失联形成无样本空洞。无新云服务；用户已有外部运维通道若获明确授权，仅发基础设施类别/RC/时间/错误码、去重限流，不含余额、来源body、密钥。不要把同机systemd说成能覆盖整机失联。

**TDD与交付步骤**

- [ ] 写`test_monitor_unknown_on_db_lock_missing_units_and_stale_sample`、`test_monitor_redacts_values_and_bounded_rotation`：DB锁/权限失败不假绿，未知/超期样本不能被日报计为可用；日志不含提供的secret/raw/asset值，轮转真实保持writer可用。RED后实现collector/报告。
- [ ] 写`test_operator_actions_default_read_only_and_refuse_out_of_root`：无action零source/ORM mutation；typed action不能取任意URL/path/unit；active root不得运行破坏case；不同profile/RC/receipt拒绝。
- [ ] 写`test_real_age_local_restore_hashes_and_documented_sanitization`：真实锁定age binary正例、缺key/坏cipher/缺PRESENT body失败、合法PRUNED通过；业务immutable hash保持，session删除/job禁用/backup lease解除/RESTORE_DISABLED是唯一允许sanitize类差异。不用fake-age测试替代真实age正例。
- [ ] 写`test_backup_restore_mutual_exclusion_and_peak_budget`：scheduler active拒绝、预算不足先停、未完成PRUNING拒绝、restore目标已存在拒绝；禁止覆liveDB或自动删唯一好包。
- [ ] GREEN运行`python -m pytest tests/integration/test_trial_monitor.py tests/integration/test_trial_operator.py tests/integration/test_backup_restore.py tests/integration/test_backup_history.py tests/integration/test_runtime_log_rotation.py tests/integration/test_runtime_release_preservation.py`；再由WU041做最终同RC完整适用自动化，不能把targeted集合冒充全量。
- [ ] 提交限定文件并独立review。三任务全部review/集成后生成实际RC/package/hash和新manifest；触及配置/handler/stop差异的旧WU040证据重验，源码等价部分按seal继承。

### Live操作harness：明确步骤与实际通过依据

以下是未来实施流程，不是本计划已经执行。只使用现批准host/身份/入口；每步receipt含RC/profile/clock/操作/退出码/分类/count/hash，不记账户值/credentials。真实操作与失败记录保存在固定private报告根，脱敏后才入正式验收证据。

1. `inspect`：确认published新治理、包SHA、private mode、原ACL/TLS、systemd user delegation和budget、age版本/hash、真实无生产挂载；读取JobDefinition/source_policy验证，不注册/请求。发现unknown enabled job直接停止准备。
2. `register`：显式录入合成owner/策略/基础policy与disabled任务，记录输入合成manifest；universe/constraints一次性导入原已审版本，SOURCE06仅精确需要code。不得以旧快照日期变更成“今日”。
3. `exercise --exercise-case scheduler-fence`：在专用合成演练root运行唯一scheduler/lease/真实tick/restart及重复启动拒绝；所有handler、scope、停链都测到，network capability未准入时禁止发source。
4. `exercise --exercise-case live-source`：确认来源准入、literal目标/预算、无auth/cookie/proxy/redirect；SOURCE01每日≤2次、单请求max_attempts1，各host节流；SOURCE05若启必须真实matched receipt。记录两个实际披露业务周期及官网核对；日历跨日等待照实保留PENDING，重复fetch不算新周期。新trial明文若允许某非required能力缺失，需在capability报告显式披露；required缺失阻断accept。
5. `exercise --exercise-case persistence-gc`：限定合成演练库创建current/inflight/superseded/protected/合法可prune样本，真实保存重启/FK/hash核对，再受控GC；active trial库不清理，不解除SOURCE_VALIDATION仅为求删除计数。
6. `exercise --exercise-case local-restore`：验证恢复峰值预算含raw包/tar/cipher/decrypt/restore；scheduler互斥停止，使用测试recipient/key真实age、本地新目录恢复；恢复实例用专用已具隔离能力/无默认路由和临时loopback端口读取UI/历史。当前production preflight的root/data结构限制需专用受审restore-check设置或现测试隔离harness处理，不删RESTORE_DISABLED、不挂生产secrets；无法建立隔离时不执行、记录精确管理员依赖。
7. 九页technical workflow/CSRF/login/策略preview/共享确认/归档/amendment/retention-health在同RC真实HTTPS读取；不是Owner Gate8代签。 此步只生成TRIAL_G6_UI证据，尚不签整个验收。
8. `exercise --exercise-case faults`：坏包/缺key/DB lock/PRUNING中断/unknown owner/aggressive-policy/IO failure只作用演练root；429/parse/离线用本地受控故障源，不向官方制造错误；验证last-good日期、维护与投资风险分层。guard假故障真实触发统一stop后worker和入口inactive，恢复无残留override。 此步形成TRIAL_G7故障/降级证据，恢复后再执行`accept`仅在所有required trial条目和真实receipt完整时写PASS；LOCAL_ONLY与formal阻断并列。
9. `start`：消费已通过WU041/WU042-trial receipt，真实记录S/E和Owner预授权引用，一次性render/校验expiry后启精确jobs/monitor；无需重复确认。检查真实systemd/cgroup、活跃lease、首个有限job、停止链与独立于Codex运行后记录RUNNING。若启用失败保留S与失败/可用时段，不偷偷重置S延长观察；若尚未真正进入运行，按state记录START_FAILED而不宣称观察已开始。
10. 运行期间按日采集与报告，实际证书续期/重启/延迟/空洞才记已观察；无来源新日期不能造FRESH。到E统一stop全部业务，保留日志/DB/好包，输出月末总结与039/043/044待办；无生产、扩期、采购或自动删除。

## Trial必需项与仍需Owner的技术选择

**无需再次询问且必须完成：** 新治理实际发布；三个任务的最小工程与TDD/受审RC；精确scope/合成dataset与实际已审sources；真实scheduler与provider、7日兼容/月末边界、1008/100共同budget、所有业务停止闭包；本地真实测试key加密+新目录恢复及九页/故障验证；无假PASS能力披露；真实S起算一个日历月与到期停业务。

**不能自行决定但可先把工程做好：**

- quote是否必须无人值守每日更新：选择受审自动同查询UI证据采集器，或人工matched typed receipt；若选择首版不启quote，须新trial验收明文允许其为非required且诚实缺价，不能隐式降级。先实现两者共用的严格receipt接口和失败门槛，无需等待选择才能写接口/测试。
- 测试私钥可否短时驻host：当前restore函数需identity_path。推荐仅测试key短时0600受控导入、恢复后撤回，formal key永不代用；若要求零落host，用Owner设备解密/受控tmpfs流程并明确实际隔离能力。先实现拒绝formal key和单次路径验证，不索取/回传private key。
- 外部异常送达通道/接收方：未选择时monitor仍完整运行并落本地incident，明确NOT_CONFIGURED/整机失联覆盖限制；不自动建新云服务或发消息。选已有运维通道须精确授权、限流与字段收敛。
- 正式介质/钥匙保管/保留/RPO-RTO/生产发布仍在月末独立评估；不属于trial实现必须替Owner决定的事项。

## 计划自查与交接

本计划只有3个任务；schema/protocol唯一归任务1，lifetime/stop/slice归任务2，monitor/evidence/harness/LOCAL_ONLY恢复归任务3。五项Review Focus均有对应失败用例；Task2消费Task1接口，Task3消费前两者，真实source/主机激活在三者完成后串行执行。未写业务算法或完整实现，未预报RC SHA/真实PASS/起点时间。后续实施可按任务依次提交并独立审查；本轮仅交计划，无repo或主机变更。
