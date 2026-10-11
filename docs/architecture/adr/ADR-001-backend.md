# ADR-001 Backend / API / WSGI

Baseline: `ARCHITECTURE_BASELINE_V1`

Status: `ACCEPTED`（ARCHITECTURE_BASELINE_V1的选择已通过架构评审；不表示implementation已完成、dependency已安装、runtime已验证或server deployment已授权）

Requirement IDs: SYS-007、SYS-008、OPS-007。

## Choice

Python3.13 + Django5.2 LTS + 维护中且兼容 Django5.2 / Python3.13 的 Django REST framework 3.x + Waitress3，同源JSON API与单owner session。

```text
Django 5.2 LTS
+
current maintained DRF 3.x compatible with Django 5.2 / Python 3.13

Review-time reference: DRF 3.18.x

Exact dependency versions / hashes are locked at implementation start
after compatibility/security verification.
```

DRF 3.18.x 是2026-10-10评审时参考，不是唯一架构版本或已经生成的依赖锁。后续实施开始时选择受维护的兼容 DRF 3.x，核验正式支持矩阵、release/security notes、Win/Linux依赖及应用契约后锁定精确版本和hash；不默默更换 Django5.2 LTS / Python3.13，也不自动跟随未验证新版本。

## Alternatives considered

FastAPI+SQLAlchemy+自组认证；Flask+扩展；Django templates/HTMX；Linux Gunicorn。

## Why chosen

ORM/事务/认证/CSRF共享同一框架，Python域服务直接使用金融生态。Waitress在Windows/Linux都有原生运行方向，符合用户本机运行选择。DRF官方当前requirements包含Django5.2与Python3.13，release notes包含3.18.x，支持这条候选方向；维护与兼容策略避免将某个DRF minor版本永久固定为唯一选择。

## Trade-offs

框架较FastAPI重，SPA/API需要契约测试；WSGI非长连接/高并发专长，单用户需求无需ASGI/微服务。Django5.2长期支持不是永续，需要在支持窗口结束前维护升级。

## Migration difficulty

中。API/域服务隔离可更换WSGI；改框架需迁移认证/ORM/事务，不改产品需求。DRF3.x维护更新必须核对release/security notes，验证serializer/error envelope、session/CSRF及回归后更新精确lock/hash；DRF minor更新可能改变API行为，不能只按版本号假定兼容。改变主要技术线或架构边界经架构review。

## Evidence and validation boundary

[Django5.2兼容](https://docs.djangoproject.com/en/5.2/releases/5.2/)、[Django支持窗口](https://www.djangoproject.com/download/)、[DRF官方支持矩阵](https://www.django-rest-framework.org/#requirements)、[DRF release/security notes（含3.18.x）](https://www.django-rest-framework.org/community/release-notes/)、[Waitress官方](https://docs.pylonsproject.org/projects/waitress/en/stable/)。

官方资料仅支持技术候选方向，本阶段未安装依赖、验证整套兼容性或通过运行验收；未来锁定维护版本并完成[测试与本地Gate](../10-testing-strategy.md)。产品规则、历史事实和服务器九级Gate不随技术选择改变。
