# IPCR-009 — Option-A reserve/spend-before-wire 实施计划

> **For agentic workers:** 使用 superpowers:executing-plans/test-driven-development；可并行的模块按用户授权分派，执行勾选/失败计数/日志写仓库外，不修改冻结正文。本文是 Plan V10 候选；Architecture V13 与本计划都完成 exact review、publication、普通 main 集成后才实施。

**Goal:** 实现固定来源SQLite操作账本、先消费机会及实际发包边界重新授时，在正常故障模型下阻止重复/过早请求；不开始WU-017或自动采集。

**Architecture:** 固定profile → 固定KnownFolder账本READY→SPENT_PENDING原子保留 → setup → 最后纯时间检查与立即首次HTTP write → 网络关闭 → 原子完整反馈/债务与READY → 纯strict-v1接受。BodyStore另行准入。

**Tech Stack:** 已锁定Windows CPython3.13.16、stdlib sqlite3/ctypes/socket/ssl/http.client/dataclasses、既有httpx/pytest；不新增产品依赖。普通SQLite本机VFS，journal_mode=DELETE/synchronous=EXTRA/foreign_keys=ON，busy≤5秒；不使用TxR、WAL、服务账户或HKLM。

**Spec:** 已发布 [ACR-012](../../architecture/changes/ACR-012-source05-option-a-reservation-ledger.md) / Architecture V13，exact Work `5aa3cc4598090cd6ac5576904cd763001e55c7e4`，publication `4ebf7a80631a1702becd31462652e9da24f8348e`，main integration `e93a83e3234235298c91f2301c8d6cea4410f14b`，fresh独立security PASS0。当前输入Product/Frontend V3、Architecture V13、Plan V9；原始指令起点main `31a50569c70233d7d88fd3fdc775677ae5c768e0`。新用户附件SHA256 `d54bcf81375105be6afad59fbe2db3c063bb61d58c87c450dba31d763d74884e`。本Plan候选尚须独立review/publication/main，不授予runtime实施。

## Global Constraints

- Option A包含normal bugs、并发/重复jobs、restart、crash、普通损坏、clock和普通持久化失败；仅故意当前OS用户修改本机状态不作为准入攻击模型。其他普通用户拒绝、本地私密及网络/schema安全均保留；不能把普通损坏误报成恶意篡改以跳过。
- 两个STOP Work `5f8547d6d54b743bb164ecb1a5de19e25d1a572c`、`54e0525616dfc895d0c43043b8a8b128fe154601` 不patch/retry/merge或整体cherry-pick。新runtime从本治理集成后的main独立branch开始，计数0，第三同根失败STOP；旧失败全部保留。
- 固定SOURCE05-CHINABOND-ABC-v1 / www.chinabond.com.cn，host GET/POST共用host行、pending、5秒和Retry-After；quote另3600秒、唯一local date/hour及日最多12。应用调度timezone显式固定Asia/Shanghai/version1，只表示请求策略，不证明curTimeStr时区。
- 固定TokenUser KnownFolder LocalAppData下PersonalAssetManagement/SourceBudget/v1/ledger.sqlite3，无caller/envroot或operator DB/worktree/evidence路径；bootstrap按ACR012独立首次安装marker协议，常规mode=rw，missing/损坏/未知epoch拒绝，无auto-init/reset/recovery。生产根本轮测试不得触及。
- SQLite短事务只数据库操作，无sleep/network/callback；READY→SPENT_PENDING及slot/count一起commit。SPENT_PENDING无TTL/PID自动释放；任何无wire/失败也不退款。原子completion保留spent历史、完整5/3600/Retry-After，当前进程提交确认后fresh mono计完整债务，新进程完整重等且满足UTC deadline。
- reserve commit后、实际TLS/peer setup后都取fresh clock复核同date/hour和08:00≤wall≤19:00；最后内部纯检查到首HTTP write不得夹persist/锁等待/setup/client构造或外部callback，不返回可缓存发包授权。不在19点放宽到19:59。
- UTC+monotonic双下界、highest-wall/slot fencing；Retry-After重复取更严格值，HTTP-date用wire前UTC/mono锚及当前wall中保守较早时间换算，wire期间wall前跳不能消掉delay。未知/不完整反馈保留pending或BLOCKED，invalid/溢出不裁短；新reader可见完整新READY时也必须完整重等。
- 网络只有固定HTTPS POST endpoint、traderCode0002及七string字段；DNS5/connect5/read10/total30秒，最多2MiB完整原bytes；全部DNSpublic、数字IP连接、verified TLS原host/SNI、actual peer一致；不proxy/auth/netrc/cookie/token/redirect/network retry，不日志raw/headers/异常文本。
- 严格S05-REAL-OBSERVED-STRICT-v1、既有exact issuerAcct例外/globalK02不改。issuerAcct不作业务ID/display/join/enrichment/计算。AcceptedResponse不推断行日期/币种/时区，不授予BodyStore写入。
- transport/schema准入、获批assessment入口与SOURCE05业务PASS分开；已准入transport/BodyStore及具体机会审查后允许必需安全观察，不要求业务PASS先成立。生产collector/业务发布仍待SOURCE05 PASS；本实施测试不作任何真实quote请求。
- BodyStore独立NOT_ADMITTED，SOURCE02/05 NOT_PASS，014/016/017/020及44WU/DAG前置不变；031..038formalFigmaHOLD，scheduler/cleanupDISABLED，Release/DeploymentNOT_PASSED、Gate8/9UNCLAIMED、serverNOT_AUTHORIZED。

