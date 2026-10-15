# IPCR-008 — SOURCE-05 新分层运输实施计划

> **For agentic workers:** 使用 superpowers:executing-plans/test-driven-development，按下列任务test-first执行；独立子任务可按用户指令并行，整合前fresh独立安全review。执行勾选和失败账本保留仓库外，不改冻结计划正文。

**Goal:** 从新分支实现与operator文件无关的持久来源预算、固定安全运输和独立严格响应接受；不开始WU-017。

**Architecture:** 固定profile→source/host registry budget→只负责网络的SafeHTTPTransport→已有strict-v1安全validator→内存AcceptedResponse。BodyStore服务和quarantine分别独立，运输不写原件。

**Tech Stack:** 已锁定Windows CPython3.13.16、stdlib winreg/ctypes/socket/ssl/http.client、现有pytest；不新增依赖。非Windows预算明确拒绝，future Linux后续另行验证。

**Spec:** 已发布 [ACR-011](../../architecture/changes/ACR-011-source05-layered-transport-source-budget.md)，Architecture V12；starting main `a2069cc4510447069ef141991956cf00b2c5e661`。Product/Frontend V3、Plan V8为输入。本候选形成Plan V9，fresh exact安全review零实质→metadata-only publication→普通main集成后才写运行实现。

## Global Constraints

- 旧Wave8 Work `5f8547d6d54b743bb164ecb1a5de19e25d1a572c` / branch `source05-wave8-transport-20261014`永久STOP，不导入旧实现/patch/merge；新root从已集成main另建branch，旧三次失败保留，新同根因第三次STOP。
- source `SOURCE05-CHINABOND-ABC-v1` / host `www.chinabond.com.cn` / role `QUOTE_POST`固定；唯一endpoint/POST/0002/七字段及五空字符串、strict ASCII有效YYYY-MM-DD继承ACR007，不能caller覆盖。
- registry固定process TokenUser SID的HKU/Software/PersonalAssetManagement/SourceBudget/v1和KEY_WOW64_64KEY；Global mutex仅SID+canonical host+version，profile/role不入锁名。state不依赖DB/evidence/worktree/CWD/env/path。非operator普通用户无写/删/替换能力；受信operator/SYSTEM/admin边界不变。
- 整条registry祖先handle-relative打开、OPEN_LINK/REG_LINK拒绝、owner/DACL权限核验，原子protected DACL创建自有key；宽松/损坏/unknown拒绝不换root。不存在state只有原子新建key的首次初始化可创建封闭初始record；既有key缺record拒绝，不当新预算。
- 单REG_BINARY record + flush/readback在grant前；pending/机会先持久化。写入/崩溃/abandoned/malformed/未知版本拒绝，不退款/reset。账本只operational metadata，不含响应、价格、issuerAcct、账户事实或headers。
- host GET/POST共享5秒interval及更严格Retry-After；quote上限08:00–19:00/每小时一次/每日12机会，并额外持久化独立3600秒quote间隔债务；quote须同时满足host和quote下界，GET只满足host下界，不能因墙钟跳到新小时slot就提前取得quote。绝非scheduler启用。无自动network retry、无真实quote测试请求；异常也消费已保留机会。
- monotonic及UTC双下界，restart重等完整存储债务（不抵扣停机时间）；clock前跳不缩短、后跳只延长，倒退/无效/不前进拒绝。长backoff可返回不可用，不能裁短；同一长寿命process可凭已实际经过的monotonic时长逐步满足债务。重复Retry-After取严格上界；HTTP-date必须用lease的UTC/monotonic锚保守换算，wire期间墙钟前跳不能把未来退避算成0，无法解析/表示则持久blocked。
- 仅network有DNS/连接；全部DNS地址公网、连接numeric-IP且SNI/证书保持固定host、实际peer一致且公网。无redirect/proxy/auth/cookie。DNS5秒、connect5秒、read10秒、整个network attempt30秒上限；至多2MiB完整body，headers有界，拒绝非identity content encoding，原字节不隐式解压。
- schema仅已有exact v1；仅已接受issuerAcct指定path/type/ASCII形状例外；global K02和全部其他敏感检测不变。issuerAcct不作任何业务identity/display/join/计算，AcceptedResponse不含normalized业务行。
- BodyStore独立NOT_ADMITTED、无pre-write合同不得write；不动旧quarantine。SOURCE05业务10required、TIME_ONLY_UNZONED、SOURCE02、44WU/DAG和031..038formalFigmaHOLD不改；scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/9 UNCLAIMED，server NOT_AUTHORIZED。

## Review Focus

