# WU-030 — Shared Manual Confirmation Forms

Branch: `wu-030-manual-confirmation-ui`; starting main
`22a0fc0e9cd4070c783393d5ff4223f73b25b7dc`.

执行依据为冻结 WU-030、FE-04、DM-04、API-03 与用户持续执行授权。
冻结计划中的历史 `PLANNED / NOT AUTHORIZED` 是原计划快照；本文件只记录普通实现与验证，
不创建 Framework 授权对象，不宣称 release Gate 或真实账户验收完成。

## 实现边界

- 四模块共用 `ManualConfirmationDrawer`、`ChangePreview`、`HighImpactDialog`，由资产页调用者
  提供 module/period/as-of 与共享 transport。没有新增主导航或数据记录页；完整资产页留在
  WU-032 至 WU-035。测试入口只存在于 `frontend/tests/fixtures`，未进入生产路由或生产 HTML。
- 上次确认时间与事实截至日期分别显示。上月事实只读；沿用按钮只建立当前标签页的未提交草稿。
  基金份额、金额、债券原始份数/每份面值保持精确文本；债券转换必须显式填写单位来源，
  不默认每份面值 100。Pending 用途仍属于现金，DCA 只记录当前计划。
- 服务端返回的完整原值/新值、分类、日期与对象名称可比较；preview/hash/binding/challenge
  作为不透明绑定原样保存。高影响保存先打开独立确认对话框，第二次明确操作才发送 commit。
  编辑或过期清除旧 preview；没有 `confirmed=true`、自动写 retry 或单击假二次确认。
- 409 保留原始内存草稿和基线，读取并显示最新事实，由用户明确采用新基线后重新预览。
  最新读取失败可显式重试，不悄悄覆盖草稿。重新打开有草稿的抽屉也比较原基线与最新 generation。
- 写响应丢失/离线保存保留原 body、key 和绑定，显式重试前先 GET 当前确认结果；已接受则以
  完整确认元数据解析成功，否则只重放原 body/key。处理中或结果未知时锁定草稿，避免重建意图。
- 归档使用既有 archive preview/commit，保留历史事实并让当前 DCA inactive；归档项只读。
  没有删除、卖出、金融连接、上传、交易入口或新增后端/schema。
- 闭合 v1 DTO admission 校验已知模块/意图/单位/精度/枚举、原始 baseline、完整选中对象摘要、
  精确 candidate 语义、当前 DCA 与归档自动停用、完整确认元数据。不同 JSON 属性顺序与合法
  Decimal 科学记数输入可等价匹配；不使用浮点账户计算，不重新计算财务结果或高影响阈值。

## 共享接口所有权

WU-029 独立作者拥有 `src/api/client.ts` 的最小 `idempotencyKey` 选项及固定 `/api/v1/` loopback
proxy；本 WU 没有修改或复制未审 WU-029 实现。根任务认定 dc5 的独立复审 PASS 并普通集成
为已审主线 `b55778009e4b52be0cbae9e6f8c4b919df79e354` 后，明确授权本分支普通合入该主线。
合入提交 `a7810a2bd398571eb0ee3780fa24d141a5f4339f` 的 parents 为原候选 `9d4eb61382e515efd097164b33a145a0563d06e3`
与 `b55778009e4b52be0cbae9e6f8c4b919df79e354`，没有 amend/rebase；client/vite/backend 相对该主线 diff 为空。
`playwright.config.ts` 保留 app 项目原断言，并增加 source-only manual
项目（4174），使标准 `npm run test:e2e` 不遗漏本 WU 的 8 项验证；独立 manual 配置（4173）供诊断。

## TDD 与当前验证证据

所有日志保存在本 worktree 的忽略目录 `.venv`；无真实金融数据、密码或金融账户缓存进入提交。
当前验证 runtime 为本 worktree Python 3.13.16 与已审 Node 24.21.0/npm 11.19.0。

