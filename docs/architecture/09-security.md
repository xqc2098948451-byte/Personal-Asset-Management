# 认证、秘密与安全

2026-10-26 **ACR-022 安全阶段候选（未发布）**：`tencent-pam` 的本地备份与运行库同机，账户入侵/磁盘故障可同时危及两者；本地加密不等于故障域分离。age 公钥与恢复私钥分离，私钥不常驻服务器；正式密钥生成、保管及恢复授权尚未完成时不得宣称正式加密备份验收。保留独立恢复身份/新空目录、非 root/最小权限/no-follow、hash/FK/历史和 required/PRESENT 验证，以及未知完整性 fail closed。具体见 [UDR-002](../decisions/UDR-002-phased-local-backup.md) 与 [ACR-022](changes/ACR-022-phased-local-backup-recovery.md)。现行已发布 V22 SEC-05 与原历史记录不因候选失效。

V19 BodyStore security candidate：[ACR-018](changes/ACR-018-bodystore-durable-write-intent-lifecycle.md)，CANDIDATE / NOT PUBLISHED。exact transport/profile/request、strict-v1 schema/security/sensitive scan及hash/MIME/size/UTC全部PASS后才durable PREPARED intent commit，再filesystem，最后atomic evidence/pin publication。无效response零intent/文件/metadata/pin；intent不保存auth/cookies/token/secret或issuerAcct business identity，既有raw exact-v1例外及禁业务边界不扩展。PREPARED/hold仍是private source evidence，operator-controlled root/access control/terms/hash verification照常，不公开/API暴露/日志输出。path/link/hash/size未知fail-closed BLOCKED_INTEGRITY，不删/覆盖/重下载/发布；untracked final hash STOP，temp单列explicit reconciliation，无scan-and-delete、TTL/PID recovery或后台cleanup。direct SOURCE_VALIDATION pin须explicit durable owner，None resolver fail closed，仅False+审计reason+existing release事务可解除。transport现为registered-profile infrastructure V1 ADMITTED，BodyStore独立NOT_ADMITTED、SOURCE05 NOT_PASS；本候选不授新来源/部署/调度权限，下方旧phase文字保留历史。

V15 governing candidate: [ACR-014](changes/ACR-014-linux-unified-source-infrastructure.md) fixes Linux production, Windows development-only, a shared GenericOfficialSourceTransport and equal-default/independent FundRefreshPolicy/BondRefreshPolicy. It prospectively supersedes Windows-only production mechanisms in ACR-011/012; platform-neutral network/time/persistence/schema safeguards continue under the exact replacement contract. Historical phase notes below retain their original time/scope. Only exact review + manifest publication + ordinary integration makes V15 effective. ProductV4/FrontendV3 remain unchanged; four old STOP roots remain immutable. New implementation is authorized only after that governance gate, with scheduler/cleanup disabled and deployment/Gates unclaimed.

ACR-012 / V13 Option A覆盖：按[ACR012](changes/ACR-012-source05-option-a-reservation-ledger.md)，只排除恶意当前 OS 用户主动改删其Registry/files/SQLite/process state/ACL的预算对抗；其他普通本机principal、网络/凭据/本地私密安全均保留。固定Known Folder私有SQLite及最小显式leaf DACL、拒绝不安全位置/权限；不再要求为同SID对抗建立祖先file identity/TxR。普通SQLite事务将已消费pending与机会历史原子落盘；响应Retry-After和READY同事务，绝无先free再flush失败补poison。持久化成功后及实际TLS setup后均fresh授时，发送临界段无阻塞持久化；普通write/commit/clock/corruption/crash不生额外机会。missing/unknown pending/不完整bootstrap拒绝，不以caller bool解除。两旧STOP及全部FAIL不改，新root第三同根失败STOP；仅此覆盖旧V12预算机制，global K02、issuerAcct精确例外、网络和BodyStore门禁不放宽。

ACR-011 / V12预算安全覆盖：按[ACR011](changes/ACR-011-source05-layered-transport-source-budget.md)，注册表root不由调用方路径/环境配置决定，固定process TokenUser SID与64bit view；handle-relative开整链、拒REG_LINK，核验owner及非受信写/建/删除/改ACL权限，显式protected DACL和安全核验的固定Global mutex。durable pending+flush/readback先于任何attempt；write/crash/abandoned/损坏不退款不reset。restart完整重等存储债务，monotonic+UTC双下界防时钟缩短，host GET/POST共享退避。非operator普通用户是对抗边界，operator同SID/SYSTEM/admin受信，不宣称抵御同SID恶意代码或离线回滚；不新增服务部署。旧三次失败保留、新root第三次同根因STOP。network/schema/BodyStore/quarantine分离，global K02和exact issuerAcct单字段例外均不放宽。

