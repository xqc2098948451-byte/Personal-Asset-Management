# Linux unified source wave — A–Q return

**结果：治理已发布、两组来源证据已受审集成；新共享传输根实际累计四项真实平台无关缺陷后永久STOP；早期漏计一项，第三项应停而实际第四项后停的纪律偏差明确保留。运行代码未集成，transport/BodyStore/SOURCE02/SOURCE05均未准入或PASS。** 当前计数以[计数纠正审计](LINUX-UNIFIED-SOURCE-COUNTER-AUDIT-20261015.md)及[审计JSON](LINUX-UNIFIED-SOURCE-COUNTER-AUDIT-20261015.json)为准；原[STOP及日志hash](LINUX-UNIFIED-SOURCE-STOP-20261015.json)与[说明](LINUX-UNIFIED-SOURCE-STOP-20261015.md)。本文不是runtime复核回执；fresh独立STOP/返回准确性审查及最终publication/main seal另行绑定。

### A. MAIN

Starting main `d6a31d4a48b361e633db50468322e0d957af1370`。本返回Work前已验证main/remote `3af3f0df6386575bee62f27501dafcab916dc483`、clean；本文不引用自身/未来SHA。最终main/remote/clean由后续metadata-only publication及外部 `linux-unified-evidence-20261015/final-main-seal.json` 固定，不能把Work前SHA误称最终SHA。Integrated backend `ccccfc77c8c7a7dc78e59707830e12bdd15d677d`，frontend/ops/.gpt-codex也与起点相同。ProductV4、FrontendV3、ArchitectureV15、PlanV12 FROZEN/PUBLISHED；66冻结（8+39+19），当前mismatch0，最终seal重核。无fresh full；1946PASS只为旧exact unchanged backend树历史结果。

### B. PLATFORM GOVERNANCE

PRODUCTION_PLATFORM=LINUX，Windows只作开发/测试/工具。ACR014/ArchitectureV15、IPCR011/PlanV12、MachineV2经Workc535c51的fresh独立architecture/security/maintainability与Plan/DAG review PASS/0实质，publication481f00b后普通集成。r1两个实质FAIL保留，普通修复后r2回执hash ac32dedd528d17d1e903ead56ad65c819fb592d26bfc4957ef4c0bc67760c2c9。Product/Frontend原blob不变；79需求、44WU/100边不变。WINDOWS_DEV_ONLY_DEFECT不得独立挡Linux；PLATFORM_NEUTRAL_DEFECT/LINUX_PRODUCTION_DEFECT计生产。本次四项都属platform-neutral，即使在Windows测试发现也不能排除。规则以当前用户对同新实现根的三次聚合上限为准，不按cause拆根；实际停止时点偏差另见计数审计，不能声称已遵守第三次即停。

### C. GENERIC TRANSPORT DESIGN

Root `40e20bfd1e243dcb50b86f826e48102d036cfbd9`，停止HEAD `5ff63ce7c7c8e363b7259c8ad7b454767a82f956`。草稿复用Django应用SQLite、run_short_write/BEGIN IMMEDIATE和现有registry原则；检查过WU019 lease/fencing，但未用其全局进程锁冒充每source机会。共同SourceRefreshPolicy、SourceRefreshState/SourceHostState/SourceAttempt、唯一policy/date/hour和durable send CAS；one-shot/copy走同一claim，crash消费不退款。generic official_transport使用冻结profile模型、h11现有锁定framing库、直接DNS/numeric peer/TLS/无proxy/redirect/retry/cookies/auth与有界内存。只新增h11直接依赖声明，原锁已有相同0.16.0/hash。无Registry/KnownFolder/ACL/NamedMutex/path身份/自建OS防篡改。生产profile registry仍空；未实施/admit任何基金或债券adapter。最终时间授权有未修第四项缺陷，因此设计/代码不准入。

### D. GENERIC TRANSPORT TESTS

