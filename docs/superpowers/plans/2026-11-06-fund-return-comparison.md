# Fund Return Comparison Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将已确认的人民币基金季报/年报收益与VOO、QQQM同期间人民币净值总回报对齐，持久化可复核结果，并在股票页面按偏差排序。

**Architecture:** 报告解析、基准与汇率验证、Decimal计算和检查时刻采用纯函数；公共原文、检查尝试和已计算快照追加保存。API只读已入库快照，前端只筛选排序和格式化，不补算缺失收益。新任务接入现有唯一scheduler与共享来源限流，备份合同同步兼容新增结构。

**Tech Stack:** 现有Python3.13/Django/SQLite/pypdf/httpx，Vue3/TypeScript；不新增依赖。

**Spec:** `docs/superpowers/specs/2026-11-06-fund-report-collection-design.md`，以及Owner已确认的当前聊天收益对比口径和实施要求。

## Global Constraints

- 仅现有55个人民币标普/纳指份额，23只母基金共享报告；排除美元份额和中期报告。
- 国内取报告①净值增长率；季报取过去三个月，年报取过去一年；完整自然季度/年度，份额类别分别处理。
- 基准为VOO/SP500、QQQM/NASDAQ100的NAV总回报、分红再投资；不混用市价、YTD或年化多年收益。
- 人民币基准=(1+USD回报)*期末CNY/USD/期初CNY/USD-1；偏差为国内减基准，单位百分点，绝对偏差升序为默认。
- 汇率端点采用SAFE公布的CFETS中间价，100美元报价除100，日期不晚于端点；保留实际日期。原精度保留，显示两位小数。
- 1/4/7/10月20日至月底及3月25日至4月5日，每日北京时间20点；窗口外或资料齐全后周日20点。自然日，重合去重，失败等下一槽。
- 已接受同期间基准/汇率复用，报告新版本才下载，输入变化才产生新业务快照；更正保留版本，不覆盖历史。
- 初始研究67条可比/43条缺项；QQQM2026Q3仍HOLD，两类国内份额2025全年缺项。不补造、不以零替代、不把收益偏差称作纯跟踪误差。
- 不全量测试，不关机、不延期、不关闭WU/Gate；与另一聊天串行部署，未通过精确发布审查前不切换服务器。

## Review Focus

- 份额、币种、自然期和原文日期错配必须拒绝，不能误排成表现最佳。
- 更正/同价重发及未变化原文需要确定性去重；失败与在途检查不能重放。
- PDF为不可信输入，解析工作进程无网络且有CPU/内存/页面/时间上限。
- 缺项和基准冲突时结果留空、排名排后；API与实际前端解码使用相同语义。
- 新表/原文引用不能破坏原备份前缀、投影闭包、唯一调度器和旧任务清单。

### Task 1: 时间策略和收益计算

**Files:** Create `backend/pam/jobs/report_collection_schedule.py`、`backend/pam/market/fund_return_contracts.py`；Test `backend/tests/unit/test_report_collection_schedule.py`、`backend/tests/calculation/test_fund_return_comparison.py`。

**Interfaces:** `report_check_due(at, *, report_kind, period_complete)`、`next_report_check(after, *, report_kind, period_complete)`；`period_bounds(period)`、`calculate_comparison(domestic_pct, benchmark_usd_pct, fx_start, fx_end)`返回Decimal字符串，缺项由上层明确传递。

- [ ] 测试窗口/周末/完成降频/时区及非法输入；测试1.08%与VOO2.30%、6.8109/6.7351得偏差约-0.08148086156百分点，负收益、真实零、反向汇率、非有限数拒绝。
- [ ] 运行上述定向pytest见RED，实现纯函数后同命令GREEN；连同既有collection_schedule有限回归。

### Task 2: 报告和基准解析

**Files:** Create `backend/pam/market/fund_return_parsers.py`、`backend/pam/market/fund_return_pdf_worker.py`；Test `backend/tests/unit/test_fund_return_parsers.py`。

**Interfaces:** `parse_report_catalogue(parent, body, observed_on)`返回固定范围新季/年报告元数据；`parse_domestic_report(parent, period, text)`返回按精确人民币份额分开的收益与缺项；`extract_report_pdf(body)`返回有页界文本；`parse_us_factsheet(ticker, period, text)`、`parse_fx_endpoint(body, endpoint)`返回可核准输入或明确缺项原因。

- [ ] 用已取得实际报告文本的有界片段验证3.2.1/2.2.1、中文/数字日期、A/C及人民币/美元分离、无过去一年、跨页和更正标题；不取①−③作外部基准。
- [ ] 验证QQQM无季度列时不接受YTD，VOO quarter与market-price分离，SAFE100美元归一及不晚于端点；隔离worker拒绝非PDF/超限/加密。
- [ ] RED→GREEN；离线重放现有46份真实PDF及四FX响应，无HTTP，不覆盖研究原始文件。

### Task 3: 原文、尝试与对比快照持久化