ACR-010 / V11唯一角色风险例外：按[UDR009](../decisions/UDR-009-source05-exact-issueracct-role-risk.md)和[ACR010](changes/ACR-010-source05-exact-issueracct-role-risk.md)接受一个exact issuerAcct字段的残余角色风险，绝不声称正式non-sensitive/account/auth性质已证。全部context/schema/path/type/pattern绑定齐备且独立schema/security review通过后，仅该K02角色gate受控例外；global K02和所有其他敏感检测保持，future expansion fail closed。字段仅忽略transport/schema，不进入业务输出/DB/计算/identity/joins；BodyStore、raw搬移、生产transport、SOURCE05/017不自动批准。

ACR-009 / V10 受限例外：仅一个未知schema公共响应可按[ACR-009](changes/ACR-009-source05-one-time-private-quarantine.md)暂存quarantine等待离线敏感审查，绝不扩大生产金融凭据留存权限。当前用户受限ACL、仓库外非同步/非backup目录、无日志/外传/自动备份；actual credentials/private-account material停并删除。K02全局与其他敏感规则不改；结构/角色、安全结论/strict schema/正反例与任何精确修正须fresh独立安全review，unknown仍fail closed。

Published baseline: `ARCHITECTURE_BASELINE_V1`（原 manifest / Git 引用不变）

Baseline: `ARCHITECTURE_BASELINE_V2`

Status: `FROZEN / READY FOR PUBLICATION`

