# SOURCE-02 / SOURCE-05 第五轮有界补证

沿用户锚点 `eaf7e25d40d9d869804c222771ad68cd3ac511f4` 的已集成后继 main `03a6fe7d152aea85aa795dc5ba15f8ca02e3ff82` 继续，不回退第四轮结果。本轮新增一份南方历史公告；**SOURCE-02 / SOURCE-05 仍 NOT_PASS，WU-014/016/017 未实施**。

[机器增补](SOURCE-CLOSURE-WAVE5-EVIDENCE-20261014.json)固定两组20未决行作者 snapshot、SOURCE-05新文档发现记录、一次DNS状态检查及34项直接引用。只增加本轮证据差量，不复制旧147项包或不变CSV；[v9矩阵](SOURCE02-direct-sales-share-class-pool-20261014-v9.csv)的Git blob和有效 `wave3_classification` 均不变。当前仍82行：22 eligible、22 temporary、2当期个人直销资格排除、15 ETF、1 benchmark不符、20 unresolved；排除合计18，另5 missing。历史记录及已封存作者文件原样保留。

## SOURCE-02：三行新增历史事实，当前资格不升级

新保全[南方基金原始PDF](https://www.nffund.com/main/files/2025/01/10/033626380323.pdf)，完整52,108 bytes、`application/pdf`、SHA256 `4a42cf22e5b2ad0dcf515a5f24c3fa9362122f5166adcc7753af33880987f2f1`。该ASCII静态literal由官方搜索结果直接发现，没有拆解或解码旧DownLoader query。使用原PublicHTTP/SourceSpec一次请求；原TLS、全公网DNS、无认证/cookie/代理/跳转、2MiB、host间隔、单次尝试约束不变。

原件三页全部渲染并视觉核查，严格PDF解析、页数/加密状态/header/EOF、MIME和大小记录见机器包引用的 `pdf-integrity.json`。字体映射文本抽取乱码，未转码修补或把乱码当事实；结论定位物理原页：

| 物理页 | 本轮能支持的事实 | 不能据此推得 |
| --- | --- | --- |
| p1 / p3 | 送出及签署均为2025-01-13 | URL的2025/01/10不是公告日期 |
| p2表格、表下注、2(1)–(3) | `016452 A / 016453 C / 021000 I` 均明确纳入本公司直销渠道个人投资者的申购、定投、转换转入限制，2025-01-13起每基金账户每日每类分别合计1000元 | 不是2026当前开放/限额，不证明当前I类只有机构可买 |
| p2 2(3)–(4) | 机构及其他销售渠道另有公告，恢复大额另行公告 | 不把其他销售机构当管理人直销，不把历史规则自动延长到当前 |

新PDF的金额原文是“1000元”；精确CNY身份继承受审v9，**不把该“元”字单独当新币种证明**。作者snapshot中的 `1000CNY` 是该继承身份下的简称；“historical lawful availability”仅限公告明确纳入个人直销限制的历史事实，不是当前资格或recurring-use许可。两项说明以本机器包 `curation_qualifications` 固定，没有改写已seal作者文件。

三行仍缺7/8或后完整当前限制/生效证据链，以及最新exact legal、benchmark/target与当前class/currency/channel约束。不能从I字母推断机构专用；也不能只因2025个人直销正限额就升级为当前eligible或temporary exclusion。**本轮新增历史个人直销事实覆盖3行，当前资格事实/分类变化0、新exact行0。**

其余17行继续保留精确remaining：

- 易方达8行 `003718/003722/012860/012861/012870/012871/161125/161130`：当前个人管理人直销、精确状态/生效日，及各自法律benchmark或target仍缺。新法定报纸原版、另一指定披露报纸和联合公告目录三主机均被DNS门拒绝即关闭；同报纸主机后续literal跳过。7/23、8/22、9/23迁移提示仅为目录发现线索，无准入原件，不能推出迁移已完成或全面停止直销，不能把销售子公司当管理人直销。
- 嘉实5行 `016532/016533/016534/016535/021838`：精确current legal/benchmark/target、个人直销与精确暂停生效原件仍缺；不从A类模板、I字母或兄弟份额迁移。
- 国泰2行 `017028/160213`：最新exact legal/个人直销/当前限制原件仍缺；已关闭e主机/API不重试，旧www分页不当目标法律。
- 摩根2行 `017642/019175`：现钞自身当前销售表空白，以及当前首笔CNY/追加USD与法律USD最低额冲突分别保持；未借现汇/人民币或银行代销补齐。

逐行旧snapshot hash/locator与新remaining见两组作者记录；未把继承事实写为新观察。易方达新取证尝试是三个新literal在原DNS门拒绝、一个同失败host跳过；其余12行组只实际请求了上述南方PDF。未重复旧失败请求碰运气。

## 五missing、完整性、recurring-use / retention

`007721/018043/513110/019524/019736` 仍缺完整向量，513110经理人华泰柏瑞保持。对天弘CDN、华泰柏瑞、SSE、SZSE、NERIS、巨潮各做一次DNS-only访问状态核对，六个仍不满足全公网条件，**0 TLS / 0 HTTP跟进**。结果只说明访问阻断未变，不说明基金资格、没有新产品或覆盖完整。旧宝盈TLS/WAF等边界未绕过，没有挑战、金融cookies、代理或第三方代销取证。

完整性 **REQUIRED_BLOCKING_NOT_CLOSED**。第四轮受审40监管骨架/35已覆盖/82精确行、36注册名称命中/8未决定申请名称风险/5missing仅继承，本轮没有重算或假称刷新。申请名称风险不当已成立基金；07-01后名称匹配外成立/更名/增类、09-25后增量、两指数当前ETF全集及反向/隐名feeder、兄弟class/currency/benchmark及当前个人直销变化仍缺。本轮capture/search时刻不是权威覆盖截止，没有新complete manifest或accepted替换。

Recurring production **NOT_ADMITTED_NOT_IMPLEMENTED**：complete manifest及来源角色/端点/频率/条款边界未齐；本轮无新来源授权。缺明示许可不自动成为许可或私人事实记录全面禁止；不迁移SOURCE-01 NAV准入、SOURCE-05 UDR-005或销售子公司身份。

UDR-004为retention配置。普通normalized730天、raw180天的durable parse/provenance及历史/回放/reference/pin条件、未引用superseded universe365天，以及current/previous accepted、历史引用和pins保护不变；无DB/pins/清理/调度写入。新raw仍为私人来源评估证据。

## SOURCE-05：只查新合同，不重放K02或报价

完成9条不同于旧记录的官方域文档查询，新增合格接口合同0、必需binding闭合0。唯一不相关中债指数文档已排除，无合格literal则没有guarded GET；报价/详情/generic POST/其他业务API均0。有限搜索未发现不表示官方合同不存在。

K02实际误报 **仍不能安全证明**。沿用第四轮受审结论，没有重做离线合成检查、恢复真实字段/值/路径/HMAC、改规则或尝试新响应。首字段名触发没有检查关联值/余下内容，真实K02键与有限页面候选不相容仍为逻辑推论而非raw回放。严格生产schema **NOT_ADMITTED**；unknown expansion继续fail closed；fullraw **NOT_RETAINED**、BodyStore0/accepted quotes0/complete inputs0，ledger不变，没有新digest或正常发布周期。

仍须闭合实际字段角色/完整schema及无敏感证明、price denominator/per100、quote currency、每个返回行业务日期绑定、curTimeStr精确含义/时区、空/单侧/暂停/陈旧行为、多个真实正常周期和holiday/non-trading。请求日期/UI日期不当行日期证明，TIME_ONLY_UNZONED保持，不借中国债市惯例补值。UDR-005仍 `USER_ACCEPTED_BOUNDED_NONCOMMERCIAL_USE / RESIDUAL_TERMS_UNCERTAINTY`，非来源明示许可；六债码只作bootstrap/validation vectors。

## 审查、实施与系统状态

本候选必须fresh exact-SHA独立审查零实质后才普通集成，回执及最终main/remote核验在发布后外部seal记录；本包不自证PASS。审查通过只证明本轮增补准确，不是SOURCE-02/SOURCE-05 PASS。

仅改本增补、机器证据及DEVELOPMENT_STATUS当前摘要/附记。Product/Frontend V2、Architecture V8、Plan V5与48冻结正文不变；backend tree `b98b44f2904151f0aee7996c995145a5fd7147e9`、ops/frontend/.gpt-codex/decisions及v9不变。无新完整backend回归；历史1740PASS/exit0不改称本轮结果。

精确SOURCE-02 PASS + fresh零实质后才WU-014，再WU-016；精确SOURCE-05 PASS + fresh零实质后才WU-017，再做各自targeted tests、独立code review、fresh complete backend regression及普通integration。现WU-014/016/017未实施，WU-020仍缺前置，021→024及正式业务前端未到达。已集成WU不倒退；031..038 HOLD final Figma及V2 range/tolerance、投资现金/应急现金分母对齐。Scheduler/cleanup DISABLED；Release/Deployment NOT_PASSED；Gate8/Gate9 UNCLAIMED，无server authorization。
