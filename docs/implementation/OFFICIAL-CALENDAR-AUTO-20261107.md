# 官方日历自动更新与红利排期

Owner 授权补齐官方日历抓取、校验、入库和生效，支持跨年、临时休市，绑定红利任务，发布服务器并更新进度；不重新全量测试。

## 已实现范围

- 官方来源为中国货币网、上交所、上金所、NYSE、Nasdaq，以及两只基金的管理人专属附加日历。市场身份、时区、年度覆盖和提前收市分别保存；明确只涉及拆借市场的通知不映射为债券日历，混合或不明确范围保持未知。
- 独立 `calendar-refresh` 每小时15分检查，已验证的年度文件至少每日复核，临时通知列表每轮检查。单轮最多32次请求、每响应2MiB、同主机至少5秒、最长15分钟；使用条件请求，合法304复用原文，其他跳转继续拒绝。
- market0035新增不可变 CalendarDocument、CalendarRevision、CalendarCheck，原文参与保护和追溯。先解析年度及明确日期的通知，再校验合并、原子发布；语义未变化复用版本。失败保留原文和最后合格版本，未解析通知使相应日期范围保持UNKNOWN。
- 自动发现当前年和下一年；已移出列表首页的年度文件继续复核，跨年通知按明确日期保留。未发布的下一年不外推，已发布的NYSE后续年度可入库存证，仅激活当前年和下一年。
- 运行缓存最多30秒，排期、行情交易时段、定投和读取接口消费同一日历；业务日至估值日区间存在UNKNOWN或覆盖缺口时保持不可判断。只调整尚未开始的未来槽，不移动原start_at/config/version、不补旧槽、不回写历史估值。
- 红利净值/资料、费率、报告三项任务绑定上交所基金开放日日历，18/19/20/21/22点窗口保持；非集中披露窗口的周检遇休市顺延到下一开放日。不新增红利申购状态或限额采集。
- 系统监控提供可折叠日历状态，展示版本、来源、覆盖、最近检查/激活、提前收市及待更新原因。前端每60秒可见联网时只读刷新，不触发采集或保存。
- MARKET备份投影纳入日历三表及原文闭包；历史重放只读包内、当时可见的日历。个人投影保持；本轮没有执行真实加密备份、恢复资格或清理。

## 现场部署与数据

最终运行代码 `ec5171e7586b1a3e4c58c7bf9592cbd8b63bfc99`，manifest `2b40c437dfc23c60fc94cf94b9bf82f327e2770b1e763be0c0f6555efb0fc46a`，目录 `/home/pamtest/pam-wu040/releases/calendar-auto-ec5171e7586b1a3e4c58c7bf9592cbd8b63bfc99`。2026-11-07 16:26:13北京时间实际hotfix-r4完成；七个后端运行入口统一，market0035、13定义/12启用/16通道、三业务服务/五timer、唯一租约83推进。后续热修没有再次迁移或写scope。

前端为实际已发布的 `ui-calendar-auto-8011fbae8f98f68d4f1277cd34f398b4c57990ee`；其字节与后续候选相同，Caddy SHA `e3e3f0a9e5c4c74f6d103d069eac8421aca853f883bebf5f44355f75e9b9fb0c` 保持。公开HTTPS、静态SHA、匿名接口403及实际Owner只读接口/前端解码分别核验，不冒充新增真实登录浏览器完整交互。

已取得8个2026年基础日历覆盖及NYSE 2027年，共9份合格年度版本；API提供3组/11项市场及组合日历。其余7个基础日历的2027年年度证据尚未取得，保留待更新；NYSE 2028年可解析但本年不激活。

2026-11-07 16:15正常任务确实自行启动，16:16:12结束为FAILED/SOURCE_FAILED：19项检查中，上交所年度及5份公告等15项成功，4个NYSE/管理人目录失败。上交所的不确定状态已由这一自然轮次解除，调度器自行将三项红利任务恢复为**11月9日18:00北京时间**，原start_at仍是11月8日18:00；日历下一自然槽仍为17:15。原FAILED不改写为PASS。

四目录检查发现传输层把HTTPX的304归入3xx跳转拒绝。窄修已发布，真实HTTPX MockTransport验证合法304通过、其余7种3xx拒绝且不跟随。16:33:54受限补验4个原目录均真实返回304、缓存命中4/4、原文逐SHA一致、0失败/0待处理发现，仅追加新终态及更新同主机节流；未编辑旧FAILED、创建JobRun或移动17:15锚点，手工总机会30≤32。

