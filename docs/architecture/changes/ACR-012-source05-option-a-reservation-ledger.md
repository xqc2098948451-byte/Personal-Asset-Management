# ACR-012 — SOURCE-05 Option A 与先消费机会的事务账本

Type: `ARCHITECTURE / SECURITY CHANGE / DOCS ONLY`。Starting main `31a50569c70233d7d88fd3fdc775677ae5c768e0`，backend tree `ccccfc77c8c7a7dc78e59707830e12bdd15d677d`；Product/Frontend V3、Architecture V12、Plan V9。用户2026-10-15 consolidated next-wave instruction §§38–50明确选择Option A及本轮自动继续，附件原字节SHA256 `d54bcf81375105be6afad59fbe2db3c063bb61d58c87c450dba31d763d74884e`。当前有效最后记录为ACR-011/V12；本Work形成ACR-012 / Architecture V13候选，未经fresh exact-SHA独立安全review零实质、metadata-only publication、普通main集成与独立IPCR/Plan V10对齐不得实施。用户已作明确决策，不另造同义UDR或一般再批准门。

## 1. 范围与不可继承的停止根

本记录仅替代ACR-011关于预算持久机制及时间授权的规定，其他来源/产品/前端/DAG/安全规则继承。Option A保护普通bug、重复job、并发正常进程、重启、scheduler retry、crash/recovery、普通损坏、clock变化及普通持久化失败。故意当前OS用户主动改删其Registry、files、SQLite、process state或ACL不属预算准入的对抗模型；不要求证明同SID抗篡改，不新增broker/service账户、HKLM、TxR或系统权限/服务变更。

该例外不豁免其他普通本机principal，不扩大金融凭据、私有数据、网络、Web、备份或保留权限；SYSTEM/Administrators等既有受信特权边界保持。仍须私有本机状态、最小权限与不安全位置拒绝。不能把未识别的普通损坏当恶意用户行为而略过。

| 停止根 | backend tree | 不可改写的状态 |
| --- | --- | --- |
| Wave8 `5f8547d6d54b743bb164ecb1a5de19e25d1a572c` | `2194f8c46140472b7552e62fabbcba27c402584c` | F5三次；永久STOP |
| V12/V9 layered `54e0525616dfc895d0c43043b8a8b128fe154601` | `271c4da22065576c5385d65070438329ff3c1682` | pre-wire temporal authorization staleness同根三次；永久STOP；F1 completion持久不确定性另为两次，未闭合 |

不得patch、第四修复、retry for PASS、merge或整体cherry-pick任一停止实现，也不能改名清零历史。新根从治理发布后的已集成main新建隔离branch/worktree，以SQLite原子reserve/completion和分离的最终send边界重建控制流。仅架构无关、受审且满足新合同的pure utilities/tests可复用。新根当前失败计数0；同根第1次诊断修复、第2次深入修复、第3次STOP。fixture/环境问题独立如实记录，网络外部失败不凭空算实现根因。

## 2. 最小机制比较与固定身份

| 维度 | 固定per-user SQLite（选择） | 固定per-user Registry | 已集成WU-019 |
| --- | --- | --- | --- |
| 正常原子性 | 单事务同时写pending/slot或反馈/READY，rollback journal处理crash | 普通Set/Flush无跨字段原子事务；避免free/flush/poison需额外协议 | SQLite CAS、唯一slot、fencing的模式可借鉴 |
| restart / concurrency | 持久账本、BEGIN IMMEDIATE；pending在交易外保护整个网络阶段 | mutex加持久record可行，但completion协议复杂 | lease/JobRun跟operator DB，不能直接作为固定source身份 |
| lock / crash | 短事务串行写，无锁租约超时释放机会；durable pending不会随进程退出消失 | 还需独立mutex与abandoned处理 | ProcessLock.for_database路径耦合，不直接复用其budget key |
| 兼容和测试 | Python stdlib sqlite3；真实文件、多进程、kill、失败注入可复现 | Win32专属；旧TxR返回6801，不作为fallback | run_short_write仅default Django DB且禁止网络callback，不改其语义 |
| Option A范围 | 最小私有目录/文件保护，无同SID防替换工程 | 可实现但不再因同SID对抗而选择复杂registry链 | 保持scheduler disabled，不注册SOURCE05 job |