本工作副本固定 [ACR-001](changes/ACR-001-market-data-rolling-retention.md) 已通过最终独立评审的 ARCHITECTURE_BASELINE_V2 冻结正文，等待单独 publication；未变更的 V1 正文按原 Git blob 继承到 V2。文中原冻结阶段/未实施记录仅代表当时阶段，本次无应用实现或部署授权。

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1`，产品发布 commit `15f1875d262234c2c550d40d114c54c40b546dd8`。

<a id="sec-01"></a>
## SEC-01 单用户本地密码

Requirement IDs: SYS-007、UI-007、OPS-007。

用户已选择本地密码登录，不依赖第三方账户。用Django Auth单owner、Argon2id密码哈希、DB-backed opaque session；没有公开注册、邮件找回、社交登录或金融账户接入。首次owner创建/遗忘密码恢复只允许本机受控运维命令交互输入，不把明文密码写入CLI参数、Git、日志或配置备份。

密码策略/登录限速采用维护的Django能力及受审查的服务端attempt表，单账户+来源IP双维度有界限速/临时cooldown、统一错误，避免永久锁死合法owner。参数部署前基于本地验证设置；不自制密码哈希。[Django password management](https://docs.djangoproject.com/en/5.2/topics/auth/passwords/)支持所选Argon2id方向。

session_id只在HttpOnly cookie，SameSite=Lax，HTTPS模式Secure；登录轮换session，注销/密码变更失效旧sessions，session具有空闲与绝对有效期且受服务端检查。单用户不意味着所有route公开或只靠隐藏URL保护。

<a id="sec-02"></a>
## SEC-02 Web 边界

Requirement IDs: SYS-006、SYS-007、SYS-008、SYS-010。

同源Caddy静态+API，CORS默认禁用跨源。POST/PUT/PATCH/DELETE必须CSRF，匿名login也用Django标准保护，不能只依赖DRF已认证请求的CSRF检查。[DRF SessionAuthentication](https://www.django-rest-framework.org/api-guide/authentication/)。

server permissions覆盖所有详细health/history/assets/config API；公开live只返回alive。统一输入schema/长度/数值/单位检查；Vue文本转义，禁止无审查HTML；CSP限制self资源、不引第三方脚本；frame-ancestors、content-type与referrer policy配置，浏览器cache的账户响应no-store。依赖更新有security review及回归，不开放Django debug/admin公网入口。

高影响与策略preview token短时一次性，绑定owner/session/内容hash/旧revision；并发重放或伪造confirmed布尔不能保存。归档不物理删除。没有account-import/upload任意URL、交易、金融API或notification endpoint。

<a id="sec-03"></a>
## SEC-03 HTTPS、本机与服务器

Requirement IDs: OPS-007、OPS-DEPLOY-001。

ACR-021 / BCR-008 候选生效后，发布前真实安全验收地点为隔离 Linux 测试环境：Caddy 受控 HTTPS 入口、Waitress 只绑定 127.0.0.1、scheduler 无监听端口且默认禁用、独立 SQLite/密钥/非生产数据、专用非 root 身份和最小权限。公网默认关闭；入口和 TLS 信任须在独立测试部署授权中明确，不自动写入系统全局 root trust。未获信任前 loopback HTTP 仅用于开发调试，不能宣称 Gate2 或 HTTPS 安全场景 PASS。旧本地 production-like 表述在 immutable 旧基线保留。

未来Linux采用Caddy公网/用户授权私有入口HTTPS，后端loopback，DB与raw/backup不在web根目录；systemd非root专用service owner，Caddy只给必要bind权限，指定ALLOWED_HOSTS/CSRF origins和可信proxy header来源，拒绝直接访问backend和伪造转发头。[Caddy HTTPS说明](https://caddyserver.com/docs/automatic-https)是配置方向；实际DNS/主机/证书验证在未来授权阶段完成。

任何公网测试入口与未来正式生产入口分别需要独立 Owner 授权与必要网络限制，登录保护不等于任意开放主机权限。TLS/会话/CSRF、loopback 绑定及备份权限在隔离 Linux Gate2–7 中实际验证；真实来源、scheduler、GC/retention cleanup、backup/restore 与破坏性故障各需额外操作授权，不以安装 Caddy 本身宣称通过，也不从测试部署推导正式生产 Gate9。

<a id="sec-04"></a>
## SEC-04 Configuration / Secrets 与采集安全

Requirement IDs: SYS-007、SYS-008、OPS-001、OPS-002。

分层：immutable策略参数（DB versions）、非秘密运维配置（typed版本文件/DB配置）、秘密（Django secret key、owner凭据哈希、备份加密密钥）。秘密以当前用户/专用service owner受限文件注入，不入Git、不出API、不在运行日志，server secret独立于local。

绝对不保存金融账户密码、OTP、Cookie/Token、银行/券商/基金账户凭证。公开collector仅允许review后的anonymous host，拒绝任意用户URL、防SSRF/本地网络访问/重定向到非允许host；过滤cookie/auth header，不绕过认证/反爬，不从银行App调用隐藏API。

raw market evidence是来自公开来源的不可执行私有系统文件，采用hash命名、安全路径、size/MIME限制；PDF仅为公共合同/披露解析，不是账户PDF导入。加密备份密钥不与备份包同介质明文存放；本地DB/原始证据与密码hash同样视为私有系统资料。

公开来源不使已保存 raw evidence 成为公开系统文件；metadata/body 仍为私有系统资料，只能使用受控 evidence 根目录内由 body identity/hash 解析的安全路径。retention service 是唯一授权 market observation/evidence 删除边界，须验证资格、pins、body references 与 backup/read lease；没有 UI/API/collector 任意删除能力，也不接受用户任意路径或文件删除。路径解析必须验证实际目标仍在受控根内，不能用路径穿越或链接逃逸扩大删除范围。完整权限与生命周期合同见 [ACR-03](changes/ACR-001-market-data-rolling-retention.md#acr-03-确定性-gc-资格与并发保护)、[ACR-07](changes/ACR-001-market-data-rolling-retention.md#acr-07-raw-evidence-metadatabody-与内容寻址)。

<a id="sec-05"></a>
## SEC-05 恢复与安全验证边界

Requirement IDs: SYS-010、HIST-003、OPS-DEPLOY-001。

restore在隔离目录执行，禁外网采集、scheduler与发布任务，恢复后轮换/清除session；灾难恢复若secret丢失可新建Django key并重新登录，不将session有效性作为必须恢复资产的前提。

恢复完整性要求覆盖账户/业务事实、strategy/audit、snapshots/reports/amendments、自足紧凑历史 artifact manifests、当前 retained market inputs、pinned/required evidence、所有标记 PRESENT 的 evidence body，以及 retention/pin/lifecycle metadata；按备份包 manifest 核对 hash/FK、业务绑定、所需输入与可用性，不能只检查 DB 可打开。具体一致性保护和验证见 [BR-02](11-backup-recovery.md#br-02)、[BR-05](11-backup-recovery.md#br-05)。

备份 cutoff 前按 retention 合同合法 GC 的 market observation/body 或显式 PRUNED body 为预期缺席，不因该缺席单独判 restore FAIL；必须同时证明历史 artifact/current/pinned 要求仍完整且 lifecycle 与包一致。PRESENT / required / pinned evidence 意外缺失、hash 损坏或保护 metadata 不一致仍是 restore/integrity failure；不能将丢失的必要证据改标 PRUNED 来通过恢复。历史完整性不要求普通 snapshot/report 复制全部旧行情序列，精确 replay 只对显式保留完整输入的范围验收。

本轮不生成用户密码/secret、证书、系统信任、数据库或安全配置。登录选择已确认；本机CA信任、备份保管、未来服务器成本/入口为README中列出的重大用户决策，未决项不能静默假设已批准。