完整pre-flight FAIL/INCOMPLETE。早期missing-host 1FAIL已计真实缺陷1；另有restart保守多等5s的更强可用性断言29PASS/1FAIL，现有证据未证明缩短最小间隔、退款或重复机会，且合同未承诺最早成功，不计生产合同缺陷（不归类缺方法/fixture），详审计。Windows中间策略/实际SQLite多进程37PASS/exit0，覆盖同fund/samebond竞争、fund+bond隔离、copied/reconstructed claim、restart/消费前后crash、禁用默认/config独立、source Retry-After、HTTP-date墙钟前跳。后续代码变化后不继承该总数。中间运输26PASS/3FAIL（同一次分类缺陷），修复子集6PASS；source last_success项在应停点后仍修复，子集2PASS。最后claim后墙钟回退1FAIL/exit1，原作者计数3存在漏计，当前审计累计真实production-related encounters4；user cap3应在last_success项触发，实际仍作了该项修复/2PASS及下一时钟反例，停止时点FAIL。08/hour/19/day、persistence/TLS延迟等部分合成用例已跑；全crash/uncertain completion/真实Linux TLS/GET/POST/peer/proxy/锁和持久故障矩阵未完成，不声称对应PASS。TLS keylog只跑过Windows构造用例，不是真实Linux握手隔离证据。LinuxCI38709028418只证明旧CI-only5242071环境/锁依赖/1946collection；未跑新rootLinux测试。不是Linux环境缺失，也不是Windows-only阻断。

### E. GENERIC TRANSPORT ADMISSION

**NOT_ADMITTED / PERMANENTLY_STOPPED / NOT_INTEGRATED**。停止纪律FAIL_PROCEDURAL_DEVIATION_DISCLOSED，不能声称第三次即停；实际第四项后封存。未做fresh独立runtime安全审查、未跑fresh完整backend，无runtime integrationSHA。后续STOP独立review只核准确性/计数/边界，不能替代runtime admission。旧四根与本新根均不修复、重试、更名或合入；不自动创建下一根。

### F. REFRESH POLICIES

Fund与Bond共同模型草稿，独立policy_id/config/version/机会/错误/反馈/metrics。两者初始Asia/Shanghai08:00:00≤wall≤19:00:00、min3600s、max12/day、enabled=false；同参数YES，预算独立YES，安全范围内config独立可变YES，均仅候选/冻结设计，不是已部署或已集成的运行配置。Retry-After不跨无关host/source污染；相同host共享更严格安全间隔。HTTP完成时间已从source last_success分出last_transport_success，语义成功须未来snapshot publisher确认。source/host pending与spent状态在DB，下一eligible/debt按source单独保存。scheduler未激活。

### G. SOURCE-02 QDII

完整QDII数量UNKNOWN，完整固定snapshot交集UNKNOWN。旧806NAV/327fundID/599display、固定精确观测交集326，以及324中报/fixed323只属观察集。新增完整Q2查询目录324行/17页；Q2−中报={018336}，中报−Q2={027379}，NAV−Q2={026492,027205,027379}。官方周度NAV与披露滞后、新设不足2月定期报告豁免、期后清算/生效解释部分差异，不能证明单日查询是全集；七个跨股票/混合/FOF法律QDII反例证明单一6020–6050筛选不是完整法律范围依据。all查询行内fundType出现literal all，字段不能独立当分类；非同时/成对比较不归因全部差异。仍缺跨类型的官方代码级覆盖/历史分类时点证据。EID HTTP仅内容候选，未获生产HTTP准入。没有重启广搜替代数据源。

### H. SOURCE-02 TARGET / SHARES

完整S&P500、Nasdaq100、total target与required OTC shares计数均UNKNOWN。13/13已知target/feeder关系与40/40manager身份保持。此前四基金法律向量007721 A007721/C007722/D022523、018043 A018043/C018044/D022525、019524 A019524/C019525/I022664、019736 A019736/C019737及019736Nasdaq100关系保持；513110只ETF目标身份，不制造OTC兄弟份额。新跨类型证据不自动增补82当前池，仍须完整法定范围/份额class-currency向量和必要current状态。未证明的missing-vector不捏造为已闭合；与完整范围不相关的行也尚无全局依据可直接剔除。

### I. SOURCE-02 CURRENT STATUS

82行保持：OFFICIAL_CURRENT_POSITIVE22；NO_CURRENT_RESTRICTION_PUBLISHED0；TEMPORARY_CURRENT_EXCLUSION27；INELIGIBLE18；UNRESOLVED15。exact unresolved：003718、003722、012860、012861、012870、012871、016452、016453、017028、017642、019175、021000、160213、161125、161130。本波未新增manager-current-direct访问/当前分类；历史证据不冒充当前重查。absence仍须当前官网成功访问且无后来限制，访问失败仍UNRESOLVED。

### J. SOURCE-02

[新证据Workfd2193f7](SOURCE02-linux-unified-evidence-20261015.md)已fresh独立准确性PASS0并普通集成，回执hash b08bb1968e0e5704b36dd3a2284261be9a15b85544714b742f2e5d660b6c5d23；58原件hash/size、324目录、7跨类型、法律和差集均核验，HTTP/非成对比较/027164目录0停止等限制保留。该review不是SOURCE02 PASS。CSRCIndexAdapter/CSRCEIDAdapter/ManagerDirectStatusAdapter未实现/准入，自动刷新及snapshot failure-safe capability未完整实证，**SOURCE02 NOT_PASS**。