固定profile `SOURCE05-CHINABOND-ABC-v1`，固定canonical host `www.chinabond.com.cn`，quote role `QUOTE_POST`。所有该host已准入生产GET/POST均通过同一host行、host pending与退避；quote同时通过同一profile机会行。role、operator DB、request body hash、工作目录、worktree、evidence/quarantine/BodyStore位置或调用方配置均不能产生新host预算。旧PublicHTTP的ChinaBond GET须改接此边界，其已准入literal allowlist不扩大；不能让其内存预算/自动retry成为旁路。其他host不因本记录获准。

生产固定位置为当前process TokenUser对应 `SHGetKnownFolderPath(FOLDERID_LocalAppData, flags=0, hToken=NULL)` 下的literal `PersonalAssetManagement\SourceBudget\v1\ledger.sqlite3`。不得读LOCALAPPDATA/USERPROFILE/CODEX_HOME等环境变量决定预算root，不接收caller path/root或测试注入的生产覆盖；拒绝impersonation不一致、解析失败、非本地文件系统、reparse/redirect至网络或不安全共享目录，不换fallback root。记录绑定SID、schema/epoch、profile/host，路径移动不产生新身份；Known Folder实际位置改变而旧epoch不一致时拒绝并保留证据。

自有SourceBudget目录与ledger/journal须显式受限DACL，仅当前SID及既有受信SYSTEM/Administrators有访问；拒绝普通其他principal可读写/创建/删除/改ACL的leaf与可让其替换应用目录的直接父目录。安装时验证当前用户profile的受保护边界；不能仅因同用户篡改不在范围就接受Everyone可写目录。不为同SID建立全祖先file-ID、hardlink别名防御或注册表整链native anti-tamper体系。遇异常权限/链接拒绝，不自动修ACL或换root。Native Windows正反例仍须验证跨用户边界；本Work不实施OS权限变更。

## 3. 账本、初始化与持久性

账本仅含封闭版本/身份/epoch、generation、host状态、opaque reservation ID、quote日期/hour slot、每天已消费数、最高已见wall、完成下界UTC、完整interval/Retry-After债务及安全枚举失败类型；不含raw JSON、价格、issuerAcct、headers、cookie/token、账户/资产或未验证业务日期。数值有限且有界，generation溢出拒绝。schema/字段/type/check/唯一约束、application identity及完整性检查不匹配均拒绝；可对封闭状态canonical serialization加checksum检测普通损坏，不把checksum称抗篡改证明。不得自动修复/清空/恢复旧备份账本。物理介质违背flush承诺或静默返回完全合法旧副本无法仅靠本地SQLite证明，不能宣称可抵抗任意存储回滚；可观察异常仍fail closed。

选本机SQLite rollback journal，固定 `journal_mode=DELETE`、`synchronous=EXTRA`、foreign_keys=ON，核验实际读回值；禁WAL/OFF/MEMORY、临时/in-memory账本、共享网络盘、ATTACH、extension。Python显式事务控制，`BEGIN IMMEDIATE`、`COMMIT/ROLLBACK`，busy等待有界（最多5秒），任何busy/error都不发网络、不自动重试网络。事务只DB操作；不能把socket、DNS、sleep或外部callback放进事务。SQLite返回commit成功并校验新generation后才拥有reserve。SQLite标准本地VFS及OS flush保证为持久性基础，不调用无必要的TxR或另写free/poison补偿。

正常open强制已有文件（sqlite URI `mode=rw`）；missing DB/目录、空文件、缺行/marker、损坏或未知版本一律拒绝，禁止read-missing→CREATE→zero。初始化不是fetch/acquire的分支。首次新root安装使用独立受审provisioning入口，持有固定跨进程安装锁，绑定精确SID、epoch与首次启用审查记录，且确认该SID/profile无历史初始化记录；不得把调用方`fresh=True`/`reset=True`当此证据。正常业务运行永远不调用它。

