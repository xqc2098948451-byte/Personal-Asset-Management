# 正式账号说明

管理员从「账号管理」录入用户名并交付一次性激活链接。链接有效期为 24 小时，重新签发会立即替换原链接。用户自行设置密码，再返回登录页。数字用户名可用。停用后旧会话失效，用户名和历史保留。普通账号的凭据找回和重新启用留待身份核验流程。

管理员可查看开通状态和全局系统监控。用户的持仓、现金、定投、策略、估值及历史由会话绑定的账号编号决定。行情与原件共用。正式模式使用独立 Cookie 和 PostgreSQL。切换后保留原试运行库和入口配置。

正式版管理员的监控地址为 `/admin/system`。打开旧 `/settings` 地址时，管理员也进入该页面，普通账号返回资产总览。2026-11-25 用户验收后已使用现有公网 HTTPS 地址发布。 [正式公网切换回执](../evidence/formal-public-cutover-20261125.json)

## 账号页优化

账号列表按用户名片段和状态在服务器筛选，分页沿用账号编号顺序。查询只读取账号编号、用户名和状态。重新签发和停用集中在每个账号的管理窗口，提交前提示链接或会话失效。开通和重新签发后，链接只在当次窗口内提供，并可复制。管理员角色、授权检查、账户归属和现有停用规则沿用已验收的正式边界。

2026-11-25 北京时间 22:37 正式环境已发布。公网管理员会话核对了查询和开户窗口，正式数据库只读探针核对了查询字段、状态和分页绑定。 [发布回执](../evidence/formal-account-admin-release-20261125.json)

## 初始化候选库

1. 在独立 PostgreSQL 实例准备空库 `pam_formal_*`、独立持库角色及受限应用角色。所有角色同样使用 `pam_formal_*` 前缀。应用使用环回地址连接。配置 `DJANGO_SETTINGS_MODULE=pam.config.formal` 和 `PAM_ENVIRONMENT=formal`。通过本机受控渠道注入 `PAM_SECRET_KEY`、`PAM_PG_CAPABILITY_KEY`、`PAM_FORMAL_ORIGIN`、`PAM_FORMAL_PG_DATABASE`、`PAM_FORMAL_PG_USER`、`PAM_FORMAL_PG_PASSWORD` 和所选 `PAM_FORMAL_PG_PORT`。候选及试运行使用不同密钥和地址配置。
2. 在引导进程内设置 `PAM_FORMAL_PG_BOOTSTRAP_USER` 和 `PAM_FORMAL_PG_BOOTSTRAP_PASSWORD`。在仓库根目录使用后端虚拟环境执行 `python ops/local/bootstrap_formal_postgresql.py <库名>`。脚本从临时 SQLite 迁移种子建立没有用户的 PostgreSQL 库，检查原生守卫并配置应用权限。完成后从运行配置撤出引导凭据。
3. 在 `backend` 内执行 `python manage.py manage_account_administrator <管理员用户名>`，通过终端隐藏输入设置凭据。凭据恢复使用同一命令的 `--recover`，作用于现有首管并使旧会话失效。
4. 正式 HTTPS 代理应将 `/api/`、`/auth/`、`/alive/` 转到环回应用端口，并向前端入口提供 SPA 回退。Waitress 使用 `--trusted-proxy=127.0.0.1 --trusted-proxy-count=1 --trusted-proxy-headers="x-forwarded-for x-forwarded-proto"`，由同机 HTTPS 代理设置真实来源和协议。应用不自行解释客户端提交的转发头。原试运行的服务模板按原设置使用。
5. 在独立调度进程设置 `PAM_FORMAL_SCHEDULER_ENABLED=1`，执行 `python manage.py run_scheduler --managed-accounts`。`--once` 供候选检查已到期的轮次。每分钟最多处理四个账号，按账号保存成功、失败和续跑回执。新账号首轮估值尚未生成时仍可录入已确认事实。公开行情使用准入后的资料，候选账号调度不会自行请求外部采集源。

## 备份与恢复

- 用 `backup_managed_account --user-id <编号> --package-root <私有路径> --recipient <age 公钥>` 创建指定账号的金融密文。用户编号需要与恢复授权和包回执一致。
- 用 `backup_managed_shared account-control` 与 `backup_managed_shared market` 分别创建账号控制与共享市场密文。市场需指定 `--body-root`。库角色按范围授予只读权限。账号控制只访问允许的身份、状态与审计列。密码、会话和激活凭证不进入密文。
- 恢复到一个新建并执行引导的 `pam_formal_restore_*` 库。设置 `PAM_MANAGED_RESTORE_DATABASE` 与目标同名。以受授权的恢复角色运行 `restore_managed_account`，指定用户编号、目标库名、待恢复用户名、密文摘要及本机 age 身份文件，通过隐藏输入设置新密码。核对同号绑定、原会话失效以及持仓、现金、策略和历史可重读。恢复目标的定时调度保持关闭。
- 正式写入后回退前先验证旧版本对新库及现有账号数据的兼容性。未经兼容验证采用前向修复，并保留已验证的独立恢复点。

## 候选验证

独立 PostgreSQL 16 从空库启动，核对 138 张表和 691 项原生守卫。两个合成账号经 CSRF 保护接口开户、激活、录入不同持仓、现金和定投，定时任务分别生成估值、风险与展示快照。并发提交同一激活凭证时只成功一次。Waitress 环回代理演练验证可信来源独立限速和不可信转发头被忽略。两份按账号加密的私有包恢复到两个新库，验证各自编号、新登录、参数与历史读取及重算。账号控制和市场密文单独验证，正式管理员前端用合成接口核验。

2026-11-25 服务器独立候选在环回 HTTPS 实测通过两名合成用户开户、激活、现金录入、归属校验、逐账号估值及停用。候选程序包已校验并保留，临时数据库和测试凭据已清理。试运行的公网前端已按原发布器单独更新。 [服务器回执](../evidence/formal-accounts-server-candidate-20261125.json)

上线前的正式库密文经独立磁盘取回，通过服务器原生恢复，逐表核对 139 张表，含迁移记录，并验证 691 项数据库守卫。用户在隔离候选验收后才切换公网。上线后实测两种角色，临时普通账号已停用。 [正式公网切换回执](../evidence/formal-public-cutover-20261125.json)

正式环境的外部数据源、排期和定时备份仍待核验。共享市场归档目前验证到导出，正式库的独立市场导入仍待验收。保留全局事务代次控制，其他账户的写入可能触发本账户重验展示或重算，规模化容量待实测。 [设计与验收边界](../superpowers/specs/2026-11-25-formal-managed-accounts-design.md) · [实施计划](../superpowers/plans/2026-11-25-formal-managed-accounts.md)