### K. WU-014

NOT_IMPLEMENTED / BLOCKED_BY_SOURCE02_NOT_PASS。无本波implementation/tests/runtime review/fresh full/integration，不从受审文档推导完成。

### L. WU-016

NOT_IMPLEMENTED / BLOCKED_BY_WU014。Strategy/业务与frontend树未改；本波没有016执行约束实现或对应Strategy不变行为测试，不能把未改源码当016完成证据。无tests/review/full/integration。

### M. SOURCE-05 BUSINESS

已接受CNY仅exactABC0002现券全价scope；provider/0002/投资者buy=sellDirtyPrice、sell=buyDirtyPrice、fullprice/per100与handling-bank publication闭合事实保持。新官方ABC2026-1“文内默认北京时间”、RFQ45分钟/双边报价区分、禁交易期、2026休市完整公告未精确绑定dbiw响应，不推curTimeStr时区或接口行为。[业务Work9069ca6](SOURCE05-linux-unified-business-20261015.md)准确性独立PASS0/回执0113f82a7b2a583a1291d46642830f39d8ae6bab8d0f63af750e8140356031ed，普通集成。

| 剩余项 | 精确当前状态 | 判定 |
| --- | --- | --- |
| row business date | UNKNOWN_NULL_ONLY_OBSERVED | REQUIRED_BLOCKING |
| quotationDate→row binding | NOT_PROVEN | REQUIRED_BLOCKING |
| curTimeStr timezone | TIME_ONLY_UNZONED | REQUIRED_BLOCKING |
| empty/no quote | UNKNOWN | REQUIRED_BLOCKING |
| one-sided quote | UNKNOWN | REQUIRED_BLOCKING |
| suspension/unavailable | UNKNOWN | REQUIRED_BLOCKING |
| stale/previous quote | UNKNOWN | REQUIRED_BLOCKING |
| genuine normal cycles | 0 | REQUIRED_BLOCKING |
| holiday/nontrading response | UNKNOWN | REQUIRED_BLOCKING |

### N. BODYSTORE

SOURCE05 BodyStore NOT_ADMITTED / NOT_IMPLEMENTED_THIS_WAVE。prewrite冻结合同保留accepted transport+exactstrict-v1/sensitive验证+原rawhash/profile/requestidentity/captureUTC与source/business dates分开+retention/current/history/validation/pin/backup保护；issuerAcct排除normalized业务。无相关实现/测试/runtime review/admission，未写生产raw或搬入quarantine。现有其他来源BodyStore/retention基础不等于SOURCE05准入。

### O. SOURCE-05 / WU-017

SOURCE05 NOT_PASS，ChinaBondABCAdapter未实现/准入，九业务项/transport/所需BodyStore未闭合。WU017 NOT_IMPLEMENTED，无本波tests/review/full/integration；五类债/observed code universe/terms缺失NOT_EVALUATED等合同保持，未加入六code生产白名单或伪造YTM/Duration/DV01。未发本波真实quotePOST或新增normalcycle。

### P. WU-020 / SCHEDULER

020 NOT_ELIGIBLE / NOT_IMPLEMENTED：013/015/018/019既有集成，但014/016/017仍缺。FundRefreshJob/BondRefreshJob未实现/注册/激活；candidate policy默认enabled=false，integratedmain尚无新source policy迁移。scheduler与destructive cleanup仍DISABLED。自动刷新是冻结目标，不是本波已上线事实。

### Q. MACHINE MAINTENANCE / SYSTEM

MachineV2与Linux/shared transport/independent policies设计治理对齐，实际integrated backend/frontend/ops图未因未合入候选而虚构新路径、模型或准入；新STOP另作为外部候选失败证据，不以修改冻结图掩盖历史。完整Linux部署拓扑与final-main reconciliation/fresh architecture-security-maintainability review/final freeze仍PENDING。formal Figma未确认，031..038 HOLD；Release/Deployment NOT_PASSED；Gate8/Gate9 UNCLAIMED；server NOT_AUTHORIZED。没有OS/WSL/Docker安装、生产服务器连接/服务创建/部署或调度激活。CI/开发venv只用于获准测试。后续受审返回集成后最终seal绑定exactmain/remote/clean/66冻结，不授权新运行根。
