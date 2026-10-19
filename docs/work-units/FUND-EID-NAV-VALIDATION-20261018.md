# CSRC EID exact-share NAV source validation — 2026-10-18

研究结果：**PASS_PARTIAL_COVERAGE**。精确份额 NAV 覆盖 **27/29**；统一29条主源假设未完全成立。主源候选：`YES_WITH_GAPS`；独立审查：`PASS`。

冻结业务 `50a77fb7d42ba7a32cf25a04785de28b6cdc26d8`；origin/main `f8755c497314995171a86ea1c009ebcef819b83c`，漂移 `NONE`。程序读取最终 eligible manifest 与 NAV next input，均29条且exact code集合相同；标普500 5、纳斯达克100 24。

公开链路：[EID首页](http://eid.csrc.gov.cn/fund/disclose/index.html) → index.js → public_net_value_subpage.html/.js → getPublicFundJZInfoMore.do（GET，aoData）→ 结果code/fund.idStr → fund_detail.do的精确代码分类NAV表。首页及脚本复用已验SHA256原件；本轮NAV/详情按host串行取证。

## 覆盖与缺口

| 指数 | eligible | validated | gaps |
|---|---:|---:|---:|
| NASDAQ100 | 24 | 24 | 0 |
| SP500 | 5 | 3 | 2 |

精确身份 27；NAV missing 0；语义未闭合 0；精确身份未找到 2；technical failure 0。

- `017642` 摩根标普500美钞（USD）：Exact-code NAV query empty; anonymous identity lookup false; parent NAV page has only CNY A/C. Not a claim of absence from all EID legal documents.
- `017643` 摩根标普500美汇（USD）：Exact-code NAV query empty; anonymous identity lookup false; parent NAV page has only CNY A/C. Not a claim of absence from all EID legal documents.

上述缺口仅指本轮公开NAV查询、匿名身份查询及母基金NAV分类表未闭合；不声称EID所有法律文件均无该份额。两份额不得借用017641人民币A或019305人民币C的数值。

## 字段、日期、币种

`shareNetValue` → UNIT_NAV；`totalNetValue` → CUMULATIVE_NAV；`valuationDate` → NAV_DATE。映射由官方JS表头/renderer和每份额详情的“单位净值/累计净值/估值日期”及逐值匹配共同证明，见source-semantics。不能用未填的raiseCurrency证明币种；名称显式人民币/美元时从名称读取，否则按冻结官方精确代码身份无歧义继承，并逐条保存证据引用。

保存 270 条近期NAV样本，每个验证份额10条。raw保留查询返回的全部记录；records_available_in_query为服务端报告数，可能包含没有NAV的母基金行；earliest/latest observed仅表示本次实际取得的有效记录范围，不代表全历史深度。最新NAV日期范围 2026-10-15..2026-10-15。retrieved_at独立保存，observed lag按Asia/Shanghai日历日计算；reportSendDate为空，披露日期不补造。

即使观测到单位与累计数值相同，也保留两个字段。分类编号必须在母基金及精确代码上下文解释，例如建信2030-1010为A美元、2030-1020为A人民币，不能套全局A/C字典。结构校验检查日期、正数、Decimal类型及同日冲突；无SOURCE01重叠份额的结构校验不等于manager交叉验证。

ADMITTED_NAV_CALENDARS仍为空；不作FRESH/STALE判定，不创建freshness SLA，不套统一QDII T+n，不做FX。

## SOURCE01交叉验证

6条合同与eligible做exact-code join，重叠 3 条：016452, 017641, 019172。只读取已有官方XLS/XML原件，不新增manager网络请求。最近5个共同日期逐份额比较，共 15 个share-date配对、5 个独立日历日期。

EXACT_MATCH=15；ROUNDING_COMPATIBLE=0；MISMATCH=0；DATE_MISMATCH=0；CURRENCY_MISMATCH=0。使用Decimal，未启用容差或rounding放宽；日期交集不足会明确记录INSUFFICIENT_OVERLAP_DATES。本轮mismatch详情：[]。

## 访问纪律与使用条件

新EID请求 44；成功 43；失败 1；重试 0；复用raw 4；最小start-to-start 5.150669 秒。SOURCE01_LOCAL_READS=5（逻辑取证输入：合同、原receipt、原语义证据及两个raw；不含复算重复IO）。SOURCE01_VALIDATION_REQUESTS=0；MANAGER_NEW_NETWORK_REQUESTS=0；MANAGER_NEW_NAV_DISCOVERY_REQUESTS=0。

DUPLICATE_RAW_DOWNLOADS=0按method+normalized_url+form+body_sha256计算。017642/017643是不同POST业务查询，均返回相同false字节，raw按SHA256只存一份；不是同一请求的重复下载。每次请求及旧证据capture时间保留在manifest，缺失旧元数据保持null并保存原receipt。无第三方业务证据、登录、cookie、token或安全绕过。

SOURCE_USE_TERMS_STATUS=UNRESOLVED。robots.txt返回HTTP200的WAF拦截HTML（计EID_FAILURES=1，HTTP_2XX另计）；未重试、未执行或抓取拦截页的外部资源，随后没有EID请求。首页网站声明指向www.csrc.gov.cn，超出本轮eid-only范围，未访问。公开可访问不能证明批量/自动化获准，robots结果也不等于授权。详细HTTP结果见source-semantics及request manifest。

## 候选决策与边界

EID_NAV_PRIMARY_SOURCE_CANDIDATE=YES_WITH_GAPS（审查未PASS前保持NO，provisional结果单列）。推荐 `EID_AND_MANAGER_CROSS_CHECK_REQUIRED`：已验证覆盖可作为研究候选，但两条美元份额仍需owner安排manager来源闭合；有限窗口和3份额交叉验证不证明长期稳定性，采用前须完善持续交叉核验和失败关闭。

SOURCE02_STATUS=NOT_PASS；PRODUCTION_ADMITTED=NO。未修改SOURCE01、生产adapter、scheduler、frontend、直销冻结或投资框架。adapter实现、parser测试、来源合同准入、freshness/fail-safe/scheduler及使用条件决策留给后续阶段。PUSH=NOT_PERFORMED；MERGE=NOT_PERFORMED。

NEXT_ACTION=RETURN_TO_OWNER_FOR_EID_PLUS_MANAGER_FALLBACK_PLAN

## 产物与复算

数据表、原始证据和审查结果均受SHA256清单绑定。研究脚本和证据目录也纳入清单；哈希清单本身的SHA256在最终交付消息给出。独立审查与作者验证结果分开保存。

- [FUND-EID-NAV-VALIDATION-20261018.md](FUND-EID-NAV-VALIDATION-20261018.md)
- [FUND-EID-NAV-VALIDATION-20261018.json](FUND-EID-NAV-VALIDATION-20261018.json)
- [FUND-EID-NAV-VALIDATION-20261018-coverage.csv](FUND-EID-NAV-VALIDATION-20261018-coverage.csv)
- [FUND-EID-NAV-VALIDATION-20261018-identity-map.csv](FUND-EID-NAV-VALIDATION-20261018-identity-map.csv)
- [FUND-EID-NAV-VALIDATION-20261018-nav-samples.csv](FUND-EID-NAV-VALIDATION-20261018-nav-samples.csv)
- [FUND-EID-NAV-VALIDATION-20261018-source01-crosscheck.csv](FUND-EID-NAV-VALIDATION-20261018-source01-crosscheck.csv)
- [FUND-EID-NAV-VALIDATION-20261018-request-manifest.jsonl](FUND-EID-NAV-VALIDATION-20261018-request-manifest.jsonl)
- [FUND-EID-NAV-VALIDATION-20261018-source-semantics.json](FUND-EID-NAV-VALIDATION-20261018-source-semantics.json)
- [FUND-EID-NAV-SOURCE-CONTRACT-CANDIDATE-20261018.json](FUND-EID-NAV-SOURCE-CONTRACT-CANDIDATE-20261018.json)
- [FUND-EID-NAV-FALLBACK-NEXT-INPUT-20261018.csv](FUND-EID-NAV-FALLBACK-NEXT-INPUT-20261018.csv)
- [FUND-EID-NAV-VALIDATION-20261018-accuracy-review.md](FUND-EID-NAV-VALIDATION-20261018-accuracy-review.md)
- [FUND-EID-NAV-VALIDATION-20261018-accuracy-review.json](FUND-EID-NAV-VALIDATION-20261018-accuracy-review.json)
- [FUND-EID-NAV-VALIDATION-20261018-sha256.json](FUND-EID-NAV-VALIDATION-20261018-sha256.json)

离线复算：`python docs/work-units/FUND-EID-NAV-VALIDATION-20261018-build.py`；验证：`python docs/work-units/FUND-EID-NAV-VALIDATION-20261018-verify.py --final`。运行不新增网络请求。raw使用Git属性保留原字节；既有换行规则完整保留，新增规则仅限本包。

本Work Unit仅验证CSRC EID是否能够作为29条当前可购精确份额的统一官方NAV来源。即使29/29覆盖和语义验证通过，也只将EID提升为生产来源候选，不直接修改SOURCE01或实现生产adapter。UNIT_NAV、CUMULATIVE_NAV、NAV_DATE和currency始终分别建模；QDII披露日期不使用统一T+n假设。
