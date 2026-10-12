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
proxy；本 WU 只声明消费表面，不修改或复制未审 WU-029 实现。浏览器 GREEN 必须在该共享增量
被独立审查认定稳定后执行。`playwright.config.ts` 保留 app 项目原断言，并增加 source-only manual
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
| `npm test -- --run` | 日期修复后 6 files、64 passed，5.68s，exit 0；原 jsdom canvas 警告保留 |
| `npm run build` | vue-tsc + Vite build PASS，exit 0；既有大 chunk 提示未作为失败隐藏 |
| `npx vue-tsc --noEmit -p tsconfig.manual.json` | source-only fixture 也完成类型检查，exit 0 |
| 真实隔离 SQLite/API DTO 接合 | 六组 context/preview 返回均 200，FK/integrity OK；日期修复后独立 admission 1 test PASS（413ms） |
| 真实 browser harness 初始 RED | 真实 owner/API seed 成功；未实现 harness heading 时失败，原日志保留 |
| 8 项真实 browser GREEN | 待共享 client/proxy 独立审查稳定后执行；尚未完成 |

真实 wire 六组为 fund CREATE、equity edit/in-transit/DCA、gold carry/DCA、bond units-conversion、
Pending cash intent 与 gold archive/inactive DCA。Python 脚本仅用 TEMP scratch SQLite，经真实
migrate/bootstrap/session/CSRF/public API 创建；未通过伪造成功响应获取证据。浏览器用例每项
自行迁移独立 disk SQLite、创建 synthetic owner、启动并结束自身 loopback Waitress，最终检查
FK/integrity，不迁移实际数据库，不终止其他 WU 的 listener。

## 诊断与限制

尚无必须由用户重新决策的阻塞。当前浏览器证据依赖 WU-029 共享接口审查完成；本 WU 单元、
构建或真实 wire 通过都不能替代浏览器 GREEN、独立 review 或 production Gate。

正常 TDD 初次 RED 与 fixture 修正分别记录，未弱化原断言。真实 wire 脚本首次诊断出现 script
sys.path 设置问题，随后出现 DjangoClient 默认 testserver Host 不在既有允许列表的问题；
修正为自身 backend 路径、既有允许的 127.0.0.1，并在 finally 关闭 SQLite connections，
没有修改 Host/CSRF policy。暂无同一实现根因第三次修复失败；若触发用户约定阈值将停止受影响范围。

日期预审修复只收紧现有响应范围：真实 UTC `Z`、实际日历/时钟、0001..9999 年及最多六位
fraction。后端 microseconds 原文保留，不以 JS milliseconds 重写；Feb 30、非 UTC offset、
hour 24、year 0000 均拒绝。preview expiry 必须是正安全整数 seconds，且不超过既有四位
UTC 年范围的最后一秒；10000 年和 MAX_SAFE_INTEGER 拒绝。合法 leap day、秒/微秒时间戳与
9999 最后一秒正控保留。
