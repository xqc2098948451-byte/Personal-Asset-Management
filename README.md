# 个人资产管理

个人资产账本、估值和风险监控工作台。覆盖股票基金、债券、黄金、现金及负债，并保留行情、公告和计算结果的核验记录。

## 从这里开始

- 线上版本、采集排期和同一时段的任务见[当前版本与采集窗口](docs/CURRENT_VERSION.md)。
- 历次发布、验收和故障记录见[开发状态](docs/DEVELOPMENT_STATUS.md)。
- 按模块查源码、测试和证据，修改前核对协作规则。 [项目索引](PROJECT_CONTEXT.yaml) · [项目规则](AGENTS.md)
- 估值、现金预留、定投和偿债口径见[金融规则](docs/context/finance.yaml)。
- 正式发布、回退、备份和巡检见[维护与发布交接](docs/AI_HANDOFF.md)和[正式运行手册](ops/server/formal/README.md)。
- 管理员开户、隔离环境验收和账号级恢复见[正式账号说明](docs/implementation/FORMAL-ACCOUNTS.md)。

## 仓库结构

| 目录 | 内容 |
| --- | --- |
| `backend/` | Django 后端、数据采集、估值、审计、备份及恢复 |
| `frontend/` | Vue 前端和浏览器用例 |
| `ops/` | 发布、运行核验和项目索引工具 |
| `docs/` | 版本说明、金融口径、设计和验收记录 |

## 维护检查

涉及项目索引的变更，运行下列命令，并将 `<起始提交>` 换成本次工作开始时的提交。功能变更按对应模块执行定向测试。

```text
python ops/project_context.py generate
python ops/project_context.py check
python ops/project_context.py check --base <起始提交>
```

GitHub 在 PR 提交及推送到 `main` 时检查项目索引。后端和前端契约检查按改动路径触发。

[治理规则](docs/PROJECT_GOVERNANCE.md) · [独立投资研究入口](docs/INVESTMENT_RESEARCH.md) · [历史 README](https://github.com/xqc2098948451-byte/Personal-Asset-Management/blob/93f262d97364f991c5bc20a3aa49ea212e750e1f/README.md)
