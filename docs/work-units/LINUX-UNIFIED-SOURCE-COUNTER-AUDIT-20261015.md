# Linux unified source — 计数纠正与停止纪律审计

**当前真实累计为4项，用户上限为3；应在source last_success缺陷处停止，实际到clock rollback缺陷后才封存，停止时点不符合指令。** 本补充前瞻纠正原作者Work79979be的“三项/第三次立即停”说法；原STOP MD/JSON、失败日志、旧Work及独立r1 FAIL均保留，不无痕覆盖。完整原件hash/顺序/限制见[审计JSON](LINUX-UNIFIED-SOURCE-COUNTER-AUDIT-20261015.json)。本补充仍待fresh exact独立准确性审查；accuracy PASS不能变成runtime、来源或停止纪律PASS。

| 实际序号 | 平台无关生产合同缺陷 | 真实操作 |
| --- | --- | --- |
| 1 | 已登记host状态被删后，acquire通过get_or_create自动重建而非fail closed | policy-missing-host-red.log 1FAIL/exit1；初始草稿改get/DoesNotExist，后续22PASS。发生在首code commit前仍属于同根真实缺陷，不因TDD或尚未准入而清零。 |
| 2 | 已持久BLOCKED的未知反馈，被catchall误报PERSISTENCE而掩盖PROTOCOL/SIZE | 初始26PASS/3FAIL的三个同因断言只计一次；FeedbackBlocked区分后子集6PASS。 |
| 3（应停点） | HTTP成功在adapter/schema/valid snapshot接受之前更新source last_success | 1FAIL/exit1。此处已达用户三次cap，本应停止；作者漏计第一项，仍作last_transport_success分离/migration0012并跑2项测试。 |
| 4（实际停点） | claim观察UTC02:01后，commit返回wall回退02:00:30仍调用sendall | 新反例1FAIL/exit1；实际从此永久STOP。该项为合成连接记录的应用write调用，不是官方实际网络观察。 |

首durable code commit40e20bfd与停止HEAD5ff63ce/候选backend2d77a1a8保持。没有单独保存第1项修复前的Git源码snapshot，早期原件log和后续guard修正是可用证据；不能用首commit晚于缺陷发现来重置整个实现根。计数按当前用户更严格的同新根aggregate cap，不以不同cause拆根规避。

另有policy-completion-green.log实际29PASS/1FAIL（名字不是结果），已单列：restart先完整等source3600s再开始host5s，额外保守5秒；未展示提前发送、缩短债务、退款或重复机会。冻结合同允许损失机会，未承诺最早可用或两个等待必须并行，故现有证据不足把它计为生产合同缺陷；后来同步起锚属于可用性优化，不把该失败伪装成缺方法/fixture。真正缺module/seed/finish方法/子进程helper的预期RED另列在JSON，和第1项真实fail-closed回归区分。

偏差范围明确：作者在应停点后做了第3项修复、其2PASS验证和第4项新增失败反例。实际STOP后无进一步运行代码修复或测试重放；只冻结原候选、加CI false guard/skip-ci、普通push和只读审计/docs纠正。5ff63ce已封存，不重开/修补/更名/合入，也不创建下个新根。

新根未获Linux preflight、真实Linux TLS、fresh独立runtime安全审查或fresh完整backend；Linux可用环境的旧CI-only5242071成功/1946collection不能移给该根。main的backend/frontend/ops/.gpt-codex仍与起点相同，66冻结正文未改；SOURCE02/05NOT_PASS、transport/BodyStoreNOT_ADMITTED、014/016/017/020未实施、020NOT_ELIGIBLE，scheduler/cleanupDISABLED，Release/DeploymentNOT_PASSED，Gate8/9UNCLAIMED，serverNOT_AUTHORIZED。治理和两组来源证据集成事实不因本计数纠正撤销，亦不因此升级运行准入。