## Review Focus

| 难点 | 必须证明的行为 / Task |
| --- | --- |
| 持久化、DNS/TLS或client setup跨整点/19/date | 实际首次HTTP write之前最后fresh gate拒绝，无补发/换slot；Task1/2/3 |
| commit抛错但已publish、rollback也失败、健康新进程 | old pending/完整new READY/拒绝，完整新READY保留全部消费/债务，不能因API抛错丢Retry-After；Task1 |
| restart/clock前跳/同hostGET清掉quote或更长反馈 | full remaining + UTC双下界，generation绑定mono观察，不裁短；Task1/3 |
| 初次bootstrap与普通missing/损坏混同 | first-install独立、并发/crash不续建，常规open绝不CREATE；Task1 |
| 伪造caller admission、响应或存储许可 | 仅受审内部入口/固定profile/transport产物被接受，BodyStore仍拒写；Task2/3 |

## Task 1 — 固定本机SQLite账本与机会政策

**Files:** Create `backend/pam/market/source05_budget_windows.py`（KnownFolder/TokenUser/minimal私密ACL/安装marker）、`source05_budget_store.py`（SQLite封闭schema、短事务CAS）、`source05_budget.py`（时钟、债务、reserve/completion政策）；Test `backend/tests/collector/test_source05_budget_policy.py`、`test_source05_budget_store.py`、`test_source05_budget_process.py`。

**Interfaces:** 生产 `reserve(role: str, *, opportunity: str | None = None)` 是context manager，唯一role为PUBLIC_GET/QUOTE_POST；quote机会ASCII `YYYY-MM-DDTHH`须与Asia/Shanghai请求策略当前小时一致。产生内部 `ReservedAttempt`，绑定opaque ID/generation/role/slot/进程线程、单次wire标志；其policy snapshot仅供内部transport最终纯检查，不公开返回可缓存grant。`BudgetUnavailable`只封闭reason。

内部 `SQLiteLedger.transaction()` 返回短事务上下文，其 `read() -> BudgetState`、`reserve(state: BudgetState, reservation: Reservation) -> None`、`complete(state: BudgetState) -> None` 仅供policy层使用；policy必须在BEGIN成功后重新读状态及fresh clock、计算纯转换，再CAS写入，退出时COMMIT。BudgetState/Reservation为封闭内部数据类，字段限ACR012身份/epoch/generation/status/消费历史/UTC及完整债务，不暴露清pending/reset布尔。生产 `reserve` 返回的ReservedAttempt提供私有 `_after_reservation_gate() -> None`、`_authorize_and_mark_wire(now: ClockSnapshot) -> None`（无I/O，只校验内部owner/slot/window及一次性标志）、`_finish(feedback: ResponseFeedback) -> None`；ClockSnapshot仅wall_ns/mono_ns，内部读取真实clock。ResponseFeedback由网络内部创建，区分安全无wire/完整headers/未知反馈，不接受公开caller布尔当证明。

