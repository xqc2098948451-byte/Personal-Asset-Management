# 2026-11-04 服务器资源调整与停服恢复

Owner要求先核实服务器规格，再放宽过于保守的应用载荷。本次在同一主机上恢复服务，没有扩容云实例或增加采集频率。

## 实际硬件与有效额度

现场为2 vCPU，MemTotal 3,904,794,624字节（约4GB规格）、约2GB swap，磁盘63,290,032,128字节（约60GB规格）。恢复前空闲约27GiB。

| 对象 | 内存上限 | CPU上限 | TasksMax |
| --- | ---: | ---: | ---: |
| 业务总slice | 2560MiB | 160%（1.6核） | 160 |
| web / scheduler（各） | 768MiB | 80% | 64 / 96 |
| Caddy | 128MiB | 10% | 32 |
| 独立monitor | 128MiB | 10% | 8 |
| storage guard | 64MiB | 5% | 8 |
| daily / weekly备份supervisor（各） | 64MiB | 5% | 8 |
| 隔离备份worker | 1536MiB | 140% | 32 |
| 原唯一停止执行器 | 16MiB | 1% | 8 |

原总slice为992MiB/99%。新总额度约占物理内存69%、总CPU80%，为系统/SSH保留余量；备份期间原有scheduler/monitor暂停规则保持。worker上限通过封签代码及真实argv加载图验证，**本次没有启动worker，不能声称其新内核边界或crypto已现场验证**。

存储改为代码8GiB、实际私有占用6GiB、最低空闲10GiB；保守预测峰值上限8GiB。点数32、原market替换策略、单包/正文规格及停止条件保持。预测与实际占用分别受限，不代表可以把实际私有占用写到8GiB。V2底层root/reservation/attachment/encrypt/decrypt检查同步消费同一显式策略；默认未安装时仍保留历史2GiB语义，V1未扩围。

## 停服证据与修复

主机SSH在线、uptime约64日，无重启；11月4日03:11北京时间daily备份失败，随后原唯一expiry路径保护停服。原cgroup oom/oom_kill均0，不能把本次停服认定为内存耗尽。

保留的最后良好PERSONAL/MARKET pair均为旧67项migration结构；账户升级后的兼容列表漏掉accounts.0010，实际旧manifest在修复前被拒绝。新增严格后缀兼容，拒绝迁移缺洞和未知项。原失败仅记录泛化错误；此复现与分配新备份点前失败相符，但不冒充完整异常堆栈或全链备份成功。

同时关闭独审发现的底层2GiB残留：高层放宽而底层不放宽会再次拒绝正常V2备份。旧STOP原字节原子归档到新的恢复control，失败记录、良好加密包及历史恢复记录保留。

## 实际部署及验证

- 源码 `3f75d6ca37c442ca95122d6f5713019ec735f119`，native manifest `04632d9ad96050676011f2e5aedc538b0c4299659e74d1561b16b3139fb46abd`，108个封签文件；目录 `/home/pamtest/pam-wu040/releases/fund-live-cny-3f75d6ca37c442ca95122d6f5713019ec735f119`。
- 原4角色以及monitor/guard入口前移同一策略。web/scheduler独立storage precheck仍保留check-only；Caddy配置和前端静态字节保持原值。
- 新受审操作 `outage-recovery-20261104-r1` 于北京时间09:50:23完成。控制器位于外部app.slice，重建空业务slice后先恢复原E定时器，再归档精确STOP，恢复原3服务/4timer。
- 内核实际memory.max=2684354560、cpu.max=160000/100000、pids.max=160；3服务各自内核限制已验证。唯一scheduler新lease57两次推进。
- DB quick_check=ok、FK0，6份原job定义/设置/迁移/锚点保持；停服漏槽保留MISSED_SLOT，不手工补采。恢复后01:50:05–01:50:11 UTC自然估值成功。
- 公网严格TLS、存活及原HTML/JS/CSS哈希通过，匿名会话403。免费IP证书有效至2026-11-10T09:36:33Z，原自动管理配置保持。没有新增真实Owner浏览器工作流验收。
- 独立monitor实际数据库OK、完整性PASSED、leaseCURRENT、TLS ALIVE、新MemoryMax和quota核验通过、7个服务/timer无重启；**整体仍UNKNOWN，因为backup UNKNOWN**。未伪改HEALTHY。
- 定向测试：schema相关11项通过；资源/bridge/monitor组合89通过、1项Windows符号链接前置跳过；补底层边界后组合53项通过（包含重叠）。独审另18边界和12操作用例通过。未重跑全量。
- 候选现场只读graph确认9个消费模块均来自新bundle、实际旧pair结构兼容、预测3,656,656,692字节小于8GiB；两proof文件引用同一观测，不能当两次独立验收。

## 保留事项

完整新daily加密备份、恢复及worker实际新内核边界，待**11月5日03:10北京时间的下一正常daily**提供真实证据；今天失败不能改写为成功。本次没有重试备份、crypto/restore、手动来源请求、个人测试数据、清理、重启主机或关机。后续若失败，保留STOP后另按真实原因处理，不自动重放旧controller。

原RC/profile/scope/S/E不改，以新封签资源修订明确覆盖历史资源额度；不重跑旧992MiB qualifier。旧weekly driver因unit pins变化继续HOLD，不能直接调用。来源问题、独立副本与正式验收缺口继续分别保留。

正式仍**40/44、WU042 IN_TRIAL_ACCEPTANCE_PENDING**。原月窗2026-10-29T16:08:51.590327Z至2026-11-29T16:08:51.590327Z，中断计入原月，不延期，不通过正式Gate5/8/9或完成WU039/043/044。

私有脱敏证据：`D:/Asset Manage/pam-server-outage-20261104/`，包括hardware、代码/候选/操作独审、实际controller回执、post-readback、独立monitor与公网读回。

实际集成独审 `actual-integration-review.json` 通过，P1/P2=0，SHA256 `01c977d5962ca5bd4d108b10092c5ab7aca5f83b674f75f3a0304184bca3ecce`；`actual-integration-issues.json`继续保留backup UNKNOWN、下一自然daily/worker及正式验收缺口。此结论仅确认工程恢复及资源调整完成。
