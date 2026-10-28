# ACR-024 — 有界试运行运行时与证据分层

Status: CANDIDATE / NOT_PUBLISHED；Architecture V25，前版V24；UDR-011/BCR-011/IPCR-021。

Owner于2026-10-28要求“现在完成wu41、wu42，完成之后项目开始试运行，运行时长为一个月”，并明确选择“按非生产试运行口径收口 WU041/WU042；月末再逐项完成独立备份、用户验收和生产授权”。目标为Product V11 / Architecture V25 / Plan V22，Frontend V4不变；仅在受审Work、普通集成及metadata publication完成后生效。

新增明确区分的 `NON_PRODUCTION_ONE_MONTH_TRIAL_V1` 验收配置，不修改或冒充正式release的Gate1–9。WU041通过统一RC自动测试、79需求正反例和TEST06 A–T/RC02映射及独立审查后，可记 `INTEGRATED_COMPLETE_TRIAL_PROFILE`。WU042在同RC按独立的TRIAL_G1→TRIAL_G2→TRIAL_G3→TRIAL_G4→TRIAL_G5_LOCAL→TRIAL_G6→TRIAL_G7完成真实可执行试运行验收并经审查集成后，可记同样的trial-profile完成状态。TRIAL_G1来自WU041；其余属于WU042。试运行名称不能充当原formal Gate名称或PASS。

TRIAL_G5_LOCAL必须实际验证同机加密包及新空隔离目录恢复、hash/FK/业务历史与policy/pins/lifecycle/required-body、合法PRUNED与意外缺失拒绝，明确 `LOCAL_ONLY / NO_INDEPENDENT_FAILURE_DOMAIN`。本地包绝不变成独立副本；正式Gate5仍为 `BLOCKED_INDEPENDENT_COPY`，原正式Gate5对Gate6–9的阻断保留。正式Gate1的完整冻结RC/完整前置，以及正式Gate2–7原合同，在最终发布前仍须满足或以实际版本等价重新核验。

仅前瞻替换WU041/WU042“只有完整正式release资格才可计WU完成”的限制，使其本轮可按trial profile完成并为非生产观察提供准入；不删除其余业务、安全、隔离、真实测试和失败保护要求，不允许把缺工程、missing oracle、未运行、多周期未观察、unexpected skip或blocked证据记TRIAL_PASS。每个声明的试运行能力/来源必须有明确scope、admission、日期和结果，缺真实同查询日期证据的报价不得合成today/validation_pass；未admitted来源/handler继续fail-closed，不得静默缩小验收范围求绿。需补齐的工程缺口不得仅靠更改状态名称绕过。

当前完成仍为WU001–038,WU040，39/44；治理发布本身不计WU完成。WU041实际trial验收集成后才可为40/44，WU042实际trial验收集成后才可为41/44，完成集合为WU001–038,WU040–WU042，并明确两项为trial-profile资格。WU039整体、WU043、WU044保持未完成。79需求、唯一primary归属、44WU及100直接边不变，不将trial计数等同正式发布门槛全部通过。

一个月从两项trial验收完成、最终RC受审部署与真实准入记录后开始；Owner本次“完成之后开始试运行”已预先授权按该事件记录实际S，无需再重复询问起点。`review_at=expires_at=S在Asia/Shanghai增加一个日历月`，月末无同日取目标月最后日，保留当地时刻并转换UTC；不从本次治理、自动化创建或旧WU040启动日期起算。原三字段≤7天的测试profile保持有效，新一个月profile必须显式版本化、封闭字段、绑定root/RC/授权，不允许任意max_days或无期限续期。没有真实准入不得启动月计时；重大停运和观测空洞真实记录，不以日历届满冒充有效稳定运行。

本次替换UDR-002原“两个月后再决定独立副本”的最早复审安排为本轮一个月观察期结束后逐项决定；不豁免独立故障域密文副本、取回恢复、正式密钥/保留周期/RPO/RTO的实际交付。一个月没有发现问题只是稳定性证据，不自动完成WU039、不给用户代签Gate8，也不产生具体release/生产host/entry/cost/scope的Gate9。月末提交报告，再落实独立备份、用户最终验收、MMA-PREDEPLOY和独立生产授权。

沿用tencent-pam专用根、同一公网IP可信HTTPS、现ACL、合成账户/资产及已审公开来源、500GB月套餐与无新增付费资源。允许为本轮WU041/WU042必要的有界实现、隔离测试、受审非生产部署，以及受具体trial操作清单约束的已admitted公开GET/独立scheduler、合成资料持久化、仅专用演练根内安全GC、本地测试加密备份/新目录恢复和可逆故障/降级验证；不导入个人真实资产、不扩大来源/URL/抓取频率、不触碰无关项目/生产、不购买介质、不使用正式密钥、不执行运行库覆盖恢复或自动migration/VACUUM。实际操作清单须绑定exactRC、root、job/source allowlist、次数/时限/恢复点并经独立审查；缺清单或超范围一律拒绝，不以本段作无限操作权限。

scheduler平时注册默认disabled，只有精确trial activation可开启获准job；未admitted reference/freshness、无真实date proof报价或任意动态import不可启用。到期、budget guard失败、完整性/授权关键失败必须停止全部试运行业务，包括scheduler及备份worker，不能只停页面。共同硬预算及所有活动单位含monitor/停止处理器的上限总和仍≤1008MiB/单CPU100%，code/runtime4GiB、private2GiB、free至少10GiB；不加主机或费用。备份/恢复与常驻worker互斥借用预算，profile/schema只在新版本中扩展，保持旧7日兼容。

主机user-systemd监测独立于Codex运行，输出脱敏可用性、资源/磁盘、TLS、job/来源日期/失败、完整性和LOCAL_ONLY备份状态，保留日报、异常和月末报告；不记录账户值、秘密或原始响应。仅现有本对话heartbeat按小时跟进，未变保持安静，不新增产品投资/交易主动通知、邮件或第三方接收人。单机监测不能自证整机故障期间可用，缺观测须UNKNOWN并由外部跟进发现。到期停止业务、保留数据/日志、提交报告，不自动续期、购买、清理备份或部署生产。

旧manifest、规范正文、FAIL/STOP、受测版本和原始证据均保留，`.gpt-codex/**`不改。普通受审Git集成、精确树/文件绑定、最终RC适用targeted/security与完整自动回归、真实退出码/skip/xfail及fresh远端核验仍必须完成。只改计数或继承原3470/107等结果不能获得本轮TRIAL_PASS。

实现保持Caddy→静态Vue/loopback Waitress→独立SQLite。新增封闭dispatcher/activation、真实日期provider与幂等重算、日历月兼容验证、统一停止闭包、共同资源cap和轻量只读monitor；不重构业务算法。操作根与key/public recipient严格区分，测试key不构成formal key custody。
