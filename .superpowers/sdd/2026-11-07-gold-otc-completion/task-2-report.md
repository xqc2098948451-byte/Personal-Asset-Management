# Task 2 实施报告

状态：DONE_WITH_CONCERNS。本地黄金只读 API、基金池、持仓/人工表单/定投精确代码展示已实施并完成定向验证、自审；未部署或进行真实认证/生产采集验收。遵守 Owner 限定：未跑全量前后端测试，未请求外部来源或生产服务器，未改个人事实、作业、备份或运行配置，未操作独立拥有的 Personal-Asset-Management worktree。

## 实际变更与接口

- `backend/pam/api/gold_pool.py`、`urls.py`：`GET /api/v1/gold/fund-pool/?kind=quarter|annual`，默认 quarter，沿用 `owner_get` 的 Owner/匿名鉴权、request_id、no-store、事务及错误边界。直接消费 `gold_store.pool(kind)` 的 `gold-fund-pool-v1`；无个人估值上下文依赖，无网络请求或写入。未知/重复参数拒绝，POST 405，匿名与非 Owner 403。
- `frontend/src/features/gold/pool.ts`：消费 Task1 实际 JSON 合同，收益/NAV/综合费率坚持十进制字符串或 null，两个独立列及两项全池期间；拒绝重复/不在目录的精确代码、类别/分组错配与跨期数据。比较使用 BigInt 十进制排序，不用 Number 转换财务文本。完整集合先筛选/排序再分页，缺失在两种方向均最后；报告偏差按绝对值，共同相对收益按带符号数值。
- `GoldFundPool.vue`：五列、全部和三个黄金分类、份额类别、搜索、每页10条、三数值列排序、最近季度/最近年度实际标签、完整期间和独立中文缺项原因。固定 B 与人民币上金所 Au99.99，不提供 A/B 选择或假金融值。按需展开官方概要费率原文，保留原文链接、报告基准文字/变更说明与共同收盘日期。
- `GoldView.vue`：黄金页接入独立市场资料资源，保留原持仓/汇总/手工维护/定投；自动刷新和保存后刷新同时更新只读池。以局部 Vue provide 的当前池元数据供后代显示，不设全局持久缓存。
- `names.ts`、`code-labels.json`、`GoldNameSource.vue`：43 精确代码的显示目录来自 Task1 无金融值目录；当前已取得 metadata 名称优先，目录只作明确标识的 fallback。显示名称资料来源及 UTC 取得日期；CNY、类别、黄金分类按精确代码显示。160719 为 BASE/未分级，未知代码不按名称模糊匹配。
- `fund-names.ts`、`HoldingsTable.vue`、`DcaTable.vue`、`ManualFactFields.vue`、`ManualConfirmationDrawer.vue`：持仓、代码输入及定投显示当前名称/分类，保持原000307显示回退。所有增强只读，不回写份额、成本、确认、计划或历史值；持仓 NAV 仍使用现有 captured gold/holdings 合同，没有从池 NAV 补算估值。
- 测试：新增 `backend/tests/api/test_gold_pool.py`、`frontend/src/features/gold/pool.spec.ts`、`frontend/tests/gold-pool.spec.ts`、`frontend/playwright.gold.config.ts`；更新 `gold.spec.ts` 的黄金池调用预期与 `tests/fixtures/read.ts` 的隔离市场资料响应。浏览器配置只开单个 preview，复用已有4173，不另起手工录入 dev server。

## TDD 与 RED 证据

按 test-driven-development 与 writing-good-tests 执行，断言针对鉴权/输出、真实组件显示与状态转换；外部边界仅替换为隔离数据，未替换业务组件。所有示例财务值仅来自测试夹具，不进入生产目录或页面 fallback。

1. 初始后端 RED（cwd `D:/PAMDIV/backend`）：

   `& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest tests/api/test_gold_pool.py -q`

   **6 failed**，均为缺 `/api/v1/gold/fund-pool/` 路由，Resolver404。实现后同命令 **6 passed in 40.67s**。

2. 初始前端 RED（cwd `D:/PAMDIV/frontend`）：`npx vitest run src/features/gold/pool.spec.ts`，缺 `./GoldFundPool.vue`，suite 失败。新增 API/组件合同测试按 brief 因缺实现失败。

3. 首轮已有组件下 RED：同命令 **3 failed / 2 passed**。其中两个实际产品缺口为 `007976` 名称未提供、人工代码输入未显示名称/类别；另一个为测试预期误写：样例同时有 007976=1.34 与161116=1.24，不能期望降序仍以161116开头，已改为独立手工核对的升/降序预期。这项不算产品 RED 证据。

