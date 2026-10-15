# ACR-011 — SOURCE-05 分层运输与固定来源预算

Type: `ARCHITECTURE / SECURITY CHANGE / DOCS ONLY`。Starting main `81c7ea4a27189bfc3681ff63246d365ef3682160`；Product/Frontend V3、Architecture V11、Plan V8。用户2026-10-15 consolidated instruction明确批准新架构、独立并行工作、治理审查后发布集成再实施；原附件 SHA256 `c6bfbc211f96c6b6c686d2f776b197fec07240eecac21b07a7f30fd645caff23`。本记录是 Architecture V12 候选；须 fresh exact-SHA 独立安全 review 零实质、metadata-only publication、普通 main 集成及单独 Plan 对齐才可实施。现有批准覆盖本记录限定的工程选择，无另设用户决策。

## 意图及旧设计停止边界

实现可审查的固定 SOURCE-05 网络运输和持久请求预算，预算身份不再依赖 operator DB、证据目录、worktree 或路径拼写。只解决运输、安全和证据交接；不把运输成功解释为来源业务完整或 WU-017 已获准。

旧 `source05-wave8-transport-20261014` / Work `5f8547d6d54b743bb164ecb1a5de19e25d1a572c` / backend `2194f8c46140472b7552e62fabbcba27c402584c` 永久停止，三次 F5（继承 Modify/Delete、可替换 DB 父目录、同文件普通/extended path 双 namespace）及全部失败不改写、不重试、不合并。301/702 重叠测试不构成准入。新实现从新分支和已集成 main 建立，只复用已接受的固定网络/严格 v1 安全合同；不导入旧 transport 实现或继续修其 path key。

| 责任 | 旧停止设计 | 新设计 |
| --- | --- | --- |
| 预算身份 | DB/file namespace 的 path digest | 固定 source profile + canonical host + role；host 退避另全 host 共享 |
| 持久化 | 跟随 operator DB 文件命名空间 | process TokenUser SID 固定注册表状态，与所有业务文件无关 |
| 网络 | 混合预算、文件保护和证据责任 | 只固定请求、DNS/TLS/peer/资源限制与内存 bytes |
| 校验 | 运输/原件准入容易混同 | 独立严格 v1 ResponseValidator，accepted 仅本门禁 |
| 原件 | 运输路径牵引保留 | 独立 BodyStore 服务与独立 pre-write 准入 |
| quarantine | 与运输修复交织 | assessment-only，原隔离材料不移动 |

新根因计数从0开始，旧3次保留；同一新实现根因第1次诊断修复、第2次深入修复、第3次停止。环境/fixture失败均如实记录，只有确属同根因才累加。

## Windows 持久预算方案比较

| 维度 | 固定 per-user protected file/SQLite | 固定 per-user registry（选择） |
| --- | --- | --- |
| restart / multiprocess | durable journal + 锁；需处理文件和父目录身份 | 非volatile key + 一个核验安全描述符的全局 mutex |
| atomicity / crash | SQLite事务可用，但DB/journal/父目录均须保护；fsync先于授权 | 单个 REG_BINARY record、RegFlushKey、readback先于授权；pending未完成则拒绝 |
| ACL / namespace | 必须验证整个祖先链、volume/file ID、reparse/hardlink/alias；仅canonical path不足 | handle-relative单组件打开，固定HKU/SID/64bit view；整条key链owner/DACL及REG_LINK拒绝 |
| source consistency | 固定应用root可脱离DB，但仍需证明root不能替换 | 不接受任何调用方文件路径或可选root，不存在普通/extended文件名分叉 |
| testability | 私有合成目录+真实Windows文件身份/ACL负例 | 私有合成key+真实Windows安全描述符、受限token及子进程测试 |
| Windows compatibility | stdlib SQLite可用；额外file identity/DACL Win32适配 | stdlib winreg + ctypes Win32 API，无新增依赖；非Windows拒绝 |

