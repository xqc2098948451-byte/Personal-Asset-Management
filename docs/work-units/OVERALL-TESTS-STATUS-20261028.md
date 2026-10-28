# 整体现有套件测试与项目状态 — 2026-10-28

## 范围与结论状态

Owner 指令：“开始整体测试，并更新一下仓库中的项目状态”。本轮执行完整现有自动套件与线上只读检查；后端完整进程因新增观察工具冲突中断；现按同一候选分段覆盖全部现有用例，续段仍RUNNING。未把准备性测试升级为 WU041/Gate1 正式通过，未合并或推送 main。

| 项目 | 本轮结果 |
| --- | --- |
| 前端 typecheck / lint / build | 全部 exit 0 |
| Vitest | 19 文件，311 passed，0 failed / skipped |
| Playwright | 15 spec，59 passed（app 51 / manual 8），0 failed / skipped / flaky |
| Windows 开发入口补测 | 3 passed，分别验证默认/绝对/相对 Python 路径到达真实 Waitress bind |
| 登录限流定向回归 | 原缺陷用例 RED；修复后 11 passed，原 403/429/503 断言保留 |
| Linux 后端完整现有套件 | 原完整进程exit3/1930 call-pass/1 internal error；接受1929个完整结束node，续段1544项RUNNING，3473项覆盖待最终JUnit集合核验 |
| 线上只读检查 | 14 GET API 正常；89 业务表及原始证据文件与基线一致；SQLite integrity=ok、外键违规 0、迁移 60 |
| 线上页面检查 | 九页可达、九页首装饰标题 0；设置4/风险6/策略7分组默认折叠，75 策略字段仍存在 |

## 精确版本与环境

- 本轮 fresh 远端 main：`4b2f02acedfb298d8fd0c3c2654a6f71823df41f`。正式基线 V9/V23/V20，Frontend V4；项目完成数仍 38/44。
- 前端测试提交及实际静态部署：`520dd56bef85cd7be11b1c1db61d1a3e194efc80`；frontend tree：`8c6735e5d7cf43069b7969834d74af9ece9892e2`。
- 当前后端测试候选：`1cbf9925c8929e82001c2f5cd89fc98e5601834f`，相对 520dd56 只修改一处测试子进程数据库环境；应用 tree `backend/pam` 为 `27ba971b75e6a88a1ce54e3216b3d9fbee3969e6`，与实际部署后端 `f52c8b789f7026713a3a74a127835d07b1eb3cad` 相同。前端 tree 不变，未重新部署运行时代码。
- Linux：Ubuntu 24.04 / kernel 6.8.0-124 / Python 3.13.16 / SQLite 3.53.1；559 个源码/测试数据文件按当前 Git blob 和 SHA-256 核验。只使用既有 `wu039-p1` 隔离网络命名空间、合成 IP 93.184.216.34/32 和 loopback，无默认路由；运行身份 pamtest，未使用 sudo 或修改主机网络。
- 运行保护：独立 scratch DB/temp、MemoryMax 640MiB、CPUQuota 100%、TasksMax 128；私有目录达到1.8GiB或磁盘剩余不足10GiB主动停止，最长6小时。真实 web.env、当前业务库和实际备份目录未作为测试输入。通过用例的临时目录由 pytest 标准 retention 配置清理。
- Windows 前端：Node 24.21.0 / npm 11.19.0 / Chromium 156.0.8078.4，真实后端 E2E 使用精确锁兼容 Python 3.13.16 和测试自建 SQLite。

## 发现与修复

初次 Linux 全量在第101项登录限流跨进程测试出现失败，按收集顺序定位后在 Windows 独立复现。测试继承父 `PAM_DB_PATH`，却只将 legacy `PAM_AUTH_DB_PATH` 改到 pytest 数据库，触发应用本来就应保留的数据库冲突拒绝。初次运行在确认根因后主动停止（exit=-15，576.682秒），不能作为完整套件结果。

修复提交 `1cbf992` 仅将该测试子环境绑定到当前 fixture 的 canonical 路径并移除 legacy 变量；未修改应用配置或认证代码，没有 mock、skip、删断言或放宽预期。11项登录限流回归通过，独立审查0项实质发现。修复后重新导出559文件精确快照并启动全部现有后端套件。主代理额外添加的观察插件没有改动fixture/marker/断言，但它在pytest call-report期间写进度文件，与SOURCE05安全fixture禁止`Path.write_text`的约束冲突，触发INTERNALERROR；因此该次完整进程不得登记PASS。

