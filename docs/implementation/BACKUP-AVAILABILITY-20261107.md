# 备份时段容量巡检超时修复

## 结论与范围

北京时间2026年11月7日10:18:33，最小修复及仅启动恢复完成。容量巡检的墙钟超时由45秒调整为180秒；原CPU 5%、现场内存64MiB、父级资源预算、容量和剩余空间阈值、失败保护及执行入口保持。后端业务source002c3dea、最新前端95eb752、Caddy配置均保持，没有迁移或重跑全量测试。

**网页恢复不等于备份已经成功。** 今日被中断的两个备份记录仍为RUNNING，相关worker实际已经退出；原失败回执、STOP及中间文件均保留。本轮未生成第二个当日个人备份点，没有执行新加密、解密、恢复或清理。下一原定日备份为11月8日03:10（北京时间），其实际完成与旧MARKET替换收尾仍待自然运行证明。

## 已确认原因

03:10:12日备份启动；03:11:44容量巡检仍allowed=true、空闲约26GB。03:12:12新巡检启动，03:12:58被systemd以启动超时终止，记录2.257秒CPU耗用，OnFailure触发唯一保护停止执行器，随后网页、调度器和备份被停止。不能把停止之后的BACKUP_STOP_EXPIRY_OR_PROFILE_DRIFT笼统类别解释为已证实配置漂移，也没有主机重启或磁盘耗尽证据。

此前成功巡检约30秒；5% CPU配额下45秒的墙钟空间过紧。180秒可提供约9秒CPU预算，且同一个oneshot服务不并发自身。保留实际容量超限、测量错误和最终超时的停止保护，不通过隐藏异常恢复网站。

11月6日的另一轮TRIAL_SPLIT_BACKUP_FAILED仍是独立历史失败，现存回执没有细分原因；不能因本次修复将其改成PASS。下一完整日备份的真实结果也用于检验是否还有该独立问题。

## 验证

- 新定向回归先在45秒版本失败，再在180秒版本通过。容量、安全边界、资源策略和备份桥共34项通过；1项因Windows无符号链接权限跳过。另1项旧停止目标列表断言与当前脚本不一致，已单独记录为基线问题；测试及涉及实现均与base95eb752相同，未扩修或声称全套通过。
- 精确方案`cdab858a…7bd7c`及代码`97d90a2`经过独立审查，无开放P1/P2。单次控制器仅原子更新容量巡检unit的超时字段，保留原STOP并核验旧worker已排空；不改数据库、任务定义、来源额度或月窗。
- 现场完整扫描32.931秒、CPU 1.644秒，allowed=true；内核实际TimeoutStartUSec=3min、CPUQuotaPerSecUSec=50ms。扫描和日志轮转均正常退出。
- 三业务服务、五定时器恢复；唯一调度租约generation73持续推进。9个HTML、2个静态文件严格TLS与SHA符合当前UI，匿名健康API保持403；Windows公网复核通过。数据库quick_check=ok、外键错误0、9个作业定义和schema保持。
- 10:19:00的独立主机monitor确认DB正常、完整性通过、租约CURRENT；backup daily仍FAILED、restore仍OVERDUE_IDENTITY_REQUIRED、overall仍UNKNOWN，未强改健康状态。

私有脱敏证据：`pam-backup-availability-20261107`目录下plan/review、actual-result、actual-runtime-final、public-verification及actual-integration-review。旧备份资格driver仍HOLD，不因为唯一unit pin前移自动运行。

## 剩余事项

1. 11月8日03:10完整自然备份及容量巡检并行时的真实表现；不重复今日不完整备份点。
2. 中断遗留记录和中间文件的后续处置保持独立，不擅自删除或改写为成功；若下一轮仍出现TRIAL_SPLIT_BACKUP_FAILED，保留新细分证据后针对性处理。
3. 独立备份副本、原恢复资格和整体非生产验收缺口保持；正式40/44、WU042 IN_TRIAL_ACCEPTANCE_PENDING，原S/E和正式Gate5/8/9不变。本次不延期、不关机、不部署生产。
