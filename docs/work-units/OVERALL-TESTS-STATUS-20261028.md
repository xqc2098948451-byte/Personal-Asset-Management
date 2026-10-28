# 整体现有用例回归与项目状态 — 2026-10-28

## 本轮结论

Owner 指令：“开始整体测试，并更新一下仓库中的项目状态”。现已逐项核对全部3473个现有后端node：**3470通过、3个Windows专属skip**（Windows入口另3/3实测通过），无未解决node失败、缺漏、额外项或重复计数。证据采用分段执行、精确文件等价继承和定向重验；**单进程全量PASS、跨段session顺序资格及正式WU041/Gate1均未建立**。原始失败回执保持原退出码。

| 验证 | 实际结果 |
| --- | --- |
| 前端typecheck / lint / build | 全部exit0 |
| Vitest | 19文件，311 passed，无失败/skip |
| Playwright | 15 spec，59 passed（app51/manual8），无失败/skip/flaky |
| 后端最终接受集合 | 3473唯一node：3470 passed / 3 Windows专属skip |
| 最终候选Linux定向重验 | execution_constraints文件33项＋估值/风险purity4项，37 passed |
| Windows补充 | 开发入口3 passed；最终purity37 passed |
| Django与迁移 | check、makemigrations --check --dry-run、新建合成库60迁移全部通过；integrity=ok、FK违规0 |
| 线上前后只读检查 | 14 GET API正常，89业务表及原始body哈希与基线一致；60迁移、FK违规0、source/job/enabled jobs均0 |
| 实际页面 | 九页可达，页首装饰标题已移除；设置4/风险6/策略7折叠分组，75策略字段保留 |

## 版本、来源与等价证明

- 正式远端main：`4b2f02acedfb298d8fd0c3c2654a6f71823df41f`，基线Product V9 / Architecture V23 / Plan V20 / Frontend V4；完成集合WU001–038，**38/44（86.36%）**。本轮不merge/push main。
- 实际部署后端 `f52c8b789f7026713a3a74a127835d07b1eb3cad`；部署和受测前端 `520dd56bef85cd7be11b1c1db61d1a3e194efc80`，frontend tree `8c6735e5d7cf43069b7969834d74af9ece9892e2`。
- 主要后端分段在 `1cbf9925c8929e82001c2f5cd89fc98e5601834f` 执行；最后测试修复及37项fresh回归绑定 `4daabb030f1a6ed3db05d0775c136a338b034a89`。应用`backend/pam` tree始终为 `27ba971b75e6a88a1ce54e3216b3d9fbee3969e6`，与部署后端相同；frontend、ops、依赖锁和其他测试/数据均不变，未重新部署业务运行时代码。
- 两个559文件快照中558个文件完全相同，唯一差异是`backend/tests/unit/test_execution_constraints.py`。该文件全部33项在最终候选fresh执行；受影响文件的旧33项全部退出最终接受集合。额外4项purity也以fresh结果替换旧结果。
- 每项结果保留真实`tested_commit`、适用最终候选、测试文件blob与继承依据。最终接受来源为前缀1927项、续段1509项、fresh37项，共3473；前三次原运行的失败不会被改成PASS。见 [等价证明](evidence/OVERALL-TESTS-20261028/equivalence-seal.json)、[逐node结果](evidence/OVERALL-TESTS-20261028/all-node-results.json)及[聚合校验](evidence/OVERALL-TESTS-20261028/aggregate-coverage.json)。

## 失败、定位与修复

