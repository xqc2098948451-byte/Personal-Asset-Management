# ADR-001 Backend / API / WSGI

Baseline: `ARCHITECTURE_BASELINE_V1`

Status: `PROPOSED`（候选选型，等待GPT独立review；不是实施授权）

Requirement IDs: SYS-007、SYS-008、OPS-007。

## Choice

Python3.13 + Django5.2 LTS + Django REST framework3.16 + Waitress3，同源JSON API与单owner session。

## Alternatives considered

FastAPI+SQLAlchemy+自组认证；Flask+扩展；Django templates/HTMX；Linux Gunicorn。

## Why chosen

ORM/事务/认证/CSRF共享同一框架，Python域服务直接使用金融生态。Waitress在Windows/Linux都有原生运行方向，符合用户本机运行选择。Django5.2与DRF3.16的官方兼容说明支持这条候选线。

## Trade-offs

框架较FastAPI重，SPA/API需要契约测试；WSGI非长连接/高并发专长，单用户需求无需ASGI/微服务。Django5.2长期支持不是永续，需要在支持窗口结束前维护升级。

## Migration difficulty

中。API/域服务隔离可更换WSGI；改框架需迁移认证/ORM/事务，不改产品需求。支持期内安全patch回归后更新；重大版本经架构review。

## Evidence and validation boundary

[Django5.2兼容](https://docs.djangoproject.com/en/5.2/releases/5.2/)、[Django支持窗口](https://www.djangoproject.com/download/)、[DRF3.16](https://www.django-rest-framework.org/community/3.16-announcement/)、[Waitress官方](https://docs.pylonsproject.org/projects/waitress/en/stable/)。

官方资料仅支持技术候选方向，本阶段未安装依赖、验证整套兼容性或通过运行验收；未来锁定维护版本并完成[测试与本地Gate](../10-testing-strategy.md)。产品规则、历史事实和服务器九级Gate不随技术选择改变。