常规open必须已有文件且marker/epoch/SID/schema一致。固定身份解析和首次provision是独立内部接口，测试只monkeypatch私有adapter至唯一synthetic root，不接受生产caller path/clock/provision开关。SQLite连接不跨进程共享。本次仅实现底层协调能力，不暴露真实collector/CLI/API观察入口、不执行生产provision；未来真实观察入口/具体机会需依ACR012独立审查，不靠任意bool或测试词触发。

- [ ] 先写纯policy及real SQLite负例，Expected缺模块/接口RED，保留日志；TDD缺feature不是实现根因失败。
- [ ] 实现封闭metadata/state/opportunity schema、CAS generation、unique profile/date/hour和日消费计数；hash/check/schema/field/type异常拒绝。READY→SPENT_PENDING在发包前durable，回调不在transaction中；网络前异常不grant、不refund。
- [ ] 实现KnownFolder/TokenUser固定root与最小非operator保护、mode=rw普通open、独立first-install marker INITIALIZING→SQLite封闭initialtx→READY。缺文件、空DB、缺行、marker矛盾、bootstrap中断/并发/abandoned锁拒绝，无续建或reset。
- [ ] 实现代际绑定的mono完整债务+UTC、highest-wall及消费fence；host5/quote3600彼此独立但同host全共享。保守wait在事务外且最多30秒，重读后才reserve；restart停机不抵扣，clock坏/倒退/不前进拒绝。HTTP-date按wire UTC/mono锚保守转换，重复值严格合并，invalid→BLOCKED。
- [ ] 原子complete在socket已关闭且反馈完整之后写全债务/历史+READY；no-wire安全结束亦spent。wire反馈unknown保持pending；不在异常后依赖第二次poison。commit uncertain/rollback failed调用拒绝，健康reader只能oldpending/完整合法newREADY/拒绝；合法newREADY重等全部限制。
- [ ] 真实本机SQLite/Windows测试：2及多进程竞争唯一机会、重复job、host/quote分享；restart、reserved slot、Retry-After；kill在reserve前/事务中/commit后未wire/模拟wire中/completion中；每条SQL/commit/diskfull/busy失败、raise-after-publish、rollback失败及健康子进程；普通missing/corrupt/epoch/marker各分支；operator DB/CWD/worktree变化不拆host。测试真实非operator访问拒绝，故意同SID篡改与symlink权限不作本OptionA准入条件。
- [ ] 运行新三测试文件及受影响既有合同，Expected全PASS/0skip/exit0，ordinary commit，固定实际命令/log/XML/hash；只证明预算模块，不宣称transport准入。

## Task 2 — 固定网络、最终发包gate与纯接受

**Files:** Create `backend/pam/market/source05_network.py`（网络setup/实际write/read）、`source05_acceptance.py`（纯transport/schema/security接受）、`source05_transport.py`（仅协调）；Test `backend/tests/collector/test_source05_network.py`、`test_source05_acceptance.py`、`test_source05_transport.py`。不改既有 `source05_security.py` 或其shape数据。

**Interfaces:** 对外 `fetch_quote(quotation_date: date, *, opportunity: str) -> AcceptedResponse`，调用方不能传source/root/socket/url/method/headers/auth/TLS/budget override。内部固定profile生成恰七字段，date非法在reserve前拒绝。`NetworkResult` immutable，原body/MIME/反馈值repr=False，含固定profile/request语义/capture UTC及内部构造凭据；全部未知/错误只closed reason。

内部网络setup只DNS/socket/TLS/peer，不能自动发送HTTP。私有 `_write_first_request` 在已核验TLS socket上取fresh时钟，调用无I/O的约束检查并记录单次消费，立即调用首次write；不调用可阻塞外部callback、不在gate后persist。请求剩余bytes仅完成同一请求，不retry/reconnect；发送失败按unknown feedback留pending。

协调者拥有预算context；网络socket finally关闭，完整响应headers中的全部Retry-After先归入预算反馈，再进行原子complete。未知反馈拒绝返回可接受响应。pure `accept_response(NetworkResult) -> AcceptedResponse` 只在durable完成后于预算事务外调用既有strict validator；body hash/profile/七字段request identity/capture/schema/risk marker均复核。AcceptedResponse无normalized行/issuerAcct业务字段/BodyStore admission flag，失败不泄露raw。