1. 初次运行在登录限流跨进程测试失败：父canonical数据库变量与子legacy路径冲突。单独RED复现后，`1cbf992`使子进程使用当前fixture的canonical路径并移除legacy变量，原403/429/503断言保留；11项定向回归通过。初次完整运行主动停止，exit=-15，不作为完整PASS。
2. 原完整进程在1930个call-pass后，主代理新增observer写进度文件被SOURCE05安全fixture的`Path.write_text`禁令拦截。4307.906秒、exit3、1 internal error的日志/XML/result保留；仅接受1929项完整闭合node，从模块边界重跑其余1544项。移除observer后使用pytest原生`-vv`和预打开stdout，不改安全fixture。
3. 续段完成为 **1540 passed / 1 failed / 3 skipped，exit1，4036.010秒**。唯一失败是纯计算隔离测试：uv的`sys.base_prefix`为符号链接，文件已resolve到真实目录，可信根却未resolve，合法`dataclasses.py`被误拒。Linux单node RED及路径证据确认后，`4daabb0`只规范化可信根；写、业务文件、网络、DB、环境、时钟和导入禁令以及原断言全部保留。最终Linux37/37、Windows37/37通过。
4. Windows入口首次用外部venv junction时relative前置不满足，改用工作树内launcher后3/3通过；purity首次用外接`.pth`依赖环境时正确拒绝根外tzdata，改用已有完整受信venv后37/37通过。均保留原日志，没有放宽访问根来迁就外部依赖。

## 环境与实际运行范围

Linux为Ubuntu24.04 / kernel6.8.0-124 / Python3.13.16 / SQLite3.53.1。只复用既有`wu039-p1`网络命名空间，loopback含合成93.184.216.34/32，无默认路由；身份pamtest，无sudo或主机网络修改。源码/fixtures按Git blob与SHA-256核验，两段依赖版本与最终锁逐项相同，结束后559文件再次匹配。

完整段保护为MemoryMax640MiB、CPUQuota100%、TasksMax128，独立scratch DB/temp；私有目录1.8GiB、最小空闲10GiB和6小时保护。最终定向37项使用相同资源上限、独立新目录。当前业务库和web.env未作为自动套件输入；真实来源/调度/实际备份恢复未启动。线上只读探测前后89表及body哈希一致，web PID仍3893942。

Windows前端使用Node24.21.0、npm11.19.0、Chromium156.0.8078.4和锁兼容Python3.13.16；真实Django/Waitress测试使用自建合成SQLite。现有主JS2374.84kB（gzip772.38kB）的chunk提示、jsdom canvas/ECharts尺寸提示及颜色环境提示非阻断，原日志保留。

## 正式WU与Gate边界

当前结果闭合“全现有node准备性覆盖”，不等于所有冻结需求已验收。79需求正反例和TEST-06 A–T统一RC映射尚未形成；计划中的release统一测试入口仍未实现。[IPCR-019](../implementation/changes/IPCR-019-phased-local-backup-admission.md)明确Phase1准备性自动测试不能作为正式Gate1。

真实会话、策略和手工确认浏览器链路已测；`history.spec.ts`使用契约fixture，不能冒称真实后端历史页面整链路。浏览器仅Chromium；单进程完整会话顺序/跨段状态泄漏检查未认证。后端历史/恢复等已有断言通过，不代替正式人工或真实运营验收。

WU039 Phase1已集成main，独立故障域副本未交付、真实运行备份/恢复未执行；WU040受限试运行可用但完整WU和候选集成未闭合。WU041正式Gate1未申报，WU042正式Gate2–7未完成，Gate5仍`BLOCKED_INDEPENDENT_COPY`；WU043须用户本人验收，WU044生产与MMA-PREDEPLOY尚未通过。

试运行入口为[服务器HTTPS IP](https://110.42.240.113)，限制既定来源IP，免费受信任证书及自动续期已配置，未来实际续期尚未发生。Web/Caddy未设置开机启动，自动到期 **2026-11-04 09:10:56北京时间**。没有新增域名、付费资源或变更既有500GB月流量套餐；两个月观察期仍待真实记录及Owner确认，不从状态提交自动起算。

## 证据与发布

[证据索引](evidence/OVERALL-TESTS-20261028/evidence-index.json)记录Git canonical blob字节SHA-256和对象ID；[外部原始索引](evidence/OVERALL-TESTS-20261028/external-raw-evidence-index.json)记录原始字节，避免Windows行尾转换混淆回执。逐项JUnit、原失败日志、根因、等价证明和最终集合均保留。

原始日志、159张Playwright截图、7个JSON artifact及合成测试材料位于仓库外`D:/Asset Manage/overall-tests-status-20261028/`。数据库、凭据、临时TLS/age私钥不进入Git。状态文档和证据仅通过候选分支交付，独立终审、提交和普通分支推送以实际回执为准，不预报未来结果。