4. 定投类别 RED：Node24 下 `npx vitest run src/features/gold/pool.spec.ts` → **1 failed / 6 passed**，当前官方名称已更新但定投缺黄金QDII类别。实现定投类别显示后后续批次通过。

5. 精确未分级合同 RED：同命令 → **1 failed / 7 passed**，160719 被伪造 A 类时解码未拒绝。加入目录类别/分组验证后后续批次通过。

6. 浏览器可用性 RED：`npx playwright test --config .gold-playwright.config.ts` → **1 failed**，真实长基准名称 `scrollWidth > clientWidth`，跨列覆盖；已局部允许数字列的说明文本换行。后续相同测试及最终正式配置命令均通过。

中途类型检查发现一次 `dcaFundCode` 名称拼写错误，已改回现有 `dcaCode`；不是业务功能 RED。最初浏览器启动因默认缓存目录不存在失败，后改用本机已安装 Chromium，没有下载或新安装依赖。初始部分检查使用 PATH Node22，最终以下正式检查全部使用 Node24.22.1。

## 最终有限验证命令及结果

Node 前缀：每次仅为当前 PowerShell 命令/子进程设置：

`$env:PATH='C:/Users/xqc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin;'+$env:PATH`

浏览器另设：`$env:PLAYWRIGHT_BROWSERS_PATH='C:/Users/xqc/AppData/Local/ms-playwright'`。Node **v24.22.1**；未修改系统 PATH。

后端 cwd `D:/PAMDIV/backend`：

`& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest tests/api/test_gold_pool.py tests/api/test_asset_contracts.py -k 'gold_pool or gold_is_only_captured' -q`

结果：**7 passed, 29 deselected in 46.75s**。包括新资源全部6项及直接相关既有“黄金仅捕获真实投资基金”合同；禁止 DNS 的真实只读资源调用验证没有来源请求。

前端 cwd `D:/PAMDIV/frontend`：

- `npx vitest run src/features/gold/pool.spec.ts src/features/gold/gold.spec.ts src/features/equity/fund-names.spec.ts src/features/read/asset-presentation.spec.ts src/features/manual/entry-components.spec.ts src/features/manual/manual-components.spec.ts src/features/manual/purchase-components.spec.ts` → **7 files / 87 passed**。验证数字合同、BASE、筛选排序/缺失最后/分页、独立缺项、费率原文、当前 metadata 名称一致、人工金额保持空和 captured NAV 不被池 NAV 替代，以及直接受影响的手工表单/展示回归。
- `npm run typecheck` → **exit 0**。
- `npm run build` → **exit 0**，2330 modules；产物 `index-CwlD2vIJ.css` / `index-Drvr-MYO.js`。保留项目大于500kB bundle 的既有类别警告，未扩大本任务做拆包重构。
- `npx eslint src/features/gold src/views/GoldView.vue src/features/equity/fund-names.ts src/features/read/HoldingsTable.vue src/features/read/DcaTable.vue src/features/manual/ManualFactFields.vue src/features/manual/ManualConfirmationDrawer.vue tests/gold-pool.spec.ts tests/fixtures/read.ts playwright.gold.config.ts --max-warnings 0` → **exit 0**。
- `npx playwright test --config playwright.gold.config.ts` → **1 passed (5.1s)**。1440/390：页面无横向溢出、10行分页、下一页/上一页、共同收益升降序、分类/类别/搜索、费率展开收起、手机表格横向查看两项偏差、年度无报告且不回填季度、0 pageerror。preview 由测试管理并退出；未接触真实认证账户。
- `git diff --check` → **exit 0**。

截图已人工查看桌面及手机左右两侧，长基准名称修复后不跨列。稳定本机路径（均为隔离测试数据，非真实Owner数据）：

- `D:/PAMDIV/.superpowers/sdd/2026-11-07-gold-otc-completion/task-2-screenshots/gold-pool-1440.png`
- `D:/PAMDIV/.superpowers/sdd/2026-11-07-gold-otc-completion/task-2-screenshots/gold-pool-390.png`
- `D:/PAMDIV/.superpowers/sdd/2026-11-07-gold-otc-completion/task-2-screenshots/gold-pool-390-comparisons.png`
- `D:/PAMDIV/.superpowers/sdd/2026-11-07-gold-otc-completion/task-2-screenshots/gold-pool-annual-empty-390.png`

## 自审与限制