首次bootstrap先在固定 `HKEY_USERS\<TokenUser SID>\Software\PersonalAssetManagement\SourceBudgetBootstrap\v1` 写入并flush `INITIALIZING(epoch)` 的最小安装标记（固定64bit view、当前用户私密，不是第二预算）；然后创建SQLite、事务写封闭初始状态并验证；最后标记 `READY(epoch)` 并flush/readback。只有READY marker与账本epoch一致才可open。任一步失败、并发安装或crash均不自动续建/删marker；留INITIALIZING或拒绝，独立恢复审查处理。marker READY而账本missing、marker missing而账本存在、两者missing但没有首次启用证据均拒绝。该最小标记防普通丢失DB被误认为首次安装，不宣称同用户不可删除；不提供reset命令。首次初始化只可在治理/实现审查通过后的该生命周期执行，不产生真实source I/O。transport admission的fixture需独立私有测试namespace，不能触及生产SID/profile状态。

## 4. 原子状态机与实际wire边界

| 持久状态 | 允许的转换 | 请求能力 |
| --- | --- | --- |
| READY（含完整债务和已消费历史） | 短事务CAS generation→SPENT_PENDING，同时插入唯一slot/增加日消费 | 未commit成功前无能力 |
| SPENT_PENDING(id, generation, profile, host, slot) | 仅持有该次内部opaque grant的同一执行路径，在确认网络已关闭后，用一个短事务→READY或BLOCKED | 其他所有进程/重复调用均拒绝；无TTL自动释放 |
| READY + 新completion债务 | 仅在所有interval/Retry-After/clock/window/slot条件重新成立时可下一reserve | 不是无限次grant |
| BLOCKED / UNKNOWN / corrupt / missing / incomplete bootstrap | 本轮无自动恢复转换 | 所有相关host GET/POST拒绝 |

一次机会的流程封闭如下：

1. 验证固定profile、合法显式日期与真实调用入口资格。这里的准入前提须区分入口：独立transport/schema及所需BodyStore/evidence合同均已准入后，经过独立安全审查的手工assessment/observation入口，凭精确已批准机会，可在SOURCE05业务仍NOT_PASS时执行闭合语义/正常cycle所必需的观察；与其他入口同样消费固定持久预算，不能因assessment增加机会。业务发布、生产collector与WU017仍须SOURCE05 PASS；scheduler还须WU020精确启用点。资格来自真实受审入口、实际准入记录与精确机会authority，不由任意caller布尔值证明。本段本身不批准真实观察、source I/O或生产存储。读取并校验固定账本；先满足已有host/quote/Retry-After债务。等待发生在事务外，结束后必须重新读账本与fresh clock。
2. `BEGIN IMMEDIATE`后重新读当前generation、READY、完整债务与fresh clock，确定reserved date/hour slot及明确版本化应用调度timezone；检查最高wall、活动时段、quote3600秒、host5秒、Retry-After、唯一slot与日≤12。原子写SPENT_PENDING、已消费slot和日计数，commit成功并校验身份后才继续。任何结果不确定均不发请求，不退还机会。
3. **commit后再次fresh clock**，重新检查reserve仍绑定同date/hour、08:00–19:00、所有绝对deadline及monotonic下界。持久化耗时跨界则关闭本次路径，机会保持spent，绝不把T1授权带到T2。获准的无wire退出也只能走第6步保守完成，失败则留pending。
4. 在该pending保护下执行有界DNS、连接numeric public IP、TLS及actual peer检查；只setup，不发送HTTP应用请求。setup失败关闭socket，本机会仍spent。库不得在client构造、连接、TLS或重连callback中隐式发送请求。
5. **已完成实际socket/TLS setup后**，取fresh UTC+monotonic并在同一内部无外部callback的发送临界段重新判断全部时段/date/hour/债务及同grant仅一次；通过才立即执行首个HTTP application write。此临界段不得有数据库commit/flush、锁等待、DNS/TLS、sleep或client构造；任何可能阻塞的工作必须前移，写入前若有yield/排队必须重新授时。不跨调用边界返回可缓存的send授权；split/retry/reconnect都不得再send。授权时间定义为该最后检查与立即调用首write的边界，调度器任意暂停不可被称为可预测实时保证；可控阻塞绝不可夹入。流式body后续write仅完成同一个已开始请求，不是新机会。
6. 完成响应或已知失败后关闭网络，fresh读取完成clock。取 `completion_anchor >= last possible application write time`，含发送失败/无响应/失败退出；保守使用整个attempt关闭后的时间。一个事务原子写入完整host5秒债务、quote3600秒债务（quote机会）、Retry-After及最高wall，保留全部spent slot/count/quote历史和此前更严格债务，清除pending并转READY；GET完成不能覆盖/清空quote债务。有无wire都消费，不退款。解析出的反馈无效/歧义则同事务转BLOCKED。只有完整commit成功可返回accepted内存响应；不允许先把状态变free再补债务/poison。commit确认后当前进程重新从fresh monotonic计完整5/3600/反馈delay下界，只能增加保守等待，不能因数据库提交耗时而缩短本进程剩余债务；其他进程须按第5节独立重等。