| 检查 | 实际结果 |
| --- | --- |
| 初始 state/component imports | 模块不存在的 collection RED；不伪称执行过断言 |
| 基线/内存草稿重开、完整确认元数据 | 明确 RED 后最小 GREEN，原行为断言保留 |
| 未知单位/意图、candidate 偷改、摘要缺项/错项/错误精度 | 明确 RED 后闭合 admission GREEN |
| 合法 JSON 属性顺序、科学记数/int64 边界 | 正控与负控保留；属性顺序 RED 后 GREEN |
| 409 最新资料 GET 失败后显式重读 | 1 failed / 27 passed RED；34 目标 state/component GREEN |
| UTC confirmation / preview expiry 边界预审 | 核实后端 utc_text 后，10 failed / 35 passed RED；51 state/component GREEN（3.48s） |
| 业务 year 0 / 必需 high reason / expired unknown 预审 | 6 failed / 45 passed RED；57 目标 GREEN（3.18s），另保留 3 项合法 zero challenge 正控 |
| 已接受后保存回执 | 实际 browser 截图发现旧草稿标签；component 1 failed / 5 passed RED，最小隐藏已接受 form 后 6 PASS |
| `npm test -- --run` | 第三轮 period 闭包后 8 files、137 passed，8.43s，exit 0；原 jsdom canvas 警告保留 |
| `npm run build` | vue-tsc + Vite build PASS，exit 0；既有大 chunk 提示未作为失败隐藏 |
| `npx vue-tsc --noEmit -p tsconfig.manual.json` | source-only fixture 也完成类型检查，exit 0 |
| 真实隔离 SQLite/API DTO 接合 | 六组 context/preview 返回均 200，FK/integrity OK；第三轮闭包后独立 admission 1 test PASS（662ms） |
| 真实 browser harness 初始 RED | 真实 owner/API seed 成功；未实现 harness heading 时失败，原日志保留 |
| 8 项真实 browser GREEN | 已审共享接口合入后 8 passed（59.7s），session 70571、exit 0 |
| 标准 `npm run test:e2e` | 第三轮最终 app 原 7 项 + manual 8 项，共 15 passed（1.6m），session 63828、exit 0，无 retries |
| 稳定 element 截图检查 | 仅将截图定位为 preview/dialog 元素并关闭拍摄时 animation，未改业务断言；bond + archive 2 passed（16.8s），session 73281、exit 0 |

真实 wire 六组为 fund CREATE、equity edit/in-transit/DCA、gold carry/DCA、bond units-conversion、
Pending cash intent 与 gold archive/inactive DCA。Python 脚本仅用 TEMP scratch SQLite，经真实
migrate/bootstrap/session/CSRF/public API 创建；未通过伪造成功响应获取证据。浏览器用例每项
自行迁移独立 disk SQLite、创建 synthetic owner、启动并结束自身 loopback Waitress，最终检查
FK/integrity，不迁移实际数据库，不终止其他 WU 的 listener。

## 诊断与限制

尚无必须由用户重新决策的阻塞。上述结果是 synthetic owner 的实现 candidate 证据，
不是实际账户输入、生产环境验收或 release Gate；候选仍交由根任务集中独立 review 与集成。

正常 TDD 初次 RED 与 fixture 修正分别记录，未弱化原断言。真实 wire 脚本首次诊断出现 script
sys.path 设置问题，随后出现 DjangoClient 默认 testserver Host 不在既有允许列表的问题；
修正为自身 backend 路径、既有允许的 127.0.0.1，并在 finally 关闭 SQLite connections，
没有修改 Host/CSRF policy。

日期预审修复只收紧现有响应范围：真实 UTC `Z`、实际日历/时钟、0001..9999 年及最多六位
fraction。后端 microseconds 原文保留，不以 JS milliseconds 重写；Feb 30、非 UTC offset、
hour 24、year 0000 均拒绝。preview expiry 必须是正安全整数 seconds，且不超过既有四位
UTC 年范围的最后一秒；10000 年和 MAX_SAFE_INTEGER 拒绝。合法 leap day、秒/微秒时间戳与
9999 最后一秒正控保留。

同根因修复计数按保守口径保留：date guard 第一轮 UTC/expiry 修复后，独立预审发现遗漏 business
date year 0，计一次修复后残余失败，不重新起算；第二轮补齐 Python date 的 1..9999 年范围，
本轮目标与浏览器 GREEN。必需高影响闭包、expired unknown 各为首次复现后的第一轮修复 GREEN；
未触发同根因第三次修复失败。所有原断言保留，没有通过跳过/放宽预期获取 GREEN。

