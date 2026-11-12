# 采集诊断与查询

本地实现覆盖调度、工作进程、同源队列、SQLite 事务、存储保护和各来源现有回执。包括原基金净值、资料、公告与限额、官方产品概要，红利与黄金净值、费率、报告，农行报价、债券资料、五类曲线、官方日历及四项参考行情。

## 查询

在有权限读取私有运行目录的主机上，用候选版本的 `jobs/collection_diagnostics.py` 查询。查询独立于 Web 和数据库，按计划槽归入北京时间自然日。

```sh
python3 -I -B <release>/jobs/collection_diagnostics.py --data-root <trial-data> --day 2026-11-12 --lane yield-curve --slot 2026-11-12T18:00:00+08:00 --item CYCC021 --failures
```

去掉 `--failures` 查看完整阶段。用 `--run <UUID>` 查看同一作业的父进程、子进程和入库记录。常规调度行带 `systemd_unit`，可用 `journalctl --user -u <unit>` 查实际退出。保护停止核对同一时间的 `pam-storage-guard.service`、`pam-test-expiry.service` 和 `pam-scheduler.service`。参考行情由独立服务启动，按计划槽与 `pam-intraday-reference.service` 对照。

- `budget` 是额度登记，`send START` 是尝试发送，`headers` 是收到响应头，`receive OK` 是完整响应。无响应证据时，不能判定来源是否更新。
- `persist` 说明保存步骤已返回，`publish PUBLISHED` 对应已有业务发布证据。部分写入可在作业最终回执之前出现。退出码和作业结果各自保留。
- `transaction_begin`、`transaction_write`、`transaction_commit` 区分锁冲突发生阶段，保留等待时间、SQLite 错误号和重试序号。锁持有者没有证据时保持未知。
- 每个通道、进程类型和自然日最多约 260 KiB。进度、失败和终态有各自上限，达到上限可见 `EVIDENCE_LIMIT`。只有历史回执、诊断不可写或进程突然终止时，结合已知阶段与 systemd 证据判断。

诊断事件仅使用受限编号、阶段、错误码、时间和计数。业务回执、数据库写入和停止逻辑沿用原实现。现有农行诊断仍保留来源状态和浏览器详细阶段。来源覆盖以实际自然槽回执为准。

11 月 11 日 22:12 保护停止的现场调用栈已定位到存储保护观察入口的 `gold_scope.require_setting`。该步骤读取黄金采集配置，发生在磁盘扫描前。候选发布同时为该观察入口的黄金及采集配置读取添加结构化 journal 记录。

定向采集与调度回归 165 项通过，另一次存储和诊断回归 13 项通过、1 项因当前 Windows 无法创建符号链接跳过。旧停止清单的静态断言仍期待旧目标集，当前仓库脚本已包含两项额外备份/恢复单元，该断言在初次回归失败。它与本次改动无关，现有停止脚本按原字节保留。实测 SQLite 写入锁下，独立诊断仍可按曲线代码查到事务起始阶段及错误码。