- 自审确认新读资源只调用黄金市场资料；没有放宽原 gold/holdings 资金数字解码器，没有账户写入、个人估值补算、假金融值生产 fallback、000307 第二来源、自动持仓或定投扣款。
- 当前名称资料优先规则经过实际重命名 metadata 的持仓/定投/人工字段测试；精确43代码静态目录不冻结今后已取得的新名称。来源取得日期与 captured NAV 事实相互独立。
- 本地 browser 的认证由测试拦截响应，真实 Owner session/部署 API/E2E 尚未验证；43代码实际最新覆盖、Au99.99历史缺口、自然调度均不是本任务完成声明。
- 截图中旧参考行情模块显示 NOT_FOUND，是本浏览器隔离夹具未提供该旧接口，不是本任务修改或生产来源故障证明。基金池新接口使用 Task1 真实结构；样例端点及金额仅用于测试。
- 最终测试输出除 bundle size 警告、Playwright 环境的 NO_COLOR/FORCE_COLOR 警告外无测试失败。仅执行新功能与直接影响文件的有限检查，未重跑614项或全量后端。
- 等待控制器独立审查与后续真实接入；本报告不代表部署、来源初采或整体黄金功能验收完成。

## Task2 修复轮次 1/5 — Important I1

基线：`3c2b5984e3775b4e031660dacdaaeec5c0e77e1b`。已逐字阅读 `task-2-review-report.md` 的 I1，核对原比较器确实对 report 无条件去负号：原有升降序都是绝对值顺序，不能用于相对基准高低比较。此次仅修 I1，不扩展样式、后端、来源、运行配置或个人事实范围。

实际修复：

- `frontend/src/features/gold/pool.ts` 增加显式 `reportMode=absolute|signed`（默认 absolute），signed 模式沿用现有 BigInt 十进制比较，不去负号；共同列继续按带符号值排序，缺失始终最后。
- `GoldFundPool.vue` 保留初始报告基准偏差绝对值升序，并增加可明确选择的排序下拉框：报告绝对值升/降序、报告带符号数值升/降序、Au99.99带符号数值升/降序和费率升/降序。表头切换与选择值同步，模式/方向变化重置第一页，完整过滤集合排序后再切10行页，页脚明确当前排序口径。无额外样式修改。
- `pool.spec.ts` 使用13行正负混合与 null 数据：包含 -0.43、+0.20、-0.10，以及原始输入第11/12行的 -9.00/+8.00，明确验证默认绝对值顺序、两项偏差带符号完整升降序、缺失最后、处于第二页时换排序回第一页并包含原分页外的极值。预期代码顺序为手工排列的字面量，不由待测比较器生成。
- `tests/gold-pool.spec.ts` 增加对应的1440/390浏览器交互：默认绝对值升序、第二页切带符号排序、两项偏差升/降序、分页外极值进入第一页、null留最后；原有浏览器检查保留。

RED（cwd `D:/PAMDIV/frontend`，沿用上文 Node24.22.1 临时 PATH 前缀）：

`npx vitest run src/features/gold/pool.spec.ts` → **2 failed / 8 passed**。第一项实际得到000217/-0.10开头的绝对值顺序，预期应以008143/-9.00开头；第二项缺少“黄金基金排序”选择器。两项都在修改生产代码前真实失败。

最终覆盖检查（同 cwd、同 Node24.22.1，仅运行新功能与直接受影响的黄金测试）：

- `npx vitest run src/features/gold/pool.spec.ts src/features/gold/gold.spec.ts` → **2 files / 25 passed**。
- `npm run typecheck` → **exit 0**。
- `npm run build` → **exit 0**，2330 modules；`index-BkkKOnId.css` / `index-D4ji9dDF.js`。保留 >500kB bundle 警告，没有拆包或其它性能范围扩展。
- 设置 `$env:PLAYWRIGHT_BROWSERS_PATH='C:/Users/xqc/AppData/Local/ms-playwright'` 后 `npx playwright test --config playwright.gold.config.ts` → **2 passed (6.0s)**。复用/测试管理本地preview；无生产服务器或来源请求。
- `npx eslint src/features/gold/pool.ts src/features/gold/pool.spec.ts src/features/gold/GoldFundPool.vue tests/gold-pool.spec.ts --max-warnings 0` → **exit 0**。
- `git diff --check` → **exit 0**；Git 提示既有 LF→CRLF 工作副本转换，没有空白错误。

新增稳定截图路径：

- `D:/PAMDIV/.superpowers/sdd/2026-11-07-gold-otc-completion/task-2-screenshots/gold-signed-sort-1440.png`
- `D:/PAMDIV/.superpowers/sdd/2026-11-07-gold-otc-completion/task-2-screenshots/gold-signed-sort-390.png`

自审确认只修改上述4个前端产品/测试文件及本报告；默认排序、显式signed模式、缺失最后与分页前排序均有直接反例断言。没有重跑无关测试、后端或全量套件，没有子代理。Minor M1 的 bundle size 与 NO_COLOR/FORCE_COLOR 警告仍开放并保留准确记录；真实认证/生产数据限制保持。等待控制器对 I1 的限定复审。
