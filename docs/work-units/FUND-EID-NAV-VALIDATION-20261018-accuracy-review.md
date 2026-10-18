# Fresh Independent Accuracy Review — FUND EID NAV 20261018

审查结论：**PASS**。Reviewer：`/root/fresh_eid_accuracy_review`（独立subagent）。未发现实质问题；全部21点通过。

本审查仅使用本地冻结输入及原始响应，未联网，未运行或导入作者build/verify脚本，未修改作者脚本或生产代码。独立检查脚本完成 **3186项断言，0失败**。

程序复算输入29行/29唯一代码、全部CURRENTLY_AVAILABLE；NAV覆盖27/29（NASDAQ100 24/24，SP500 3/5）。270条近期样本全部与raw字段/位置/请求receipt相符；342条raw有效NAV通过日期、正数、类型和同日冲突检查；27份额各5个详情标签值，共135组单位/累计/估值日期逐值匹配。

SOURCE01的6条合同与eligible exact code求交得3条：016452、017641、019172。独立从已有XLS/XML重新解析，每份额最近5个共同日期用Decimal复算，共15个share-date配对、5个唯一日历日期，全部EXACT_MATCH；无rounding兼容或mismatch。

新EID请求44、复用4，最小start-to-start 5.150669秒，0retry/redirect。robots HTTP200为WAF页面，语义失败计1；之后无请求，也无外部资源抓取。N0012/N0013分别查询017642/017643，返回相同空JSON；N0042/N0043的cFundCode亦不同，返回相同false JSON。两组相同响应字节分别按SHA保存一份；按完整逻辑请求去重，duplicate raw downloads=0，44次请求计数未被合并。

| # | 审查项 | 结果 |
|---:|---|---|
| 1 | 输入exactly29条 | PASS |
| 2 | 全部来自最终CURRENTLY_AVAILABLE manifest | PASS |
| 3 | exact-share binding | PASS |
| 4 | A/C/D/I/USD不得借证 | PASS |
| 5 | UNIT_NAV字段语义 | PASS |
| 6 | CUMULATIVE_NAV独立 | PASS |
| 7 | NAV_DATE不是retrieved_at | PASS |
| 8 | QDII未套统一T+n | PASS |
| 9 | currency正确 | PASS |
| 10 | SOURCE01 overlap程序实算 | PASS |
| 11 | Decimal比较 | PASS |
| 12 | rounding规则未放宽 | PASS |
| 13 | mismatch未隐藏 | PASS |
| 14 | EID coverage可复算 | PASS |
| 15 | request间隔符合EID纪律 | PASS |
| 16 | duplicate raw download=0 | PASS |
| 17 | 没有第三方业务数据 | PASS |
| 18 | SOURCE01未修改 | PASS |
| 19 | production code未修改 | PASS |
| 20 | candidate没有production admitted | PASS |
| 21 | SOURCE02仍NOT_PASS | PASS |

两条美元缺口的判断仅适用于本轮公开NAV查询、匿名身份lookup和母基金NAV分栏：GET空结果、POST false、parent仅人民币A/C。没有把有限范围缺失说成全EID不存在，也未借人民币NAV作美元证明。

币种27条中13条来自EID名称显式人民币/美元，14条从冻结的精确代码官方身份继承；验证份额为23 CNY、4 USD，无默认CNY或FX。UNIT_NAV、CUMULATIVE_NAV、NAV_DATE、DISCLOSURE_DATE及RETRIEVED_AT分别保存；不套统一QDII T+n，不建立freshness SLA。

SOURCE01经Git clean-filter后的blob与冻结相同；生产adapter、scheduler、frontend及业务冻结未修改。父.gitattributes保留原内容，仅追加本研究包的字节保全规则。

本PASS支持研究候选 **YES_WITH_GAPS** 与推荐 **C / EID_AND_MANAGER_CROSS_CHECK_REQUIRED**。SOURCE_USE_TERMS_STATUS仍UNRESOLVED，PRODUCTION_ADMITTED仍NO，SOURCE02仍NOT_PASS。单次窗口及仅3份额manager比较不足以证明全量长期稳定性；另24个已验证份额尚无本轮manager对比。

审查时作者明示PENDING及候选NO/provisional YES_WITH_GAPS，属正常审查门槛。作者可据本PASS机械重建审查/gate/nextaction、对应叙述和hash；本PASS不覆盖原始证据、coverage、语义或生产边界的后续改动。

详细21点证据、限制与稳定产物SHA见同名JSON。独立脚本与逐项断言结果保存在 `evidence/FUND-EID-NAV-VALIDATION-20261018/reviewer-independent-check.py` 和 `reviewer-independent-check-results.json`。
