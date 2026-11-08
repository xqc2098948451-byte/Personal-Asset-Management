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

2026-11-08 11:41:02北京时间完成服务恢复。现运行source `ebb9b3b8c6b0e2827a2c84b2b29f1c91dee49dbc`，manifest `90a02fe7f26c5e5d97e67b7b5325b5692b2a245f5ce72cf148cf73a18339bfbc`；复用Gold前端 `2e5bc3c`，三个静态文件与已构建树一致。0036、Goldscope、三项新作业已准入，16定义／15启用；三个业务服务、五timer和唯一scheduler generation88正常，DB quick_check=ok／FK0。

实际Owner只读基金池的季度、年度响应均由真实前端TypeScript decoder通过，每种43行。当前覆盖为：

| 数据 | 当前真实可用 | 状态 |
|---|---:|---|
| 候选份额身份、分类和名称 | 43个 | 已配置；不代表已取得全部实时资料 |
| 净值 | 1／43 | 仅复用原000307，其余42待自然采集及精确身份准入 |
| 新资料修订 PROFILE/FEE/RETURN/BENCHMARK | 0条 | 真实初采未完成 |
| 费率 | 0／43 | 待自然采集，不回退研究快照 |
| 官方报告①−③偏差 | 0／43 | 季度、年度均待报告输入 |
| Au99.99共同相对收益 | 0／43 | 待同期间官方边界价格及基金报告，不用CFD代替 |

Windows公网严格TLS、`/gold`及三个静态文件SHA、匿名两个Gold接口403通过；真实Owner wire前端解码通过。该证明不等同于真实登录浏览器全部交互验收。当前下一网格槽是11月8日18:00净值／费率和20:00报告，日历、月度成功与变化检查仍生效；不能仅据next_slot宣称届时会实抓、入库或补齐。

### 实际失败与恢复证据

| 尝试 | 真实结果 | 保留与边界 |
|---|---|---|
| r2／607bd91 | 迁移前冷启动预检失败 | 未准入、未初采；旧工件保留，不重放 |
| r3／2e5bc3c | 0036／scope／16/15准入后，独立observer缺Gold资源而保护停止 | 准入、scope/effective及cursor保留；未重复迁移 |
| r4／ebb9b3b | 独立cold readers、七角色、完整guard及web通过；初采子进程失败，保护停服 | once=1、1EID请求／3863字节／0PDF、FAILED终态保留；不重采或重置日机会 |
| r5／复用ebb9b3b | 无初采、无控制SQL写、无来源HTTP的服务恢复通过 | 精确STOP原文件归档，web→只读spent审计→新scheduler fence→原timers；旧数据及失败不变 |

r4的父进程捕获后未保存子进程stderr，远端具体原异常未知。已用真实initial Fence、真实`_durable_write`和disk SQLite复现：`PRAGMA synchronous=EXTRA`被authorizer拒绝，导致证据持久化callback不能执行；与现场现象一致，但不能冒充捕获到原栈。该Fence只属于已消费的一次性初始化控制器，普通scheduler不安装它；r5不含initial入口，不修改已消费工具或失败记录。

r5精确plan `2c051a404ef7f91da349ae0dfe53f44685eec97d6435a8235c4c4a1e6157407f`、独审 `a3d89a4fb8853fd79135aa9e716fdc4548a0da042bf545eecd4448775a65a40c`；实际controller invocation `3d992dceb77d42fcbdb2966addfb1b24`，result COMPLETE、error=null、独立finalizer NONE。原日备份timer恢复前后服务启动时间不变，next为11月9日03:10，未补跑crypto。实际11:41:30独立monitor的DB／完整性／租约／TLS正常，backup UNKNOWN／daily FAILED／restore OVERDUE／overall UNKNOWN保持。

本轮只新增11项恢复定向验证、13工具纯编译及实际服务／wire／TLS核对；此前源码、前端类型／构建和任务回归复用原始证据，未重跑全量。源码整体和限定修复复审已通过。真实来源全覆盖、后续自然估值／采集、新schema完整日备份及真实浏览器完整工作流仍未验收，Task4不能标为全部来源补齐。

私有原始证据位于`D:/Asset Manage/pam-gold-otc-20261107/publication/actual-ebb9b3b-web-r5/`：actual-readback-20261108T034111Z.json、host-final.json、actual-owner-wire.json、actual-typescript-decoder.json、external-tls.json及actual-integration-review.json；r2/r3/r4失败文件不变。仓库脱敏摘要见[evidence/GOLD-OTC/20261108-publication.json](evidence/GOLD-OTC/20261108-publication.json)。

原资源父2560MiB/160%、采集池1280MiB/120%、单PDF、同源5.1秒、HTTP30秒、普通900秒／重3000秒不变。唯一初采原预算EID133／SGE4／256MiB／79PDF未因失败重置或扩张。原S=2026-10-29T16:08:51.590327Z、E=2026-11-29T16:08:51.590327Z不变。

## 2026-11-08既有停服恢复

03:11:19日备份返回TRIAL_EXECUTION_OWNERSHIP_ACTIVE，原停止器随后停止业务。只读诊断确认唯一BackupLease仍绑定11月7日03:11:19中断的RUNNING记录，实际无备份/作业进程及有效scheduler租约；今日巡检本身成功，黄金尚未发布。

限定恢复plan `ffcabae7…9bb7c`、独审`ae60d23c…34618`于09:38实际通过。取得原生备份/scheduler flock后，仅该租约active由1置0；原record_id、acquired_at和所有BackupRecord/包不改，旧STOP留档，未执行备份、crypto、恢复或清理。三服务/五timer、唯一租约87、数据库/配置/月窗保持和公网TLS200/静态SHA核对通过；备份服务启动时间保持03:10，下一次为11月9日03:10，未同日重试。

完整证据：`D:/Asset Manage/pam-gold-otc-20261107/preexisting-stop-20261108/verified.json`及同目录plan/review/actual-result；该恢复不宣称备份整体成功，旧两条RUNNING备份记录、daily FAILED、恢复OVERDUE及正式Gate缺口保持。

正式进度仍40/44，WU042 IN_TRIAL_ACCEPTANCE_PENDING；不自动完成WU039/043/044或正式Gate5/8/9，不延长试运行，不部署生产，Windows与Linux均不关机。
