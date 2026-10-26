# ADR-006 Native runtime / packaging

2026-10-26 prospective ACR-021 / BCR-008 replacement: Linux 隔离测试与未来正式运行采用原生 Python/SQLite/Waitress/Caddy、独立 systemd scheduler；Windows 仅开发可选，Windows production-like 与 local Gate2–7 不再是正式发布前置。旧 Choice/Why/Trade-offs 为历史设计语境；九 Gate 的实际地点和双重部署授权以 ACR-021 为准。候选未经发布，未授权服务器动作。

V15 platform alignment: [ACR-014](../changes/ACR-014-linux-unified-source-infrastructure.md) fixes PRODUCTION_PLATFORM=LINUX, DEVELOPMENT_PLATFORM=Windows allowed. Native Python/SQLite/Waitress/Caddy and separate scheduler remain. Windows local tooling is development evidence; real Linux production integration is required. No mandatory OS installation/container/WSL and no server deployment authorization are introduced. Older local-production-like requirements are satisfied in the appropriate Linux production-compatible environment; Windows-only primitives cannot independently block it.

Baseline: `ARCHITECTURE_BASELINE_V1`

Status: `ACCEPTED`（ARCHITECTURE_BASELINE_V1的选择已通过架构评审；不表示implementation已完成、dependency已安装、runtime已验证或server deployment已授权）

Requirement IDs: OPS-007、OPS-DEPLOY-001。

## Choice

用户已选择原生Python/Node；Python3.13 venv、Node24 LTS build、Caddy2静态/同源代理，Web/scheduler独立native processes；未来Linux systemd。没有Docker/Redis/强制WSL2。

## Alternatives considered

Docker Compose；全原生开发但未来Docker；Django dev server直接承担生产。

## Why chosen

服从明确用户选择，Waitress/Caddy/API/domain/schema可跨本机与Linux复用；Node仅构建，运行依赖少，production-like在用户电脑直接可验证。

## Trade-offs

OS安装路径/服务管理不同，需版本lock、原生binary与权限核对；Windows进程监督不能依赖Codex terminal。Caddy local TLS trust与独立backup介质是重大用户选择。

## Migration difficulty

中。以后改容器可封装相同协议，但需要重新验证持久目录、backup、秘密/TLS和全部受影响Gate；不以部署packaging变化绕过用户授权。

## Evidence and validation boundary

[Node release线](https://nodejs.org/en/about/previous-releases)、[Waitress](https://docs.pylonsproject.org/projects/waitress/en/stable/)、[Caddy HTTPS](https://caddyserver.com/docs/automatic-https)。

官方资料仅支持技术候选方向，本阶段未安装依赖、验证整套兼容性或通过运行验收；未来锁定维护版本并完成[测试与本地Gate](../10-testing-strategy.md)。产品规则、历史事实和服务器九级Gate不随技术选择改变。
