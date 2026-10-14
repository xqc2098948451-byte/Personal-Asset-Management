# SOURCE-05 单次私有隔离采集与完整结构分析

治理依据为已发布 ACR-009 / UDR-008 / IPCR-006，唯一机会在工具独立安全复核零实质并集成 main `d70e9f5262f69490d8e1bfc7784c922b4db96ba6` 后执行。工具 Work `767a7fc239c672325d14a2b556b8b59b3d10f1af`；固定收据 SHA256 `6f429ae83b274bc57e77422339fd2afbc8cf83386becad59302923f7831abecb`。原 F1/F2及prefix残余的FAIL收据保留，补充普通提交修复，无amend/rebase/force。

本次仅固定匿名七字段端点/机构0002/quotationDate2026-10-14：一次非退款机会、一次DNS解析、一次numeric TCP/POST、HTTP200、严格application/json、identity、完整269317bytes；公开DNS和peer验证通过，TLS验证、connect5/read10/wall30/host5秒/2MiB未放宽，DNS子进程在connect/wall剩余预算内可终止。没有login/auth/client cookies/proxy/redirect/date-range/retry/detail或其他端点。请求日期不当返回行业务日期。完整raw SHA256 `b58bd5aeb4023af46a54c8a97f9e0bb7b72a8d8de4139c9a9bcb854d8d571a07`，不是prefix hash。采集时刻与详细运输元数据见[唯一采集记录](SOURCE05-quarantine-capture-20261014.json)。

原文仅保存在当前用户LOCALAPPDATA独立私有quarantine，仓库、DB、BodyStore、fixtures、logs、cloud sync/backup/telemetry/chat无原值。owner-only受保护目录ACL、当前SID文件权限、无reparse/hardlink、同步/backup配置和not-content-indexed在保存及读取前核验。Windows Store命名空间可有实际路径重定向，销毁工具按父/文件native handle核验，不从字符串路径猜测；原文不在任何仓库工作树。本记录只保存允许的运输元数据和脱敏结构。外部原metadata hash与repo Git规范LF镜像域分开，源raw SHA始终原字节域。

## 精确结构与初始扫描

[完整结构清单](SOURCE05-quarantine-structure-20261014.json)基于同一原文，全12211节点遍历，没有K02早退。顶层恰好`cashBondList`、`newIssueBondList`两required non-null arrays；cash218个OBJECT，newIssue0（其未来非空对象schema未证明）。cash row唯一fieldset55个required-observed字段，36仅NULL、17STRING、2INTEGER；无其他nested对象/数组、optional-observed字段0。nullable仅据本次NULL观察，不推未来variant。每一exact字段/type/nullability/count/string长度界见清单，无raw scalar值。

唯一K02为`$.cashBondList[].issuerAcct`，218次STRING、长度11；31个distinct service identifiers的完整关联由独立离线分析复核。初始通用value-pattern0、opaque长标识0；18个高entropy string落在`bondFeatureEn`，独立全值复核确认均为英文公开分类短语，不把heuristic hit当实际秘密或一般误报证明。无动态敏感键名导出、无长subject遗漏，scan_complete=True仅指结构/启发式遍历完成。独立全raw contextual分析另扩展Bearer/Basic/JWT/private-key/secret-assignment/PAN/email/中文凭据标签，全部后续内容0命中；actual禁止材料未被发现/建立，未触发销毁。全部218行与31个公开发行主体名称组一对一关联issuerAcct，每组1标识、组间无重用；这支持institution/issuer service reference的强上下文推论，但正式编码字典、账户类型及认证能力仍UNKNOWN，不授予一般future K02豁免。详细脱敏结果见[独立内容分析](SOURCE05-quarantine-context-review-20261014.json)。本G不以heuristics或匿名HTTP单独自证public-only，也不追認旧body。

新body hash异于旧不留存报价，不能据此恢复旧HMAC、旧字段值或旧raw。只识别本次真实issuerAcct触发，不把新分析追写旧历史。全局K02/value规则保持；没有public字段白名单或allow-all。

## 后续安全/schema与业务门槛

H阶段以exact真实结构定义严格候选、合成正反fixtures并独立复核；本G并不admit生产schema。unknown fields/types/nesting、未观察的非空newIssue分支或未来nullable变化继续fail closed。实际禁止凭据/private-account数据若成立，停止raw-admission，按受审exclusive handle覆盖/flush/精确unlink并核验缺席，只保留safe metadata，SOURCE05 NOT_PASS。操作销毁不声称SSD/NTFS法证擦除。

本次quotationDate/quotationDateStr、quotationTime/quotationTimeStr、curTime每row均NULL；curTimeStr为8char STRING，但时间事件意义/date/zone未有权威绑定，仍TIME_ONLY_UNZONED。完整body不同不自动证明一次新正常发布周期；这不是accepted quote或FRESH证明。

price denominator/per100、currency、every-row business date/quotationDate binding、curTimeStr精确事件/时区、no-quote/one-sided/suspension/stale、多个真实normal cycles/holiday仍未闭合。空newIssue不是cash无报价合同；本次双侧存在不是所有单侧/暂停行为证明。不从票面100元、字段名或其他中债指数单位借值。既有provider/机构selector/投资者方向/full-price标签证据保留，不重开。

SOURCE05 NOT_PASS、BodyStore admission NO/写入0、accepted quotes0、calculation inputs0；WU017未实施，六bootstrap券不固化universe；quote-driven bond_code→五类过滤→018通用富集→完整输入才计算。SOURCE02 NOT_PASS，WU014/016未实施；WU020缺14/16/17，031..038 HOLD formal Figma；scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/Gate9 UNCLAIMED。UDR005为有界非商业用户风险接受及remaining terms uncertainty，不是来源明示许可。

本候选只有G阶段非敏感证据；53冻结正文/三个manifest/backend/frontend/ops/归档和旧证据保持。工具65 full及9affected tests为独立ops证据，不是新backend full；历史1740PASS/exit0只适用于不变backend树。本G必须fresh exact-SHA独立review零实质后普通集成，review PASS只限记录准确，不升级SOURCE05。