- [ ] 先写固定请求、network真实boundary、接受正反例RED；只synthetic quote，无真实原件或quarantine。
- [ ] 实现 bounded DNS worker（timeout后不允许后续connect）、public全候选、numeric peer pin、verified TLS固定SNI和系统信任、环境proxy/auth/cookie禁用、无redirect/retry；SSL_CERT_FILE/SSL_CERT_DIR/SSLKEYLOGFILE不得改信任或启用keylog。原header32KiB/body2MiB/closedframing约束，total30秒含setup/read且不每chunk重置，拒compression/truncation/oversize。
- [ ] 在reserve commit后及TLS后均fresh gate，用实际首次application write观察验证跨08/整点/19/date不发包；成功persist耗时、client构造、DNS/TLS delay均不得缩短host5/quote3600，反馈/complete延迟亦不缩短。
- [ ] 接受测试覆盖exact v1、issuerAcct精确例外、未知field/type/null、其他K02/敏感值、duplicate/nonfinite、MIME/截断/错hash/profile/request/capture或伪造产物。禁止raw/headers/repr/日志泄露与任何DB/BodyStore/quarantine业务写入。
- [ ] 运行新network/acceptance/coordinator与既有source05_security集合全PASS，ordinary commit并记录exactSHA；安全正例不是业务语义或storage许可。

## Task 3 — 同host GET共享、整体验证与准入

**Files:** Modify `backend/pam/market/http.py` 仅固定ChinaBond host接入PUBLIC_GET，不放宽SourceSpec/literal目标/其他host；Create `backend/tests/collector/test_chinabond_host_budget.py` 和 `docs/work-units/SOURCE05-option-a-transport-admission-next-20261015.md/json`。已知跨日期的历史测试fixture只在真实复现后作固定场景clock修正，不改生产规则或断言。

**Interfaces:** 原PublicHTTP.get API保持；ChinaBond所有GET只一次network attempt、相同host ledger/pending/Retry-After，最终实际send trace处纯时间检查，不能在trace后persist。合成transport须真实触发trace，缺trace不得伪称wire gate已证明。其他host原行为保持。

- [ ] 先写GET→POST、POST→GET、GET→GET跨实例/进程以及重复长Retry-After的RED；无按fixture字串或caller bool绕过。
- [ ] 实现最小同host adapter及反馈原子完成；所有body/schema失败亦不退机会，未完整header feedback时pending。断开/中止不会触发自动补发。
- [ ] 运行全部新增targeted/native/security和受影响collector集合；保留全部FAIL，按同root机制累计而非finding编号重命名；Expected0fail/error/skip/exit0。普通commit/push固定候选code/backend tree。
- [ ] fresh exact独立code/security review零实质；修复只能普通commit并受影响复测/复审，第三同root失败STOP。0material后才对最终受审tree运行完整backend `backend/.venv-current/Scripts/python.exe -B -m pytest -q --junitxml=<external>`，Expected0fail/error/skip/exit0，实际count不继承1946。
- [ ] 只在fresh full通过后普通main集成、核对remote/clean/全部frozen/runtime tree，才标transport ADMITTED。BodyStore、SOURCE05及WU017均不自动通过，生产scheduler/collector仍不注册。

## Task 4 — 独立BodyStore门槛与后继

本计划只定义进入BodyStore独立工作所需接口，不把它与transport实现混合：`AcceptedResponse`、来源/请求语义、hash/capture/source-business日期分离、retention owner及validation/current/history/pin保护必须形成精确pre-write合同，缺项拒写；不存在caller bool代替验证。之后另branch实施、targeted→独立review→fresh full→ordinary integration，才可BodyStore ADMITTED。原quarantine不搬。

SOURCE05十业务项继续独立闭合；新生产/存储准入后，仅具体受审approved机会可做必要观察，无轮询/历史穷举。SOURCE05 exact review PASS后才WU017；014/016同SOURCE02前置、020同全部013..019集成前置，前端formalFigma不阻断后台但仍HOLD。

## 冻结与回退

本Work仅3旧Plan正文README/WORK_UNITS/LOCAL_ACCEPTANCE_PLAN最小追加与新增IPCR009，形成PlanV10/17正文（3changed/1new/13inherited）。旧V9/16正文与manifest保留immutable Git引用；44节点/73primary/100directedges不改。受审Work不改manifest/DEVELOPMENT_STATUS/runtime/.gpt-codex，publication只metadata，普通集成后59frozen（7+35+17）逐blob核验。R0停止入口保留spent/pending/全部失败；无reset、无旧STOP复活、无scheduler/cleanup/deploy。
