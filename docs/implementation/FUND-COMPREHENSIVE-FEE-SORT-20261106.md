# 基金池综合费率排序发布记录

- 前端源提交：`899f7ac92ed4674ad4d90f270907fd1e207fbf83`，已快进合入 `origin/main`。
- 发布时间：2026-11-06 19:09（Asia/Shanghai）。
- 范围：股票页基金池增加默认、费率升序、费率降序。先对当前指数范围的完整基金池排序，再分页；缺失或读取失败的费率始终放在最后，同费率保持原顺序。
- 保留现有筛选和展开费率功能。按需读取现有官方资料概要接口，跨范围切换时共享最多 4 个并发请求；提供失败重试，旧请求不覆盖新范围结果。

## 验证

- 相关 Vitest：105 项通过，其中新增排序测试 7 项；Playwright：1 项通过，覆盖 1440px、390px 和筛选、分页、排序方向切换。
- lint、typecheck、生产构建通过。独立审查无遗留 P1/P2。
- 公网 HTTPS 的 7 个页面、JS、CSS、健康接口回读通过；页面与静态文件 SHA-256 匹配本地验证产物，TLS 校验开启。
- 未登录的基金资料概要 API 返回预期的 403。未新增验证线上登录后的完整用户操作流程。

## 线上资源

静态目录：`/home/pamtest/pam-wu040/releases/ui-fund-fee-sort-899f7ac92ed4674ad4d90f270907fd1e207fbf83`。

| 文件 | SHA-256 |
| --- | --- |
| index.html | dd0a60c4fcc51fc261a539070b3379bfb24d09aa721d2c7ea8647188f192b668 |
| assets/index-C5TpyKxl.js | be8cca44a546a70fc1b43e3a8f692f82be8a96c00574fa7a6540f09606bec432 |
| assets/index-CRWTgXtI.css | e132447f4652e6562852d92ab9dc27a11b6155391365426d2f8aa537664a1126 |

Caddy 仅切换静态根目录并重启自身。配置哈希由 `2d683d576f2a87a754f20f63ee90eb3ccff6bd083f510affcaba269eb6143431` 变为 `2800578eb1f331c22ad2e480fe4c9dd9c7846cdc017069b550468d0297c65b9b`。

Web、scheduler 的进程、全部既有服务定义、作业定义、数据库迁移、试运行配置及期限均保持不变。3 个核心服务与 5 个定时器处于 active，STOP 不存在。没有手动触发采集、重启后台或关闭 Windows。

本机发布与回读证据位于 `D:\Asset Manage\pam-fund-fee-sort-20261106`，包括 `validation.json`、`result.json`、`public-verification.json` 和 `final-native.json`。

## 19:25 调整为独立费率列

当前前端源提交更新为 `e974d1c3d1644df39b10b169a54a7f8178c282ab`，已推送 `origin/main` 并上线。

- 基金池直接展示“基金运作综合费率”独立列，进入页面即读取，不再展开查看。点击表头或使用键盘切换升降序，表头以 `aria-sort` 和箭头显示当前排序方向。
- 移除原排序下拉框，保留全池排序后分页、筛选、未知值置尾和 4 并发限制。离开页面或会话改变后停止追加旧的读取请求。
- 股票和黄金的持仓移除原“查看费率”入口，不添加费率列。
- 相关单测 10 项通过，Playwright 1 项通过（1440/390px），lint、typecheck、build 通过；独立审查无 P1/P2。
- 完整单测为 563/566 通过。失败的 3 项均来自 `auto-refresh.spec.ts`：基金池批次切换分页、现金定期刷新数值、现金失败后恢复；已在提交 `968ccf4` 的独立基线归档中复现同样失败。
- 额外运行的旧 `fund-pool-readability.spec.ts` 因全页“下一页”定位匹配两个分页而失败，也已在上述基线实际复现；本次未修改该旧测试。

当前静态目录：`/home/pamtest/pam-wu040/releases/ui-fund-fee-column-e974d1c3d1644df39b10b169a54a7f8178c282ab`。

| 文件 | SHA-256 |
| --- | --- |
| index.html | 8987345f145ae665227ebd7af8b2dc32d5c4f3365e3c6c39e51ede59e8d3a4e5 |
| assets/index-Bsuq6k2O.js | 02f0a3667f2d2bdd98fe6da7ffa27c08a32d8b255860f3a7e430a1c16d49837f |
| assets/index-BAYjj2SK.css | 43160e6647f2e812de30e4a3f8ecb44e85c5fdeb5a04af47bec0eab31c17b7a6 |

公网 HTTPS 页面及资源哈希回读通过；全部既有服务定义、后台进程、作业、迁移、试运行配置和期限均未改动。3 核心服务、5 定时器 active，STOP 不存在。Caddy 配置当前哈希 `90dd36ab552e69873cee221311306f0ed48e6e72417bb92548b597ca49afc089`。本机证据位于 `D:\Asset Manage\pam-fund-fee-column-20261106`。未新增核验线上登录后的完整操作流程。