SQLite reserve事务未commit而crash，恢复后旧READY仍安全，因为代码还未获得发送能力；commit后crash则pending已持久，后续拒绝。正常事务原子可见性是旧pending或完整新READY/BLOCKED，不能出现free但缺反馈；普通IOERR/rollback失败可能使connection或介质状态不确定，当前调用立即拒绝并关闭连接，不假定任何异常都保证旧pending。若commit结果含糊，当前调用拒绝且不重试；健康新连接/进程只能在SQLite成功恢复并通过全部完整性/epoch/schema/状态校验后接受原子新READY（spent历史、完整间隔及反馈同在），并独立重等完整债务，否则pending/损坏/读取异常均拒绝。任何路径不能获得比旧PENDING或完整新READY任一合法状态更早的grant。此合同明确替代V12“任何completion不确定性恒须看见pending”的更强表述；安全性以原子合法状态及完整债务为准，绝不依赖异常后第二次poison写入。

## 5. 间隔、时钟、反馈和恢复

host任意两次实际应用请求起点间隔≥5秒；同quote profile≥3600秒。**不能从reserve时刻起算可被慢持久化/DNS/TLS消耗的interval。** 第6步anchor晚于实际wire，以此anchor加完整间隔只会延后下一请求；即使completion commit很慢，也不能把下一wire提前到上一wire+interval之前。pending期间没有别的host请求可进入。无wire的机会可同样施加完整间隔，允许浪费。既有账本债务或更严格来源限制优先。

活动时段用明确配置并版本化的应用调度timezone，不能取host timezone或源curTimeStr推断。遵守UDR006 `08:00≤本地时间≤19:00`含两端；12点机会是上限，不保证全用。不得把19点扩为19:59宽限。reserved local date/hour在postcommit和TLS后两次检查均须完全一致；跨08:00、整点、19:00、日期边界即拒绝旧grant，无补发/换slot。唯一slot按profile+local date+hour约束，日消费包括所有reserve，无论成功、失败或没有wire；历史不因换DB/worktree、retry或clock变化重开。

同进程用monotonic完整interval及UTC绝对deadline双下界；墙钟前跳不能缩短monotonic等待，后跳不产生新slot。持久最高已见wall拒绝回退，fresh clock非法/非有限/单调倒退/等待不前进拒绝。跨进程/重启不比较持久化monotonic值：每个新进程从当前monotonic起对持久债务重新等完整5/3600/Retry-After剩余保守债务，同时满足原UTC deadline和最高wall；停机时间不抵扣。进程内已等时间必须绑定对应账本generation/债务身份；重新读到新completion/generation或更严格反馈，重新建立完整保守等待，不能沿用旧grant/旧债务已等时间。Retry-After HTTP-date还保存其解析时剩余完整delay，restart不能仅靠wall前跳略过；相对值同理。再次重启只可延后。时钟前跳后的已消费future slot/最高wall不因后续重启回调而重置。未知pending不适用“等满就释放”。

HTTP-date的完整delay必须在创建时就防墙钟前跳，不能仅在restart阶段保护已经算成零的债务。第4节最后发送边界取到的UTC/monotonic配对记为不可变 `wire_utc, wire_mono`，在首个应用write之前捕获；解析反馈时fresh取 `parse_utc, parse_mono`，令 `elapsed = parse_mono - wire_mono`，`conservative_now = min(parse_utc, wire_utc + elapsed)`，对合法HTTP-date `D`保存 `remaining = max(D - conservative_now, 0)` 和原绝对UTC deadline `D`。允许采用更保守的下界；不得单独以发生前跳后的 `D - parse_utc` 归零。elapsed倒退、配对缺失/不可信、非有限、溢出或日期换算不确定均保留pending/持久BLOCKED，不能当无退避。所有重复反馈取更严格限制，完整remaining与UTC deadline同第6步completion原子提交；健康新reader或restart仍从fresh monotonic完整重等remaining并满足deadline，commit抛错但已完整publish亦同。wire期间wall从10:00前跳到13:00，而1秒后收到D=12:00时，须保留至少7199秒而非0。

