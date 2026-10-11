# ADR-007 Authentication model

Baseline: `ARCHITECTURE_BASELINE_V1`

Status: `ACCEPTED`（ARCHITECTURE_BASELINE_V1的选择已通过架构评审；不表示implementation已完成、dependency已安装、runtime已验证或server deployment已授权）

Requirement IDs: SYS-007、UI-007、OPS-007。

## Choice

用户已选择单owner本地密码；Django Auth + Argon2id + DB session + CSRF；无公开注册/邮件找回/OIDC/JWT依赖。

## Alternatives considered

第三方OIDC；passkey；reverse-proxy basic auth；浏览器bearer JWT。

## Why chosen

单用户、同源Web采用维护的框架认证，session不在浏览器长期存token，不依赖第三方登录服务。密码恢复由受控本机operator处理，不建立主动通知。

## Trade-offs

用户需保管系统密码，local/server必须HTTPS和登录限速；session失效、密码轮换、匿名login CSRF须测试；不为单用户去掉认证。

## Migration difficulty

中。以后增加passkey/OIDC需要独立架构安全review和真实用户选择；账户身份/域服务可复用，金融账户凭证永远不成为系统认证材料。

## Evidence and validation boundary

[Django Argon2id](https://docs.djangoproject.com/en/5.2/topics/auth/passwords/)、[DRF session/匿名login CSRF](https://www.django-rest-framework.org/api-guide/authentication/)。

官方资料仅支持技术候选方向，本阶段未安装依赖、验证整套兼容性或通过运行验收；未来锁定维护版本并完成[测试与本地Gate](../10-testing-strategy.md)。产品规则、历史事实和服务器九级Gate不随技术选择改变。