最终只读核验为9年度版本/43文档/106检查；25项最新终态均为SUCCESS或NOT_MODIFIED，11项日历今天零UNKNOWN。真实Owner接口200、实际发布前端解码、七入口与公网页面/TLS/匿名403均通过；PARTIAL仅表示7份2027年度证据尚未取得。工程实现、部署和限定修复验证已完成，**修复后的下一完整自然轮次17:15尚待观察**，不将本次四目录补验冒充自然整轮成功或完整新公告处理。

## 验证、保留失败与限制

仅运行相关解析、不可变存储、历史重放、备份投影、排期、接口和前端定向验证及构建。跨年、临时休市/重新开放、提前收市、冲突、覆盖缺口、缓存与未来排期均有有限回归；前端31项及构建通过。后续37项UNKNOWN消费者、56项拆借范围、48项真实上交所正文、24项条件请求相关回归通过，独立审查另核精确边界；这些存在重叠，不作为全量测试总数。

原生Linux RAM证明17份已捕获原文可完整解析/发布8份当前或下一年版本，真实PDF子进程及FIFO写路径通过，0来源HTTP/0运行库写；其与后续版本相同的相关文件逐SHA核对。最终七角色预检、P2读取、Owner接口及HTTPS均有实际回执。隔离备份投影和loader校验不等于真实加密备份或恢复通过。

有限验收工具先后遇到SQLite UTC文本、既有派生计数触发器、PDF管道及重复回执文件问题；三次保护停止均保留原STOP/失败后，按各自精确受审仅启动恢复。原文和机会不清账、不重复迁移。首次手工抓取18次保留17份唯一原文，后续仅补8份真实缺失正文，累计26次；上交所章节标题误判以真实5份正文修复，随后由16:15正常任务自行验证，备用离线写入草稿未冻结、未批准、未执行。

资源、费用边界和原试运行月窗保持：父预算2560MiB/160%，code8GiB/private6GiB/free>=10GiB，guard180秒；S=2026-10-29T16:08:51.590327Z，E=2026-11-29T16:08:51.590327Z。正式仍40/44，WU042为IN_TRIAL_ACCEPTANCE_PENDING。原backup UNKNOWN/daily FAILED/恢复身份OVERDUE及两条中断记录保留；新schema自然日备份、独立副本、正式Gate5/8/9和WU039/043/044分别验收。旧weekly工具因封签变化继续HOLD；本轮没有运行crypto、恢复、清理、生产部署、关机或延期。

## 现场证据索引

脱敏回执保存在 `D:/Asset Manage/pam-calendar-auto-20261107`，原文、私有控制清单和审查输入不随仓库发布。

- `deploy/hotfix-r4/plan.json`：SHA `678bc304012d6d29d8d6251acbf526e184e2943c5b0227028bb1731ad11c394c`。
- `deploy/hotfix-r4/controller-result.json`：最终部署，0来源HTTP/0操作器数据库写/0重复迁移。
- `deploy/inventory-r1/probe-result.json`：真实Linux RAM/PDF证明，明确区别实际入库。
- `deploy/inventory-live-r1/actual/initial-result.json`：17份原文复用、8请求、26累计的部分初采结果。
- `natural-0815-first-read.json`、`natural-0815-second-read.json`：自然启动、原FAILED及红利排期恢复。
- `calendar-after-natural.proof.json`：真实Owner只读接口及实际发布前端解码通过，仍保留四目录DEGRADED。
- `sse-parser-replay-failures.json` 与真实fixture：上交所标题误判及已修复证据；旧失败保留。
- `deploy/conditional-four-r1/actual/initial-result.json`：4个真实304/缓存SHA补验，0失败、30手工累计，不是自然JobRun。
- `calendar-final-native.json`、`calendar-final.dto.json`、`calendar-final.proof.json`、`calendar-final-public.json`：最终只读版本/排期、Owner接口、前端解码、公开TLS与原事实保持。
- `engineering-closeout.json`：绑定上述原始回执SHA，状态为IMPLEMENTED_DEPLOYED_AND_BOUNDED_RECOVERY_VERIFIED_NEXT_NATURAL_PENDING。

独立实际集成审查和仓库发布信息保存在本任务 `actual-integration-review.json` 及最终发布回执；原自然FAILED和下一轮待观察状态不作豁免。