所有响应（含错误status、schema失败、超限/截断前可安全获取的headers）先提取并保守合并Retry-After，不记录任意headers/body。重复值取最严格合法限制，不能丢弃更长值；非法/歧义/溢出/超支持表示持久BLOCKED，不截成短delay。header未完整可知或网络中断导致服务器反馈不确定，保守保留SPENT_PENDING/转BLOCKED，不能假装没有退避恢复READY。完整响应确无该header才可无额外退避。第6步反馈事务未完成则旧pending跨进程阻断；若完整事务已publish才允许校验完整新READY且重等全部债务，不把抛错误作“反馈可以丢弃”。覆盖同host GET/POST，无需依赖进程内poison标志。

未知pending、abandoned安装锁、损坏、丢失、未知epoch、clock异常或旧备份恢复不由调用方`recover=True`、超时、重启、owner PID消失或“没有响应”清空。仅本次同一grant在内部确认已关闭网络且反馈完整的正常完成可清pending；网络仍运行时不得执行完成。跨进程恢复不在本轮实现范围，须独立可审查的证据与恢复合同；本轮保持停用，不能无上限的未知Retry-After用等3600替代。该可用性损失是允许浪费机会的保守结果。

## 6. 不放宽的网络与分层接口

`FixedProfile → OperationalLedger.reserve → setup → final_authorize_and_write_once → atomic completion → bytes → pure ResponseValidator → AcceptedResponse → 独立 BodyStore`。ledger只operational metadata；transport只网络/有限内存，不写业务DB、raw文件、quarantine或日志文本。AcceptedResponse不是quote业务准入或BodyStore写权限。

唯一quote URL `https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation`、HTTPS POST、无query。内部构造恰七string字段：合法显式`quotationDate`，`traderCode="0002"`，`bondFeature/bondNameAbbr/remTerm/sortInfoForFirstTab/sortInfoForSecondTab`均空字符串。无caller覆盖URL/method/header/institution/代理/TLS及额外参数，无detail POST、批量历史或按券拆预算。

全部DNS结果public且非empty，numeric IP直连保持原host SNI/证书与hostname校验，实际peer须public并匹配选定候选，拒绝rebinding、private、mapped绕过；一机会至多一次attempt，无自动网络retry/redirect/代理（含environment）/auth/netrc/cookies/token。DNS≤5秒、connect≤5秒、read≤10秒、全网络attempt monotonic elapsed≤30秒（含DNS/socket/TLS/read，不能每chunk重置总时限）；等待预算/持久化不授予延长活动窗口。最多2MiB完整原字节，拒绝隐式无界解压、截断与oversize，完整body才称完整hash，错误metadata封闭且不泄露headers/Set-Cookie/body。

已集成pure `source05_security.py`继续严格 `S05-REAL-OBSERVED-STRICT-v1`、MIME/JSON/duplicate/non-finite/完整闭合schema。仅固定context的 `$.cashBondList[].issuerAcct` non-null string/full ASCII letter+10digits保留 `USER_ACCEPTED_EXACT_FIELD_RESIDUAL_ROLE_RISK`，正式role UNKNOWN，禁止业务ID/join/enrichment/计算/显示/normalized business fields。其他K02、敏感值、未知field/type/null/nesting一律fail closed；预算Option A不改变此边界。

BodyStore仍独立NOT_ADMITTED：pre-write需transport接受、exact schema/sensitive验证、原字节content hash、source profile、request semantic identity、capture UTC、source/business date分离、retention owner、validation/current/history/conflict/pin/backup/read及唯一GC合同；独立实施/review准入后才可写。quarantine原件不搬入生产。SOURCE05仍NOT_PASS、10 REQUIRED_BLOCKING独立：币种、行业务日期、request date→row绑定、curTimeStr timezone、empty/no quote、单侧、暂停/不可用、stale/previous、真实正常cycle、holiday/non-trading。当前cycle0/TIME_ONLY_UNZONED，closed provider/0002/投资者双侧/全价/per100等facts不重开。

## 7. 实现验证与发布边界