已知 ARCHIVE / 精确零 units / 精确零 face 必须有该选中对象的对应 reason，且等待独立第二确认。
每个 reason 绑定对应选择；金额/成本阈值仍由服务器决定。expiry 后的 unknown write 不以 latest
不匹配推断未保存，原 pending body/key/binding 保留、意图锁定、只能只读查询；未改后端 expiry
先于 replay 的契约，也未新增查询 API。

视觉检查保留 desktop receipt、old/new typed preview、独立第二确认与 390px archive 图。初始 narrow
截图位于抽屉 transition 中，本次增加真实 bounding-box 范围断言后正常；已接受状态显示完整回执
与新确认日期，不继续显示“未保存草稿”。截图只为测试 synthetic 数据，不打包到生产产物。

第二轮命令与忽略日志（历史保留）：`npm test -- --run` → `.venv/wu030-all-unit-final.log`；`npm run build` →
`.venv/wu030-build-final.log`；`npx vue-tsc --noEmit -p tsconfig.manual.json` →
`.venv/wu030-harness-typecheck-final.log`；`npm run test:e2e` → `.venv/wu030-standard-e2e-final.log`；
最后截图定向命令 `npx playwright test --config playwright.manual.config.ts --grep '(bond:|real high-impact archive)'`
→ `.venv/wu030-visual-e2e-final.log`。完整 15 项后最后变更只涉及测试截图拍摄，原 15 项所有行为断言
保留；相关两项已定向复验。各测试自有 listener 结束，4173/4174/8000 只读核对为空。

## 第三轮日历闭包（最后允许的修复轮次）

`b211482` 的原三项 P2 经独立审查 60 unit / 4 真实 browser 与原 literal 复现闭合。
整体 PASS 随后撤回：实际业务 period 年 0 仍能通过 constructor 与 last_confirmation admission，
而后端 `module_period` 通过 `business_date(period + '-01')` 明确拒绝该值。
按根任务保守计数，第一轮后 business date 残余失败 1、第二轮后 period 残余失败 2，
本次是用户规则允许的最后第三轮；若再有同根因修复失败立即停止，不继续第四轮。

第三轮先新增原反例及闭包矩阵：last_confirmation.period、constructor period、constructor as-of
year 0 / Feb 30、direct current context.period 与 candidate period。原实现结果为
6 failed / 59 passed RED（`.venv/wu030-period-round3-red.log`）。最小修复用一个
`isBusinessDate` 复用既有真实 UTC 日历，再以 `isBusinessDate(period + '-01')` 实现
`isBusinessPeriod`。constructor period/as-of、current context、candidate、last_confirmation
与 accepted receipt period/as-of 使用同一守卫，不复制 bare regex。

`previous_period` 未收紧：合法 current `0001-01` 仍可显示后端派生的 `0000-12` 哨兵。
`0001-01` / `9999-12` 与真实业务 date 边界正控保留。own Python 3.13.16 纯函数对照实际打印
`0000-10 INVALID_REQUEST`、`0001-01` 与 `9999-12` 通过；无数据库迁移或监听进程。
目标 manual 71 PASS（4.33s），全 frontend 137 PASS（8.43s），build/fixture types PASS，
六组真实 wire admission 复验 PASS（662ms）。原 challenge/high-impact、unknown key/body、
receipt、日期独立、SQLite 与 browser 行为断言全部保留。

第三轮最终标准 `npm run test:e2e` 共 15 PASS（1.6m），session 63828、exit 0，
`.venv/wu030-round3-e2e-final.log` 与 `.venv/wu030-round3-e2e-final.exit=0` 保留。
最新 unit/build/types/wire 日志依次为 `.venv/wu030-round3-unit-final.log`、
`.venv/wu030-round3-build-final.log`、`.venv/wu030-round3-harness-types-final.log`、
`.venv/wu030-round3-wire-final.log`；后端纯函数对照为 `.venv/wu030-period-backend-green.log`。
本轮实现与验证未再发生同日历根因失败，封口交根任务集中独立 review，尚不把作者 GREEN
等同于独立 PASS。无用户决策待定、真实账户写入、后台来源工作、主线集成或 push。
