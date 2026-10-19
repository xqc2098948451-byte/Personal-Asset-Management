# Owner NAV required-scope policy — 2026-10-18

本记录是 WU-013/source-validation 的 Owner applicability addendum，不是新正式 WU，不修改官方市场事实或任何份额业务身份/状态。Owner 决定：美元份额 NAV 不需要确认。CNY 必须确认，USD 不要求，其他币种须返回 Owner 决定。

所有计数由同名离线 audit 脚本从冻结 eligible CSV 和原 EID coverage 精确 code/class/currency join 生成，未进行新 EID/管理人 NAV 请求。

| 字段 | 程序计算值 |
| --- | ---: |
| TOTAL_CURRENTLY_AVAILABLE_SHARES | 29 |
| NAV_REQUIRED_SHARES (CNY) | 23 |
| NAV_NOT_REQUIRED_USD_SHARES | 6 |
| NAV_REQUIRED_EID_VALIDATED | 23 |
| NAV_REQUIRED_GAPS | 0 |
| OTHER_CURRENCY_SHARES | 0 |
| NAV_REQUIRED_SCOPE_STATUS | CLOSED |
| EID_NAV_REQUIRED_SCOPE_COVERAGE | 100_PERCENT |
| 原始全可购观测覆盖 | 27/29 |
| FALLBACK_REQUIRED_FOR_OWNER_NAV_SCOPE | 0 |

USD 六份额（由输入计算）：012751, 012753, 017642, 017643, 019174, 019175。其中 4 条已验证、2 条未闭合。017642/017643 的 EID exact identity/NAV 未闭合观测保持，不写成验证通过；六份额均保留 CURRENTLY_AVAILABLE、原直销状态、class 和 USD 币种。

提示中的 27 required / 2 USD 不是实算结果。当前适用范围闭合不表示所有29份额 EID 全覆盖，也不赋予来源或生产准入。原 fallback 两码均不要求确认，USD manager NAV discovery 不再安排。

WU-013 当前已集成状态保持。Implementation README 明确旧计划状态为历史，当前状态优先；.gpt-codex 是已暂停治理的历史材料，不新建授权对象。此记录不重开 WU-013，不改 SOURCE01、冻结计划/架构正文、SOURCE02 gate 或既有 NAV 原件。

输入的不可变 commit/path/SHA256、逐份额原业务字段和独立 NAV observation/applicability 字段见同名 JSON、[FUND-NAV-REQUIRED-SCOPE-20261018.csv](FUND-NAV-REQUIRED-SCOPE-20261018.csv) 及 [FUND-EID-NAV-VALIDATION-20261018-owner-scope-reconciliation.json](FUND-EID-NAV-VALIDATION-20261018-owner-scope-reconciliation.json)。原始文件不改写。