Plan V10另行固定test-first实施/准入顺序。至少覆盖真实Windows本地SQLite及多进程：2进程同机会、多正常进程、duplicate job、同host GET/POST与quote预算；restart interval/Retry-After/slot；reserve前/事务中/commit后到wire/网络中/uncertain completion各crash；reserve和completion每条SQL/commit失败、disk full/锁busy/普通损坏、missing ledger/marker/初次bootstrap并发与各中断；DB/worktree/evidencepath变化不拆预算。不能只mock事务与native边界。

时间负例必须注入阻塞reserve commit、DNS/client/socket/TLS setup后跨08/整点/19/date，以及completion延迟；直接观察实际首次应用write，证明无stale授权且5/3600间隔未被setup/持久化吃掉。覆盖wall前后跳+restart、未知pending不被PID/TTL/bool释放、response Retry-After持久失败后健康子进程仍拒绝、事务失败不留下free-without-debt。特别覆盖commit抛错但实际已完整publish、rollback本身失败、断开后healthy reader及restart：只可见pending/完整新READY/拒绝，完整新READY仍必须保留spent history并重等全部5/3600/Retry-After，不得测试仅断言异常API名即算闭合旧F1。network全部DNS/TLS/peer/proxy/redirect/timeout/truncated/2MiB，schema exact v1/issuerAcct/global K02正反例照验。不要求故意同SID改删Registry/files/SQLite/ACL的anti-tamper测试；普通非operator访问拒绝及本地私密负例仍需真实Windows证据。

另须专门测试 **wire期间墙钟前跳 + Retry-After HTTP-date**：首write前锚为UTC10:00/monotonic100，1秒后parse wall13:00且反馈D=12:00，remaining不得少于7199秒；覆盖相同host GET/quote、completion正常提交与raise-after-publish、rollback失败、健康独立reader及restart，均不能退成仅等5/3600或0。断言持久remaining/deadline和实际下次write时间，未知锚须拒绝；一般clock/restart测试不替代此反例。入口测试分别证明SOURCE05 NOTPASS时已准入transport/schema/所需存储合同加真实受审观察入口/精确机会可进入预算，缺任一条件或caller bool伪造则拒绝，生产collector/WU017及scheduler门禁不被观察入口绕过。

targeted PASS + security PASS → fresh exact独立code/security review零实质 → fresh COMPLETE backend regression → 普通integration，才可能production transport ADMITTED。旧1946仅既有exact unchanged backend tree历史结果，runtime变化后不继承。transport不等于BodyStore或SOURCE05 PASS，SOURCE05 PASS后才WU017；SOURCE02→014→016及013..019→020 DAG保持。scheduler/cleanup DISABLED，031..038 formal Figma HOLD，Release/Deployment NOT_PASSED，Gate8/9 UNCLAIMED，server NOT_AUTHORIZED；本Work无真实source I/O/生产job注册。

本Work仅README/05-market-data/09-security三个旧正文最小追加与本ACR新增。V13预计35正文（3 changed / 1 new / 31 inherited），V12/34正文和原manifest保留在starting main immutable Git引用。Product/Frontend V3、Plan及.gpt-codex ARCHIVED不改。独立exact正文review后publication仅manifest/DEVELOPMENT_STATUS及必要README状态元数据，不能再改受审正文；发布与普通main集成由独立步骤执行。docs-only只核验diff/frozen inheritance/scope/runtime tree，不跑无必要full。

设计依据：SQLite [atomic commit](https://www.sqlite.org/atomiccommit.html)说明rollback journal事务及flush假设；[transactions](https://www.sqlite.org/lang_transaction.html)说明BEGIN IMMEDIATE/commit/busy边界；[synchronous](https://www.sqlite.org/pragma.html#pragma_synchronous)说明EXTRA；Python [sqlite3](https://docs.python.org/3/library/sqlite3.html)说明显式事务和URI mode=rw；Microsoft [SHGetKnownFolderPath](https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/nf-shlobj_core-shgetknownfolderpath)说明current-user Known Folder解析；[RFC9110 §10.2.3](https://www.rfc-editor.org/rfc/rfc9110.html#section-10.2.3)定义Retry-After的HTTP-date/delay-seconds形式，保守clock换算为本项目安全合同。这些是机制依据，不是本runtime或native验证已PASS。
