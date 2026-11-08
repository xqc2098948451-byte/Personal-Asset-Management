# Task 4 实际集成独立核对

结论：**DEPLOYED_RUNTIME_RESTORED_SOURCE_COVERAGE_PENDING**。

审查者 independent-agent:/root/gold_ops_review；2026-11-08。范围仅为本机已保存的 r5 实际证据与原精确批准之间的一致性核对。未重新测试、访问主机、发起来源 HTTP 或修改冻结包既有文件。本报告和 actual-integration-review.json 是新增集成记录，不是新的执行授权。

## 精确执行闭环

- 实际 plan SHA：2c051a404ef7f91da349ae0dfe53f44685eec97d6435a8235c4c4a1e6157407f；独审 review SHA：a3d89a4fb8853fd79135aa9e716fdc4548a0da042bf545eecd4448775a65a40c。12 controls 封签仍一致。
- source ebb9b3b8c6b0e2827a2c84b2b29f1c91dee49dbc；manifest 90a02fe7f26c5e5d97e67b7b5325b5692b2a245f5ce72cf148cf73a18339bfbc。继续使用 r4 source、2e5/r3 UI/Caddy。
- stage-result 的 exit_code=0、staged=true、15 members 与 payload SHA 1780f5186f99fc5e6b80b44e4f1fcd41e9b9acaff8ccec98a3cbf2bc067ff168 相符；逐成员解码后与本地已批准原字节一致。stage 没有 source/unit/SQL/service 写入。
- launch-result exit_code=0，独立 unit pam-gold-web-resume-ebb9b3b8c6b0-r5.service，invocation 3d992dceb77d42fcbdb2966addfb1b24。没有重放旧 controller。
- actual-readback-20261108T034111Z.json 的 result.completed=true、result.phase=COMPLETE、finished_at=03:41:02.024209Z、无 error；finalizer.action=NONE；controller inactive/dead、Result=success、ExecMainStatus=0。plan/review/source/manifest 均匹配。state marker 最后停在 SCHEDULER_RESUMING；这是最后过程标记，**最终完成结论来自绑定身份的 result COMPLETE 与 finalizer NONE**，不把 state 误述成 COMPLETE。

## 实际运行与数据保持

实际 readback 与 03:43:11.890585Z host-final 均显示 STOP=false、web/Caddy/scheduler 三核心服务 active，expiry/storage-guard/monitor/daily-backup/intraday 五 timer active。r5 独立完整 observer guard allowed=true，proof 持久化；网页 PID/source/manifest/资源及本地 HTTPS 静态字节/匿名403验证通过。没有新 initial/admission 结果，initial_replayed=false。

host-final：DB quick_check=ok、FK=0、controllers=0、无 active backup lease；schema 已为0036、16 definitions/15 enabled、Gold revisions=0、once=1。scheduler generation 从87进入88，heartbeat=03:43:07.931809Z、expires=03:43:37.931809Z，对03:43:11Z快照有效。migrations、sqlite_schema、旧13定义静态字段、配置封签、unit字节、Caddy、原S/E及父/collection资源均与恢复前基线一致。所记录个人表计数未变化；计数一致仅为辅助，不夸大为逐行内容证明。

独立 monitor sampled_at=03:41:30.806941Z：database OK、integrity PASSED、lease CURRENT、TLS ALIVE；storage code=4,249,234,495、private=3,541,778,173、free=26,869,981,184 bytes，无记录的保护原因。backup UNKNOWN、daily FAILED、restore OVERDUE_IDENTITY_REQUIRED、overall/status UNKNOWN 均原样保留。

实际 timer 结果 passed=true、backup_service_unchanged=true、crypto=false；next_daily=2026-11-09 03:10:00 CST。该结论来自已审控制在启动前后读取 service timestamp/LastTrigger 的实际回执；没有据此声称完成备份或恢复演练。原 expiry E=2026-11-29T16:08:51.590327Z，原 S=2026-10-29T16:08:51.590327Z 不变。

## TLS、实际 wire 与来源覆盖

external-tls.json：WINDOWS_TRUSTED_TLS_ACTUAL_STATIC_TREE_AND_ANONYMOUS_403，6个应用GET，passed=true。/gold 与 index.html 返回200且命中原 HTML SHA；两份静态 asset SHA/size 命中已部署 UI manifest；quarter/annual 匿名 API 均403。该证据补齐了 controller 回执内当时 PENDING 的外部严格 TLS 项，不修改原回执。

actual-owner-wire.json 保存真实 DB 上 process-local Owner readonly public-pool 的 quarter/annual wire；不是匿名外网返回，也不是浏览器会话。独立重新计算 base64 原始字节 SHA/size，均与 controller wire 和 decoder 输入 SHA 一致。actual-typescript-decoder.json 的 LOCAL_NODE_ON_ACTUAL_OWNER_WIRE 两种结果 passed=true；4个前端输入文件 SHA 与本机原产品文件一致，decoder SHA=1cd173050c5ccfe5799096d6e67685f3833c43daf0fbfc9f58f6fc89bcb0c6e1。本轮只核对已存在的解码证据，没有重新运行 decoder。

两种视图均43行，report_available=0、common_available=0、fees_available=0、nav_available=1。实际 wire 唯一有 NAV 的代码是原000307，非本轮新采成功。因此可确认接口/实际 TypeScript 解码集成及缺失值表达，**不能确认43行来源已采齐、报告偏离或共同基准可用**。

r4 一次性初采真实失败仍保留：once=1、1 EID请求、0 SGE、3863 bytes、0 PDF、results={}、Gold revisions=0。r5 spent audit 记录原 failed receipt 保持，未重放。原子进程 stderr 丢失，现场底层异常仍 UNKNOWN；此前本地确认的 initial fence 与 synchronous=EXTRA 不兼容是已证实机制缺陷，不冒充捕获到的原现场栈，也不因运行恢复而宣称该缺陷已修复。

Gold next_slot 记录为 UTC 10:00 fees/nav、UTC12:00 returns，即当地11月8日18:00/20:00；last_success 均为空。这只是排程状态，仍受原calendar、时窗和来源规则约束，不能承诺届时必定抓取成功。自然 valuation、下一自然 slot、完整 backup 与 browser 交互验收未新增结论。

## 最终边界

未发现 r5 批准身份与本次实际终态证据之间的新冲突；运行恢复集成核对通过，来源覆盖明确 PENDING。正式40/44/WU042验收口径与原S/E保持不变；不将本部署结果提升为正式验收、全来源通过、自然任务通过或备份通过。

所有被核对输入的SHA封签列入新增 actual-integration-review.json；没有覆盖 stage/launch/result/review/plan 或其他冻结文件。Root 后续文档与私有协调状态更新不属于本次只读审查的写集。