| 条件 | 期望及所属任务 |
| --- | --- |
| 同source的普通/extended文件名、不同DB及可替换父目录 | 无路径输入/分叉，真实multiprocess共用同host账本；Task1/3 |
| existing registry link、父key宽松DACL、mutex squatting/abandoned | 整链和object安全拒绝，不能换namespace；Task1 |
| restart/clock大幅前后跳、长退避、completion写失败、crash中断 | 至少保留全部债务/已消费机会，pending不清；Task1 |
| DNS重绑定、TLS失败、IPv4-mapped、peer不符、慢滴headers/body | 一次attempt内有界拒绝，不retry、无raw异常输出；Task2 |
| fake response/unknown schema/其他K02/敏感值或直接write | transport凭据和hash/context复核；无存储权限且不泄露未知内容；Task2/3 |

## Task 1 — 独立持久source/host预算

**Files:** Create `backend/pam/market/source_budget_windows.py`（Win32状态/锁/ACL）、`backend/pam/market/source_budget.py`（机会/clock/backoff规则）；Test `backend/tests/collector/test_source_budget.py`、`test_source_budget_windows.py`。

**Interfaces:** `source_budget.attempt(role: str, *, opportunity: str | None = None)` 为context manager，返回 `BudgetLease`；仅`QUOTE_POST`/`PUBLIC_GET`两固定role。quote机会ASCII `YYYY-MM-DDTHH`，须与当前Shanghai小时一致；GET只共享host退避、不借quote机会。`BudgetLease.retry_after(values: tuple[str, ...]) -> None` 只接收瞬态header值，转换为封闭数值债务，原值不保留/输出。`BudgetLease.ensure_current() -> None` 在wire attempt前检查lease ownership/generation/pending及原授权slot/date仍有效；不能把本lease刚预留的未来债务再用于拒绝自己的首次wire。`BudgetUnavailable`只给固定reason。模块单例维护每generation本process的monotonic观察锚；无caller root/store/clock/TLS覆盖参数，测试只monkeypatch内部adapter。

原生adapter内部接口 `RegistryLedger.exclusive()`、`read() -> dict`、`write(record: dict) -> None`，生产root固定。记录封闭schema含version/host/source/role、generation、pending/blocked、host UTC deadline/debt seconds、quote UTC deadline/debt seconds、已消费quote小时及每日计数；初始化先durable记录，不把existing missing当0。锁涵盖读/等待/保留/attempt/completion。原生private测试root在唯一合成key下，绝不reset或清理生产root。

- [ ] 先写纯policy负例与native不存在模块红测；运行新两测试文件，Expected: 缺接口FAIL，记录red日志，不计实现根因FAIL。
- [ ] 实现Win32 TokenUser、安全描述符/owner/有效非受信写mask核验、固定64bit/open-link整链、原子新key、Global mutex核验/有界等待、single binary flush/readback。所有OS异常转封闭拒绝；不更改已有宽松ACL。
- [ ] 实现context机会/消费/退避和generation/clock规则；每个quote的3600秒source债务和每个GET/POST的host至少5秒债务各有持久deadline/本process monotonic锚；quote等待两者上界，GET不受quote债务。slot fence外必须验证墙钟前跳新小时仍不足3600秒则拒绝。reserve pending在请求前durable，网络资源已finally关闭、正常Python unwind结束的attempt可durable completion清pending，即使HTTP/transport拒绝也绝不退还机会或已知退避；已收到的全部Retry-After必须先登记。state write/flush/readback失败、process crash未完成bookkeeping或invalid Retry-After保持pending/blocked，不能清理。completion保留退避，uncertain保持blocked；无reset/recovery入口。保守等待最多30秒，超过返回busy；之后长寿命process按实际monotonic经过时间满足债务，restart只能更严格。
- [ ] native tests实际创建私有合成registry/mutex，受限token真实尝试SET_VALUE/DELETE及父链替换应拒绝；现有宽松父链/REG_LINK/squatting/abandoned应拒绝，权限不足的测试报告失败不得skip冒充PASS。multiprocess同quote机会只获一次、restart的host及quote债务分别保留、墙钟前跳一个小时但单调仅5秒仍不得再quote、相邻slot/前跳后restart仍保留quote债务且GET不受quote1h阻塞、HTTP-date在wire期间墙钟前跳不缩短退避、os._exit pending crash阻断、write/flush/readback失败不grant。
- [ ] A/B/C/E用同source搭配普通/extended synthetic DB文件、两个DB、重建caller父、文件reparse/hardlink场景验证source状态相同；这些文件只是无关输入环境，预算API根本不接受其路径。不得只有string equality assertion。
- [ ] 运行新两文件及相关旧host预算测试，Expected: 全PASS/0skip/exit0；普通commit并固定native/targeted日志，不宣称transport准入。

## Task 2 — 固定网络与独立响应接受

**Files:** Create `backend/pam/market/source05_transport.py`（内部固定profile/只网络）、`backend/pam/market/source05_response.py`（纯响应接受）、`backend/pam/market/source05_client.py`（预算→网络→validator协调）；Test `backend/tests/collector/test_source05_transport.py`、`test_source05_response.py`。不改已接受的 `source05_security.py`/shape资源。

