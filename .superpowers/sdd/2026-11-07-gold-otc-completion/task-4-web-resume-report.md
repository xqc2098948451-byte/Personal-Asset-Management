# Task 4 第五轮：spent-initial网页恢复实现

本地新控制实现与11项定向验证完成，主机恢复仍PENDING。未执行SSH、来源HTTP、主机写入、初采、DDL、crypto、清理或关机。产品HEAD保持ebb9b3b，未修改backend/frontend，旧recovery/actual工件未覆盖。

## 本轮依据

r4已通过cold readers、实际七role、独立完整guard及web/Caddy本地HTTPS，随后initial进程失败，controller/finalizer保护停服。真实spent baseline保留once=1、gold-initial-v1及failed receipt，1 EID请求/3863bytes/0PDF、Goldrevisions=0、0036/16defs15enabled、DBok/FK0。原STOP SHA为00bfe3f77d25abf22efdc6d943e0ce68097256ca6ed62c0749f87b32e9d268f2，expiry active、原S/E不变。

新`publication/web_resume/`操作`GOLD_OTC_SPENT_WEB_RESUME_V1`只创建`gold-funds-ebb9b3b8c6b0-web-r5`控制根，复用现r4source/UI/unit字节。包内无mutation_worker、initial_dml、admission、migration工具，不创建新initial authority、不提供初采分支。复用只读common/API探针，裁掉旧host的initial、pin安装和进程freeze能力。

## 核心变化与保护

- 精确绑定实际spent baseline、旧plan/review/六终态文件及startup proof、旧全部controls及authority SHA、原Goldscope/3settings、once/failed结果/历史行、schema/16定义含cursor/lease、source manifest全部文件、unit/config/resource及S/E。
- stage仅新control目录，实时核查core/ordinary/oldinitial均停、expiry active、无worker/controller/job/backup lease；没有source/UI/unit或SQL写入。
- controller先保原expiry，精确rename并fsync旧STOP归档，运行无预装的实际observer guard，再正常启动web/Caddy并验证PID/source/resources、本地HTTPS字节与匿名403。
- 网页恢复后进行spent元数据只读audit，才启原scheduler并验证新generation/heartbeat和PID/source。自然scheduler可以原授权追加历史和正常推进cursor；原initial及失败历史不动，不新建作业。
- 恢复原ordinary timers；daily沿原LastTrigger/stamp/service timestamp/no-catchup规则，未知则暂停/PENDING。不给backup service直接start，不执行crypto。
- 任意失败保护STOP/core/ordinary timers并保留原expiry；独立ExecStopPost不依赖business时窗。旧失败、旧source/controls和数据全部保留。
- 控制写集只有新control运行回执/state/proof、STOP归档或失败新STOP、原服务/timer启停；`controller_source_http=0/controller_sql_writes=0`不包含正常scheduler自然活动，也不抹去r4的1次HTTP。

## 初采根因边界

现场底层异常仍未知：r4的`systemd-run --pipe`输出被父`capture_output`捕获后未保留，最终只有`INITIAL_WORKER_INCOMPLETE`；不能恢复不存在的stderr，不能宣称0HTTP。

Root提出的Fence候选已由本地真实机制反例确认：使用actual-r4原`initial_dml.Fence.attach`、真实`body_intents.py`未改`_durable_write`函数和disk SQLite。仅以本地adapter替代Django connection/commit，保留真实SQL与authorizer。无Fence时`PRAGMA synchronous=EXTRA`、DELETE/FK检查及callback通过；装Fence后第一个synchronous PRAGMA抛`sqlite3.DatabaseError: not authorized`、denied=1、callback未执行。

因此已证实初采fence与证据持久化的兼容缺陷，且与现场“1个响应后无证据/terminal”的现象一致；它仍是现场异常的强候选，不能冒充已捕获的原栈。正常scheduler不安装此一次性Fence，本轮恢复也不含它。未修已spent工具、未重采或清once。控制器把初采失败与整站可用性绑定，是本轮通过移除initial步骤解除的耦合；不以产品大改作为恢复前提。

## 定向验证原输出

命令：

```text
D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe -X utf8 -m pytest D:/Asset Manage/pam-gold-otc-20261107/publication/test_web_resume.py -q --tb=short
```

- 初始RED：`8 failed, 1 passed in 0.22s`；缺少新resume工具，真实Fence机制反例已通过。
- 最终GREEN：`11 passed in 0.36s`；输出保存在`publication/web-resume-green.log`。覆盖spent/receipt/proof绑定、正常顺序及guard/audit/scheduler失败保护、单control stage拒绝第二source根、自然历史追加但不得改变旧行、真实Fence反例、actual-r4本地freeze/pack拒绝source写入、daily未知证据暂停。
- freeze测试显式使用本地fresh时间seam和fixture review，不是主机baseline或独审批准。未重跑旧18/8或全量测试。
- 所有13个新Python工具纯compile通过，未执行主机入口。

精确Root命令和执行交接在`D:/Asset Manage/pam-gold-otc-20261107/publication/web_resume/ROOT-HANDOFF.md`。Root负责fresh baseline、真实activation、冻结、独立复审、stage/launch与实际读回。外部严格TLS、实际wire TS decoder、scheduler/timer和自然数据仍待验证；旧backup/overall UNKNOWN不升级。