选择注册表是减少路径、文件身份和journal责任，不能声称注册表天然不可篡改。安全边界延续旧review：阻止非operator普通本机principal；当前operator SID、SYSTEM、Administrators属于受信特权。不能抵御同SID恶意代码、owner主动改ACL、管理员或离线hive回滚；不把这种能力伪称已实现，也不新增服务账户/HKLM broker或服务器安装。若未来要求该更强边界，须另行安全/部署治理。

## 固定身份、ACL与锁

- source profile固定 `SOURCE05-CHINABOND-ABC-v1`，canonical host固定 `www.chinabond.com.cn`，quote role固定 `QUOTE_POST`。机会身份不来自DB/目录/请求body hash；同profile跨DB、路径alias、工作目录、进程仍共用一份机会状态。
- canonical-host interval/Retry-After是所有参与该host的生产GET/POST共用状态，不能按role/profile/worker拆分。迁移既有生产ChinaBond GET到同一预算适配器，保留它们各自literal allowlist和来源准入；其他host不扩大本改动。
- 固定状态位置 `HKEY_USERS\<process TokenUser SID>\Software\PersonalAssetManagement\SourceBudget\v1`，固定64bit registry view。不得使用环境变量、HKCU impersonation映射、caller配置或文件root。逐组件handle-relative打开，使用 `REG_OPTION_OPEN_LINK` 并拒绝注册表链接；验证HKU/SID/Software和自有父链，不只leaf。
- 自有key原子创建时给显式protected DACL；owner只受信SID，非受信principal不得有写值、建子key/链接、删除、WRITE_DAC/WRITE_OWNER权限。已存在宽松/未知/链接key拒绝，不自动修复或换root。核验失败不授予请求。
- 固定 `Global\PAM.SourceBudget.v1.<SID>.<canonical-host digest>` mutex，打开既有对象也核验owner/DACL；跨session及同host各profile/role进程共用；profile/role不得进入锁名，不能因冲突/权限失败选择另一个名称。squatting只能导致fail closed。WAIT_ABANDONED视为不确定，拒绝；不静默清理pending。
- mutex覆盖读取、校验、保守等待、durable reservation、bounded network attempt和completion更新；没有并行第二机会。实际网络前仍复核clock/date与预算，不能在构造client的延迟后发出过期授权。

## 状态、时钟、崩溃和机会

账本只保存版本、固定source/host/role、机会时间标识、UTC机会timestamp、间隔/Retry-After债务、generation、pending/blocked状态；不含JSON、价格、issuerAcct、账户事实、金融持仓、headers、cookie/token或业务日期推断。记录格式和上限封闭，未知/缺字段/损坏/版本变动拒绝，不把UNKNOWN作零。

单record写入并 `RegFlushKey` 成功、readback一致后才返回一次性grant；网络attempt前先持久化pending与已消费机会。任何写入/flush/readback异常不发请求；网络后completion失败保持不确定拒绝，不能退款/删除状态。crash留下pending则后续进程拒绝，只有另行受审恢复能解除；本变更不实现预算reset命令。没有response也算消费一次，禁止自动网络retry。

同进程等待使用monotonic下界及UTC deadline，墙钟前跳不得缩短单调等待，后跳只可延后。跨restart保守重新等待存储的完整interval/backoff债务，同时满足UTC deadline；停机时间不抵扣，因此无需依赖未验证boot ID或持久monotonic可比性。再次restart可延长等待，不能缩短。clock无效、非有限、倒退、等待不前进均拒绝。Retry-After所有重复值取更严格有效值；invalid/ambiguous/超出受支持表示则持久blocked，不截断成长退避的更短值。

host最小5秒；手工显式机会最多一次attempt。为提前防止失控，新quote机会不得超过UDR006的08:00–19:00、每小时一次、每日12次上限，且这些是上限而非调度授权；同一source/hour重复机会拒绝，墙钟回退不能重新获得旧slot。只有已批准的调用路径可以请求机会，不以任意caller布尔值代表SOURCE admission。生产collector、scheduler仍不注册/启动；future WU-020才可到其精确reviewed activation点。不能用transport测试制造真实quote机会。

