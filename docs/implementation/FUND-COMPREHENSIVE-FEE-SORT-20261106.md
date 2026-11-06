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