**Interfaces:** 内部 `SafeHTTPTransport.fetch(quotation_date: date) -> TransportResponse`，调用方不能设置endpoint/method/headers/paths/network backend；生产只由client在预算context中调用。公开 `fetch_quote(quotation_date: date, *, opportunity: str) -> AcceptedResponse`；client执行Task1的QUOTE_POST lease，临发前ensure_current，在lease内先登记全部已收到retry metadata，网络socket已finally关闭后退出lease，随后在lease外调用纯 `accept_response(response: TransportResponse) -> AcceptedResponse`；schema拒绝不变成预算未知中断。非200也须先登记已收到的Retry-After再报封闭错误。

`TransportResponse` immutable，body不进repr/log，包含原bytes、MIME、capture UTC、固定source/request semantic identity以及内部创建凭据；不含任意headers。纯validator检查精确type/内部凭据/context/hash、调用既有strict v1。`AcceptedResponse` immutable，仅完整body（repr=False）、content SHA256、固定source profile、request semantic identity、capture UTC、schema version及精确risk marker，无normalized行/issuerAcct输出、无BodyStore准入布尔。失败只有封闭reason，无上游key/value/异常文本。Python同SID进程是受信代码边界，不伪称防反射的密码学能力。

- [ ] 先写固定七字段/一次attempt/有效schema正例及所有反例，Expected: 缺模块FAIL；全用synthetic，不碰真实raw。
- [ ] stdlib verified TLS连接经过全部DNS公网检查的numeric IP，SNI/hostname固定；实际peer严格同一公网地址，拒mapped/私网/重绑定。DNS查询在有界worker中完成，timeout后不能再连接；连接/read/全attempt deadline与headers/body上限均真实生效。request禁止caller override，不发认证/cookie/proxy/redirect。
- [ ] stream完整body最多2MiB，length/chunked/encoding/header异常有界拒绝，status及Retry-After安全传给budget，不保留任意headers/异常。错误MIME/JSON/schema/sensitive一律不接受；unknown内容不日志。
- [ ] client仅协调预算→网络→pure validator，不写DB/BodyStore/quarantine、不注册collector/source/scheduler。validator正例只承认本transport/security层，不推rowdate/CNY/timezone/business PASS。
- [ ] tests覆盖DNS全候选/连接peer/TLS验证SNI/环境proxy/redirect/timeout/慢滴/2MiB/错误encoding/七字段变体/duplicate/nonfinite/unknown/K02其他敏感值/伪造receipt/hash/context/无storage side effects；Expected: 新targeted及既有source05_security全PASS，普通commit。

## Task 3 — 同host GET整合与完整准入

**Files:** Modify `backend/pam/market/http.py` 仅ChinaBond生产GET接入 `PUBLIC_GET` lease；受影响 `backend/tests/collector/test_source_contract.py`、`test_bond_contracts.py` 及新增host GET/POST交叉测试。Create `docs/work-units/SOURCE05-new-transport-admission-20261015.md/json`；外部审查/测试账本。

**Interfaces:** 原PublicHTTP/SourceSpec GET API不变；同canonical host每次wire attempt使用同budget，原literal allowlist/其他来源/请求安全合同不放宽。tests显式使用合成adapter，不能污染真实registry；不按fixture词或caller布尔绕过生产预算。

- [ ] 先写GET→POST及POST→GET interval/Retry-After跨实例/子进程红测；实现最小adapter，保留其他host行为；长backoff不能被GET旧max_retry_delay裁短或被新实例清除。
- [ ] 运行全部新增targeted/native/security及受影响collector集合；核验所有A–L有真实输出、无skip；失败按新root分类保留，旧失败不删除。普通候选commit/push，固定exact code/tree及命令/XML/log/hash。
- [ ] fresh独立code/security review检查全部scope与边界，Expected: PASS/0 material；否则普通修复、targeted、fresh受影响review，不能先准入。
- [ ] 对最终受审runtime tree运行fresh COMPLETE backend `backend/.venv-current/Scripts/python.exe -m pytest -q --junitxml=<external path>`，Expected: 0fail/error/skip/exit0并记录实际count；1946不继承。普通集成、核对remote/main/clean/frozen/runtime tree，才明确production transport ADMITTED。
- [ ] BodyStore仍NOT_ADMITTED；如进入下一独立工作，先形成精确pre-write/retention保护合同与单独implementation/review/tests，不因本任务通过而write。SOURCE05仍须十业务项及fresh source review才PASS/017；020仅全部013..019已集成后。

## 冻结与回退

本Work仅README/WORK_UNITS/LOCAL_ACCEPTANCE_PLAN追加本合同，新增IPCR008；Plan V9共16正文（3changed/1new/12inherited）。旧V8及15正文在starting main/旧manifest保留；44节点、73primary、100directedges不变。Work不改manifest/DEVELOPMENT_STATUS/runtime；fresh review后publication只manifest/状态metadata，普通集成后核验57 frozen（7+34+16）。无新用户选择、Product/Frontend不变。R0停入口保留budget和失败；无删除/reset/旧Wave8复活、无scheduler/cleanup/deploy。