## 分层接口与响应

`FixedSourceProfile → SourceBudget.acquire → SafeHTTPTransport.fetch → ResponseValidator → AcceptedResponse → independent BodyStore`。

`SafeHTTPTransport`只接受一个有效显式日期并内部构造ACR007恰七字段、POST/0002/五空字符串和唯一endpoint；不接收可覆盖URL/method/header/proxy/auth/TLS或paths。全部DNS结果公网，连接到经过检查的numeric IP并保持原host的TLS SNI/证书验证，复核实际peer IP及其与候选IP一致；重绑定、IPv4-mapped/private/空解析拒绝。无redirect/proxy/auth/cookies；不持久response headers，特别不保留Set-Cookie。timeout保留connect5/read10秒并有全attempt elapsed上界；stream完整原字节最多2MiB，无隐式解压后无界放大，无retry。

网络结果只是内存中有限bytes+封闭安全metadata，不写DB、路径、quarantine、BodyStore或日志。独立validator继续调用已集成 `source05_security.py` 的exact v1及精确issuerAcct例外；未知字段/type/null/nesting、全局K02其他命中和所有敏感值继续拒绝。不返回issuerAcct作业务输出/identity/join/计算。AcceptedResponse只表示运输+schema/security接受，保留准确content hash/source profile/request semantic identity/capture time/schema version；不是业务quote、rowdate/timezone或BodyStore写权限。

BodyStore独立仍NOT_ADMITTED。写入前必须全部成立：transport接受、exact v1/schema与完整敏感验证、原字节hash、固定source profile、七字段request semantic identity、capture UTC time、明确retention owner，以及validation/current/history/conflict/backup/read/pin和唯一GC保护。任何缺项不得write；不由外部布尔值或synthetic acceptance伪造。独立BodyStore合同/实施/review/tests才可准入；不转移旧quarantine。SOURCE05业务10required独立，TIME_ONLY_UNZONED不合成datetime。

## 验证、发布和回退

单独IPCR明确模块/接口与test-first顺序。必须真实Windows验证A–L：ordinary/extended alias、不同DB、caller父替换、非operator ACL、reparse/symlink/hardlink对预算无影响、multiprocess同机会、restart退避、clock前后跳、failed write/crash、DNS/TLS/peer/no proxy/redirect/size/timeout、strict v1和K02全部负例；合成fixtures只证明本地行为，不证明SOURCE业务语义。仅mock/API shape不能冒充native ACL/持久性测试。

targeted/security→fresh exact code/security review零实质→fresh COMPLETE backend regression→普通integration，才可标记production transport ADMITTED。1946仅旧exact runtime tree历史结果，不继承。BodyStore、SOURCE05、WU017分别独立裁定；SOURCE02→014→016以及全部013..019→020的DAG不变。WU031..038仍formal Figma HOLD；Product/Frontend V3不改。

本Work仅architecture README/05-market-data/09-security追加本合同和新增ACR011；V12共34正文（3changed/1new/30inherited）。旧V11/33正文在starting main及历史manifest保留。review后publication只manifest/DEVELOPMENT_STATUS，不能改受审正文；普通集成后核对remote、全部冻结blob和runtime不变。对应IPCR另分支/提交/review/publication。R0停调用入口不reset预算、不删证据、不重开旧分支；scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/9 UNCLAIMED，server NOT_AUTHORIZED。

API依据：Microsoft [Registry Security and Access Rights](https://learn.microsoft.com/en-us/windows/win32/sysinfo/registry-key-security-and-access-rights)、[RegOpenKeyExW](https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regopenkeyexw)、[Registry Virtualization](https://learn.microsoft.com/en-us/windows/win32/sysinfo/registry-virtualization)、[RegFlushKey](https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regflushkey)、[Kernel Object Namespaces](https://learn.microsoft.com/en-us/windows/win32/termserv/kernel-object-namespaces)。这些文档支持API设计，不是本实现或native tests已PASS。