**Files:** Create `backend/pam/market/fund_return_models.py`、`backend/pam/market/fund_return_store.py`、market下一迁移；Modify `backend/pam/market/models.py`；Test `backend/tests/integration/test_fund_return_store.py`。

**Interfaces:** 追加公共原文与RawBody引用、UTC检查尝试、已计算快照；`publish_comparison(inputs, *, captured_at, write_guard)`验证代码/期/原文和哈希，业务未变复用快照；`read_comparisons(index, period, *, at)`只读提供schema所需数据。

- [ ] RED→GREEN：实际67/43覆盖、重复导入不新增业务快照、更正新增且保留原版、非法日期/身份/篡改计算拒绝、SQL更新删除拒绝。
- [ ] 初始导入工具只接受本次固定原文清单及hash，复用研究已下载内容，不触发额外采集；先在临时数据库执行。

### Task 4: 有界采集和既有调度接入

**Files:** Create `backend/pam/market/fund_return_collection.py`、`backend/pam/market/fund_return_scope.py`；Modify `backend/pam/jobs/collection_schedule.py`、`collection_scope.py`、`collection_dispatch.py`、`collection_worker.py`、`trial_runtime.py`；Test `backend/tests/integration/test_fund_return_collection.py`。

**Interfaces:** `run_fund_return_collection(*, at, store, guard, write_guard, client=None)`；新范围由独立forward setting启用，旧v1定义和未启用运行时行为保持。HTTP只允许已确认EID、Vanguard、Invesco和SAFE固定公共端点，复用EID host gate，先持久化机会再请求，拒绝重定向与安全响应。

- [ ] RED→GREEN：母基金目录去重、已接受PDF缓存、同槽/失败不重放、完成后周检、Retry-After及下一槽、源失败相互隔离。
- [ ] 验证旧任务集合与旧scope单测仍通过；不注册第二scheduler；新scope未加载时无新增网络或任务。

### Task 5: 只读API与前端合同

**Files:** Create `backend/pam/api/fund_returns.py`、`frontend/src/features/fund-returns/contracts.ts`；Modify `backend/pam/api/urls.py`；Test `backend/tests/api/test_fund_returns.py`、`frontend/src/features/fund-returns/contracts.spec.ts`。

**Interfaces:** Owner GET `/api/v1/equity/fund-returns/?index=SP500|NASDAQ100&period=2025Y|2026Q3`，schema `fund-return-comparison-v1`；返回可用期间、基准/汇率日期、报告期、代码名称类别、国内/基准收益、偏差百分点、状态和缺项原因、原文链接及版本日期。

- [ ] RED→GREEN：匿名403、非法选择400、GET不计算不采集不写库、DTO不混币种/期；前端严格解码实际后端响应，缺项为null，真实零保持0。

### Task 6: 股票页面收益对比

**Files:** Create `frontend/src/components/FundReturnComparison.vue`、`frontend/src/features/fund-returns/sort.ts`；Modify `frontend/src/views/EquityView.vue`；Test `frontend/src/features/fund-returns/comparison.spec.ts`。

- [ ] RED→GREEN：横排标普/纳指选择、季度/年度期间选择、点击偏差表头升降序，默认绝对偏差小到大，缺项排后、每页10条、切换后回首页。
- [ ] 展示人民币净值增长率、人民币美国基准回报和有符号偏差，2位小数及百分点单位；缺项中文原因和报告日期保留，来源可打开。
- [ ] 复用可见/联网60秒GET刷新及会话隔离，切换/失效响应不覆盖新选择；不动既有持仓/基金池费率排序。
- [ ] 定向vitest、vue-tsc和Vite构建，实际API解码与界面冒烟，不全量测试。

### Task 7: 备份与发布闭环

**Files:** Modify `backend/pam/backup/schema_compat.py`、`split_all_sources_contract.py`及必要的新表校验模块；Test `backend/tests/integration/test_fund_return_backup.py`；Create `docs/implementation/FUND-RETURN-COMPARISON-20261106.md`。

- [ ] RED→GREEN：新增公共表和原文依赖进入MARKET投影、旧良好schema前缀仍可读、当前样本恢复后读数一致；不新跑crypto或增加备份点。
- [ ] 一次独立整分支审查，重要问题一次修正并定向验证；保存真实限制。
- [ ] 等另一聊天释放发布窗口后核对最终线上角色和私有清单；先隔离内存图验证迁移/旧schema/实际API，再对固定输入、写集、预算、回滚和停止条件独审。
- [ ] 通过审查才串行接入，TLS/静态哈希/Owner只读DTO/唯一租约/自然排期核验；不补抓错过的历史槽。
- [ ] 更新仓库项目进度，分别标代码验证、实采、上线和开放缺项；未取得现场证明不得计作完成。

## 自查与执行口径

前一份频率计划继续作为Task1子范围。本次Owner明确要求具体实施和前后端对齐，扩展到上述闭环，不重复请求相同授权；采用当前聊天原生顺序实施，最终一次独立审查。仅运行本次有意义的定向测试，遵守Owner不全量重测要求。
