# 黄金场外基金补全：实施与实际接入记录

更新于2026-11-08，Asia/Shanghai。Owner已确认设计及继续实施；最新明确取消关机。

## 已完成的本地实现

- EID官方18主基金/43候选人民币份额，包含国内黄金/上海金联接及四只黄金QDII；严格按代码、份额类别、币种准入，排除美元及场内价格。000307复用原NAV来源，其他42代码前向扩展。
- PROFILE/FEE/RETURN/BENCHMARK不可变修订、原文及失败/中断尝试；官方概要费率，完整季度/年度报告同表①−③偏差，独立Au99.99同期相对收益；不把研究快照导入运行库或用CFD代替Au99.99。
- Owner只读基金池及五列、分类/代码搜索、10条分页、绝对值/带符号排序、费率与来源展开；报告期只展示最近已取得的一季与一年度，新期统一切换，缺项不回退。
- 三项独立gold通道、日历/月度费率补缺、持仓精确NAV选取与旧捕获保留；池中代码不会生成个人持仓。未知QDII开放依据阻止自动模拟扣款。
- 新表0036与完整本地归档/离线新目录重放兼容；身份准入以NAV真实出版时间判断，保留原文原抓取时间；无终态版本机会持续形成补缺债务，初采/自然槽共用原子父日额度。

实现提交：Task1 `90c79c5`/修复`b1a7361`；Task2 `3c2b598`/修复`d77c41e`；Task3 `42dd13e`/修复`134195e`、报告`afb8640`。各任务限定复审通过；最终Task3相关47项通过，无全量重测。前端类型、构建及1440/390交互已完成本地验证；既有大包/终端环境警告保留，实际认证界面仍待接入证据。

## 实际发布与来源状态

最新覆盖（10:56）：第二次候选source2e5bc3c／manifest748e3bee、plan7f26e113／独审600a4b95已完成实际0036、Goldscope和16定义／15启用准入，并到达WEB_STARTING。第一个runtime preflight通过，独立observer guard返回MEASUREMENT_UNAVAILABLE，触发保护STOP和停服；初采once=0、Gold修订=0，尚无Gold来源HTTP。只读数据库quick_check通过／FK0；既有Goldscope/effective、定义及cursor不得回退或重建。精确证据在`publication/actual-2e5bc3c-r3/`，尤其startup-diagnostic.json及standalone-gold-resource-diagnostic.json。已证实独立observer缺少Gold resources绑定，角色图提前装入掩盖了缺口；下一步是新的限定启动恢复与受限初采，不能重放已失败controller。下方“未安装”只描述首次准入之前的历史。

当前黄金功能未发布：运行库仍market0035，未安装gold scope、0036或三项新作业，未执行一次运行初采。Task4在准备具体受审控制包、七角色原生分相位验证、精确迁移/三定义准入、一次真实UTC受限初采及实际Owner wire前端解码。不得重放本地candidate-tool-probe或历史controller。

2026-11-08 10:29首次实际预检：SOURCE候选607bd91（四项源码问题已限定复审通过）／manifest e17b29d5、plan1e6f68db／独审a6a594a2已完成create-only传输，但cold scheduler的来源决定校验失败。控制器在PREFLIGHT阶段退出，独立finalizer为NONE；原三个服务、五timer仍active，STOP=false、0035／13定义／12启用保持，未准入、未初采、未发来源HTTP。完整失败与传输工件保留在`D:/Asset Manage/pam-gold-otc-20261107/publication/actual-607bd91-r2/`，不得覆盖或重放。正在核对原生加载次序与profile模块的原RC根绑定；新候选必须重新封签、独审，不能跳过原授权校验。

共同基准旧历史入口本机研究返回403，已停止该批后续请求；不能由网页可见性宣称原生获取成功。实际初采若仍拒绝，该列明确待核验，报告基准偏差独立可用。完整自然采集、新数据后的自然估值及同月完整日常备份各自独立待证据。

原资源父2560MiB/160%、采集池1280MiB/120%、单PDF、同源5.1秒、HTTP30秒、普通900秒/重3000秒不变。初采必须单真实UTC窗口，最高EID133/SGE4/256MiB/79PDF，不重置原日机会；000307不重复。原S=2026-10-29T16:08:51.590327Z、E=2026-11-29T16:08:51.590327Z不变。

## 2026-11-08既有停服恢复

03:11:19日备份返回TRIAL_EXECUTION_OWNERSHIP_ACTIVE，原停止器随后停止业务。只读诊断确认唯一BackupLease仍绑定11月7日03:11:19中断的RUNNING记录，实际无备份/作业进程及有效scheduler租约；今日巡检本身成功，黄金尚未发布。

限定恢复plan `ffcabae7…9bb7c`、独审`ae60d23c…34618`于09:38实际通过。取得原生备份/scheduler flock后，仅该租约active由1置0；原record_id、acquired_at和所有BackupRecord/包不改，旧STOP留档，未执行备份、crypto、恢复或清理。三服务/五timer、唯一租约87、数据库/配置/月窗保持和公网TLS200/静态SHA核对通过；备份服务启动时间保持03:10，下一次为11月9日03:10，未同日重试。

完整证据：`D:/Asset Manage/pam-gold-otc-20261107/preexisting-stop-20261108/verified.json`及同目录plan/review/actual-result；该恢复不宣称备份整体成功，旧两条RUNNING备份记录、daily FAILED、恢复OVERDUE及正式Gate缺口保持。

正式进度仍40/44，WU042 IN_TRIAL_ACCEPTANCE_PENDING；不自动完成WU039/043/044或正式Gate5/8/9，不延长试运行，不部署生产，Windows与Linux均不关机。