Windows 入口补测第一次复用外部环境的目录 junction，默认/绝对两项通过，relative 因 `.resolve()` 后路径在工作树之外而失败；这是运行环境前置不满足。随后使用工作树内独立 Python launcher、只读复用已核对依赖，三项全部通过，无源码修改。

## 覆盖边界与遗留项

1. 这是“全现有套件”，不是全部冻结需求已经闭合。仓库尚无统一 `backend/tests/release/test_frozen_requirements.py` / `frontend/tests/release.spec.ts`，79需求正反例与TEST-06 A–T的完整RC映射仍需正式WU041完成。[IPCR-019](../implementation/changes/IPCR-019-phased-local-backup-admission.md)明确 Phase 1 准备性自动测试不能作为正式Gate1。
2. 真实 Django/Waitress 会话、策略和人工确认链路由 auth-real/strategy/manual-confirmation 浏览器测试覆盖；history.spec 使用契约 fixture 和路由替换，不能冒称真实后端历史页面全链路。历史持久化/更正/恢复等后端断言以本轮最终 Linux JUnit 为准。浏览器套件仅 Chromium，没有跨浏览器资格结论。
3. 线上检查证明当前受限试运行可访问及业务事实未被测试改写，不替代同RC真实来源多周期、scheduler运行、完整持久化/安全GC、真实备份恢复和人工技术验收。实际来源请求/JobRun/enabled jobs仍0；页面scheduler UNKNOWN/NO_LEASE与未安装运行的现状一致。
4. Gate5继续 `BLOCKED_INDEPENDENT_COPY`；WU039/040整体不计完成，WU042正式Gate2–7未完成，WU043用户本人签署未发生，WU044生产未授权，MMA-PREDEPLOY未通过。测试部署许可不传递这些授权。
5. 免费受信任IP证书和自动续期配置已生效；证书实际后续续期尚未发生。Web/Caddy未设置开机启动；试运行自动到期2026-11-04 09:10:56北京时间，期限/入口ACL/现有500GB月流量套餐不变，没有新付费资源。
6. 非阻断构建提示：主JS 2374.84kB（gzip 772.38kB），超既有500kB chunk提示；jsdom canvas/ECharts尺寸及颜色环境提示保留在日志，浏览器断言通过。未在本轮引入无关打包重构。

## 证据

仓库内 [证据目录](evidence/OVERALL-TESTS-20261028/) 提供逐测试JUnit、精确前端命令/环境、线上检查和失败/修复记录。原始完整日志、159张Playwright截图、7个JSON artifact、合成测试数据库及源码压缩包留在仓库外 `D:/Asset Manage/overall-tests-status-20261028/`；数据库、凭据、临时TLS/age私钥不提交Git。最终证据索引、分段集合核验和结果在续段结束后补齐，不预写PASS或未来提交/推送结果。


## 观察工具中断与分段恢复

- 原完整进程：`1cbf992`，4307.906秒，exit3；JUnit1931条记录包括1930个普通call-pass和1个`pytest/internal`错误，0产品断言failure。原始工具/日志/XML/result全部保留，不能改称PASS。
- 中断发生在 `tests/collector/test_source05_security.py::test_reviewed_structural_shape_passes_only_exact_field_role_gate` 的报告期间；该node正常teardown尚不可确认，因此只接受此前1929个完整结束node。
- 恢复选择清单包含原3473个精确参数化node、前缀1929项与续段1544项；从该模块首项重跑。新run使用同一559文件manifest、锁与Python，独立scratch/basetemp，移除`-p observer`，只使用pytest原生`-vv`写预先打开的stdout，不改动安全fixture。
- 续段必须exit0，最终核对所有原node均覆盖、无额外项/缺漏/错误；边界旧call-pass不重复计数。三项Windows入口在Linux仍按原标记skip，并以Windows实测3/3补充。
- 独立审查认可其作为准备性“全现有套件分段覆盖”的证据；这不等同单进程完整运行exit0，也不验证跨段session fixture/顺序/状态泄漏。正式WU041/Gate1仍未申报。
